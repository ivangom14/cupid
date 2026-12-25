"""Tiny in-process observability for background jobs, plus the helpers of single-runner jobs.

Registry API (one registry per app instance; no messages and no PII are ever stored, only the
job name, timestamps, a failure counter and the exception TYPE name):

    job = jobs_of(app).register("safety", interval_seconds)  # when the loop's task is created
    while True:
        try:
            with job.run():          # records start, then success or failure (and re-raises)
                await tick()
        except asyncio.CancelledError:
            raise
        except Exception as exc:     # log the TYPE only: DB error text may carry row data (B-05)
            logger.error("... failed", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(interval_seconds)

Loops that are disabled are never registered, so they never show up in `/health/ready`.
`statuses()` reports each registered job as `ok`, `stale` (no success for longer than
max(3 x interval, 5 minutes), counted from registration until the first success) or `failing`
(3 or more consecutive failures). It never affects readiness: a broken loop must not restart or
unroute the whole API.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

import sqlalchemy as sa
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.db import set_local_timeouts

JobState = Literal["ok", "stale", "failing"]

FAILING_AFTER = 3
MIN_STALE_AFTER = timedelta(minutes=5)
# First key of the two-int advisory lock of the single-runner jobs (second key: per job).
JOB_LOCK_NAMESPACE = 50_013


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass
class Job:
    name: str
    interval_seconds: float
    registered_at: datetime = field(default_factory=_now)
    last_started: datetime | None = None
    last_success: datetime | None = None
    last_failure: datetime | None = None
    consecutive_failures: int = 0
    last_error_type: str | None = None

    @contextmanager
    def run(self) -> Iterator[None]:
        """Record one tick. Cancellation (shutdown) is neither a success nor a failure."""
        self.last_started = _now()
        try:
            yield
        except Exception as exc:
            self.last_failure = _now()
            self.consecutive_failures += 1
            self.last_error_type = type(exc).__name__
            raise
        self.last_success = _now()
        self.consecutive_failures = 0
        self.last_error_type = None

    def state(self, now: datetime) -> JobState:
        if self.consecutive_failures >= FAILING_AFTER:
            return "failing"
        stale_after = max(timedelta(seconds=3 * self.interval_seconds), MIN_STALE_AFTER)
        if now - (self.last_success or self.registered_at) > stale_after:
            return "stale"
        return "ok"


class JobRegistry:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}

    def register(self, name: str, interval_seconds: float) -> Job:
        """(Re)start the record of a job; called each time its loop is started."""
        job = Job(name, interval_seconds)
        self.jobs[name] = job
        return job

    def statuses(self, now: datetime | None = None) -> dict[str, JobState]:
        at = now or _now()
        return {name: job.state(at) for name, job in sorted(self.jobs.items())}


def jobs_of(app: FastAPI) -> JobRegistry:
    registry: JobRegistry | None = getattr(app.state, "jobs", None)
    if registry is None:
        registry = app.state.jobs = JobRegistry()
    return registry


@asynccontextmanager
async def single_runner(
    sessionmaker: async_sessionmaker[AsyncSession], key: int
) -> AsyncIterator[AsyncSession | None]:
    """Hold the advisory lock `key` for the duration of the block, on a dedicated transaction.

    Yields that transaction's session (None when another instance holds the lock). The caller may
    work and commit in it (which releases the lock) or leave it idle while working elsewhere,
    so the idle-in-transaction timeout is disabled for it. Anything uncommitted is rolled back.
    """
    async with sessionmaker() as session:
        await set_local_timeouts(session, idle_in_transaction_ms=0)
        got = await session.scalar(
            sa.text("SELECT pg_try_advisory_xact_lock(:a, :b)"),
            {"a": JOB_LOCK_NAMESPACE, "b": key},
        )
        try:
            yield session if got else None
        finally:
            await session.rollback()


@asynccontextmanager
async def periodic_job(
    app: FastAPI,
    name: str,
    interval_seconds: float,
    tick: Callable[[], Awaitable[object]],
    logger: logging.Logger,
    *,
    first_delay_seconds: float = 30,
) -> AsyncIterator[None]:
    """Run `tick` every `interval_seconds` while the block is open (0 disables it, and so does
    `app_env == "test"`: tests call the tick function directly)."""
    if interval_seconds <= 0 or app.state.settings.app_env == "test":
        yield
        return
    job = jobs_of(app).register(name, interval_seconds)

    async def loop() -> None:
        await asyncio.sleep(min(interval_seconds, first_delay_seconds))
        while True:
            try:
                with job.run():
                    await tick()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error(f"{name} failed", extra={"error_type": type(exc).__name__})
            await asyncio.sleep(interval_seconds)

    task = asyncio.create_task(loop(), name=name)
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
