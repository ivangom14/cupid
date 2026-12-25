"""Wiring of the safety module (Phase 8).

`install_safety` runs BEFORE matchmaking/evaluations/connections so they can register their
`TargetResolver`s and `SafetyListener`s in `app.state.safety`. `safety_lifespan` reconciles
expired restrictions periodically (bookkeeping only: expiry is evaluated at read time anyway).
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from cupid_api.core.config import Settings
from cupid_api.core.jobs import jobs_of
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.safety.application.context import SafetyContext
from cupid_api.modules.safety.application.evasion import (
    SuspensionEvasionGuard,
    check_key_versions,
)
from cupid_api.modules.safety.application.evasion import purge as purge_evasion_guards
from cupid_api.modules.safety.application.lifecycle import SafetyLifecycle
from cupid_api.modules.safety.application.restrictions import reconcile_expired
from cupid_api.modules.safety.presentation.errors import register_safety_exception_handlers

logger = logging.getLogger("cupid_api.safety")


def install_safety(app: FastAPI, settings: Settings, identity: IdentityContainer) -> SafetyContext:
    ctx = SafetyContext(settings=settings, identity=identity)
    app.state.safety = ctx
    register_safety_exception_handlers(app)
    identity.listeners.append(SafetyLifecycle(settings))
    identity.registration_guards.append(SuspensionEvasionGuard(settings))  # B-01
    return ctx


async def _loop(app: FastAPI) -> None:
    ctx: SafetyContext = app.state.safety
    interval = ctx.settings.matchmaking_generation_interval_seconds
    job = jobs_of(app).register("safety", interval)
    await asyncio.sleep(min(interval, 15))
    while True:
        try:
            with job.run():
                await _tick(app, ctx)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # B-05: the type only (a traceback may carry PostgreSQL DETAIL with row data).
            logger.error("safety reconcile failed", extra={"error": type(exc).__name__})
        await asyncio.sleep(interval)


async def _tick(app: FastAPI, ctx: SafetyContext) -> None:
    async with app.state.sessionmaker() as session:
        done = await reconcile_expired(session, ctx, ctx.now())
        await session.commit()
    async with app.state.sessionmaker() as session:
        purged = await purge_evasion_guards(session, ctx.now())  # B-01 retention
        await session.commit()
    if done or purged:
        logger.info("safety reconcile", extra={"counts": {"expired": done, "guards": purged}})


@asynccontextmanager
async def safety_lifespan(app: FastAPI) -> AsyncIterator[None]:
    ctx: SafetyContext = app.state.safety
    # B-01: refuse to start if a suspension in force depends on a key that is not configured.
    async with app.state.sessionmaker() as session:
        await check_key_versions(session, ctx.settings, ctx.now())
    task: asyncio.Task[None] | None = None
    if ctx.settings.matchmaking_generation_interval_seconds > 0 and ctx.settings.app_env != "test":
        task = asyncio.create_task(_loop(app), name="safety")
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
