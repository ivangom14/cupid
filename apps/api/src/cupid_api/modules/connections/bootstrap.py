"""Wiring of the connections module (Phase 7).

`install_connections` builds the context (`app.state.connections`), registers the error handlers
and the identity lifecycle listener BEFORE evaluations' and matchmaking's (it needs the pairs and
votes they detach on account deletion). `connections_lifespan` runs the periodic generation +
expiry loop (same interval as the matchmaking loop; 0 disables it, and so do the tests).
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.core.jobs import jobs_of, periodic_job, single_runner
from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.expiry import expire_due
from cupid_api.modules.connections.application.generation import run_generation
from cupid_api.modules.connections.application.lifecycle import ConnectionsLifecycle
from cupid_api.modules.connections.application.media import ConnectionMediaSigner
from cupid_api.modules.connections.application.reconcile import purge
from cupid_api.modules.connections.application.safety_hooks import (
    ConnectionsSafetyListener,
    ConnectionTargetResolver,
)
from cupid_api.modules.connections.domain.policy import load_recommendation_policy
from cupid_api.modules.connections.presentation.errors import (
    register_connections_exception_handlers,
)
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.safety.application.context import SafetyContext

logger = logging.getLogger("cupid_api.connections")

_RETENTION_LOCK_KEY = 4


def build_context(
    settings: Settings, matchmaking: MatchmakingContext, identity: IdentityContainer | None = None
) -> ConnectionsContext:
    policy = load_recommendation_policy(settings.connections_policy_preset)
    return ConnectionsContext(
        settings=settings,
        policy=policy,
        matchmaking=matchmaking,
        signer=ConnectionMediaSigner(
            settings.connection_media_signing_key(), policy.media_url_ttl_seconds
        ),
        identity=identity,
    )


def install_connections(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    """Register context, handlers and the lifecycle listener (after evaluations is installed)."""
    ctx = build_context(settings, app.state.matchmaking, identity)
    app.state.connections = ctx
    register_connections_exception_handlers(app)
    # First of all lifecycle listeners that touch pairs/votes: it needs them intact.
    identity.listeners.insert(0, ConnectionsLifecycle(ctx))
    # Phase 8: resolvers for «recommendation»/«match» handles and the block listener, which must run
    # BEFORE matchmaking's (the opportunity and the match are closed before the pair is).
    safety: SafetyContext = app.state.safety
    safety.register_resolver(ConnectionTargetResolver())
    safety.listeners.insert(0, ConnectionsSafetyListener())


async def _loop(app: FastAPI) -> None:
    ctx: ConnectionsContext = app.state.connections
    interval = ctx.settings.matchmaking_generation_interval_seconds
    job = jobs_of(app).register("connections", interval)
    await asyncio.sleep(min(interval, 20))
    while True:
        try:
            with job.run():
                now = ctx.now()
                report = await run_generation(app.state.sessionmaker, ctx, now)
                async with app.state.sessionmaker() as session:
                    expired = await expire_due(session, ctx, now, limit=ctx.policy.expiry_batch)
                    await session.commit()
                if report.created or expired:
                    logger.info(
                        "connections run",
                        extra={"counts": {**report.as_counts(), "expired": expired}},
                    )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("connections run failed", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(interval)


@asynccontextmanager
async def connections_lifespan(app: FastAPI) -> AsyncIterator[None]:
    ctx: ConnectionsContext = app.state.connections
    task: asyncio.Task[None] | None = None
    if ctx.settings.matchmaking_generation_interval_seconds > 0 and ctx.settings.app_env != "test":
        task = asyncio.create_task(_loop(app), name="connections")
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


async def run_connections_retention(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: ConnectionsContext
) -> dict[str, int] | None:
    """Scheduled purge of old operations and events (A-01). None when another instance does it."""
    async with single_runner(sessionmaker, _RETENTION_LOCK_KEY) as guard:
        if guard is None:
            return None
        counts = await purge(sessionmaker, ctx, ctx.now())
    if any(counts.values()):
        logger.info("connections retention", extra={"counts": counts})
    return counts


@asynccontextmanager
async def connections_retention_lifespan(app: FastAPI) -> AsyncIterator[None]:
    ctx: ConnectionsContext = app.state.connections

    async def tick() -> None:
        await run_connections_retention(app.state.sessionmaker, ctx)

    async with periodic_job(
        app,
        "connections-retention",
        ctx.settings.retention_interval_seconds,
        tick,
        logger,
    ):
        yield
