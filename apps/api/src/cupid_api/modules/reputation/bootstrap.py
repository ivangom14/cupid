"""Wiring of the reputation module (Phase 10).

`install_reputation` builds the context (`app.state.reputation`), registers the error handlers
and the identity lifecycle listener BEFORE connections' (it needs the opportunities and matches
that one erases). Installed last: it only READS other modules through their `application`
facades and nobody imports it. `reputation_lifespan` runs the periodic processing loop
(`reputation_interval_seconds`; 0 disables it, and so do the tests).
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from cupid_api.core.config import Settings
from cupid_api.core.jobs import jobs_of
from cupid_api.modules.connections.application.lifecycle import ConnectionsLifecycle
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.application.lifecycle import (
    ReputationLifecycle,
    ReputationSafetyListener,
)
from cupid_api.modules.reputation.application.processing import run_once
from cupid_api.modules.reputation.domain.policy import load_reputation_policy
from cupid_api.modules.reputation.presentation.errors import register_reputation_exception_handlers
from cupid_api.modules.safety.application.context import SafetyContext

logger = logging.getLogger("cupid_api.reputation")


def build_context(
    settings: Settings, identity: IdentityContainer | None = None
) -> ReputationContext:
    return ReputationContext(settings=settings, policy=load_reputation_policy(), identity=identity)


def install_reputation(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    app.state.reputation = build_context(settings, identity)
    register_reputation_exception_handlers(app)
    position = next(
        (i for i, item in enumerate(identity.listeners) if isinstance(item, ConnectionsLifecycle)),
        0,
    )
    identity.listeners.insert(position, ReputationLifecycle())
    safety: SafetyContext = app.state.safety
    safety.listeners.append(ReputationSafetyListener())  # only queues: order is irrelevant


async def _loop(app: FastAPI) -> None:
    ctx: ReputationContext = app.state.reputation
    interval = ctx.settings.reputation_interval_seconds
    job = jobs_of(app).register("reputation", interval)
    await asyncio.sleep(min(interval, 25))
    while True:
        try:
            with job.run():
                counts = await run_once(app.state.sessionmaker, ctx, ctx.now())
                if counts.get("processed") or counts.get("failed"):
                    logger.info("reputation run", extra={"counts": counts})
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("reputation run failed", extra={"error": type(exc).__name__})
        await asyncio.sleep(interval)


@asynccontextmanager
async def reputation_lifespan(app: FastAPI) -> AsyncIterator[None]:
    ctx: ReputationContext = app.state.reputation
    task: asyncio.Task[None] | None = None
    if ctx.settings.reputation_interval_seconds > 0 and ctx.settings.app_env != "test":
        task = asyncio.create_task(_loop(app), name="reputation")
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
