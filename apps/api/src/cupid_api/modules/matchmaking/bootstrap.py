"""Wiring of the matchmaking module (Phase 5).

`install_matchmaking` builds the context (`app.state.matchmaking`), subscribes the candidate-index
listeners to the account-change hub and to the identity lifecycle, and registers the error
handlers. `matchmaking_lifespan` runs the background loop (pair generation + assignment expiry)
every `MATCHMAKING_GENERATION_INTERVAL_SECONDS`; 0 disables it and so do the tests.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.core.config import Settings
from cupid_api.core.jobs import jobs_of
from cupid_api.core.llm import build_text_generator
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.matchmaking.application.assignment import expire_assignments
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.generation import run_generation
from cupid_api.modules.matchmaking.application.media import AssignmentMediaSigner
from cupid_api.modules.matchmaking.application.safety_hooks import (
    AssignmentTargetResolver,
    MatchmakingSafetyListener,
)
from cupid_api.modules.matchmaking.application.sync import (
    MatchmakingChangeListener,
    MatchmakingLifecycle,
)
from cupid_api.modules.matchmaking.domain.config import load_engine_config
from cupid_api.modules.matchmaking.presentation.errors import (
    register_matchmaking_exception_handlers,
)
from cupid_api.modules.safety.application.context import SafetyContext

logger = logging.getLogger("cupid_api.matchmaking")


def build_context(
    settings: Settings, identity: IdentityContainer | None = None
) -> MatchmakingContext:
    config = load_engine_config(settings.matchmaking_config_path)
    return MatchmakingContext(
        settings=settings,
        config=config,
        signer=AssignmentMediaSigner(
            settings.assignment_media_signing_key(), config.media_url_ttl_seconds
        ),
        identity=identity,
        generator=build_text_generator(settings),
    )


def install_matchmaking(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    """Register context, handlers and listeners (once per app instance)."""
    ctx = build_context(settings, identity)
    app.state.matchmaking = ctx
    register_matchmaking_exception_handlers(app)
    hub: AccountChangeHub = app.state.account_changes
    hub.listeners.append(MatchmakingChangeListener(ctx))
    identity.listeners.append(MatchmakingLifecycle(ctx))
    # Phase 8: «assignment + side» handles and the effects of blocks/restrictions on pairs,
    # assignments and the candidate index (connections' listener runs before this one).
    safety: SafetyContext = app.state.safety
    safety.register_resolver(AssignmentTargetResolver(ctx))
    safety.listeners.append(MatchmakingSafetyListener(ctx))


async def _loop(app: FastAPI) -> None:
    ctx: MatchmakingContext = app.state.matchmaking
    interval = ctx.settings.matchmaking_generation_interval_seconds
    job = jobs_of(app).register("matchmaking", interval)
    await asyncio.sleep(min(interval, 10))
    while True:
        try:
            with job.run():
                now = ctx.now()
                report = await run_generation(app.state.sessionmaker, ctx, now)
                async with app.state.sessionmaker() as session:
                    expired = await expire_assignments(session, ctx, now, limit=500)
                    await session.commit()
                if report.ran and (report.pairs_created or report.pairs_reactivated or expired):
                    logger.info(
                        "matchmaking run",
                        extra={"counts": {**report.as_counts(), "expired": expired}},
                    )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("matchmaking run failed", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(interval)


@asynccontextmanager
async def matchmaking_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start/stop the background loop (disabled when the interval is 0 and in tests)."""
    ctx: MatchmakingContext = app.state.matchmaking
    task: asyncio.Task[None] | None = None
    if ctx.settings.matchmaking_generation_interval_seconds > 0 and ctx.settings.app_env != "test":
        task = asyncio.create_task(_loop(app), name="matchmaking")
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
