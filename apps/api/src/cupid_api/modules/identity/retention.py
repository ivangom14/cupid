"""Scheduled retention of identity data (Phase 13, A-01): runs `maintenance.purge`."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.db import set_local_timeouts
from cupid_api.core.jobs import periodic_job, single_runner
from cupid_api.modules.identity import maintenance
from cupid_api.modules.identity.application.container import IdentityContainer

logger = logging.getLogger("cupid_api.identity.retention")

_LOCK_KEY = 1
# Maintenance deletes may legitimately outlast the request statement timeout.
_STATEMENT_TIMEOUT_MS = 300_000


async def run_identity_retention(
    sessionmaker: async_sessionmaker[AsyncSession], now: datetime
) -> dict[str, int] | None:
    """One purge in one transaction. None when another instance is doing it."""
    async with single_runner(sessionmaker, _LOCK_KEY) as session:
        if session is None:
            return None
        await set_local_timeouts(session, statement_ms=_STATEMENT_TIMEOUT_MS)
        counts = await maintenance.purge(session, now)  # commits (releases the lock)
    if any(counts.values()):
        logger.info("identity retention", extra={"counts": counts})
    return counts


@asynccontextmanager
async def identity_retention_lifespan(app: FastAPI) -> AsyncIterator[None]:
    identity: IdentityContainer = app.state.identity

    async def tick() -> None:
        await run_identity_retention(app.state.sessionmaker, identity.clock.now())

    async with periodic_job(
        app,
        "identity-retention",
        app.state.settings.retention_interval_seconds,
        tick,
        logger,
    ):
        yield
