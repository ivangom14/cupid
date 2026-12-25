"""Wiring of the evaluations module (Phase 6).

`install_evaluations` builds the context (`app.state.evaluations`), checks that the engine's
per-pair cap equals the policy's evaluations-per-cycle (ONE source of truth), subscribes to the
account-change hub AFTER matchmaking (its listener must see the pair state matchmaking left) and
registers the identity lifecycle listener BEFORE matchmaking's (it needs the links matchmaking
erases). `evaluations_lifespan` records the active policy (a changed content under the same
version stops the start-up) and runs the periodic cycle sweep (same interval as the matchmaking
loop; 0 disables it, and so do the tests).
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace

from fastapi import FastAPI

from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.core.config import Settings
from cupid_api.core.jobs import jobs_of
from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.application.cycles import (
    EvaluationsChangeListener,
    sweep_cycles,
)
from cupid_api.modules.evaluations.application.lifecycle import EvaluationsLifecycle
from cupid_api.modules.evaluations.application.policy import register_policy
from cupid_api.modules.evaluations.domain.policy import EvaluationsPolicy, load_policy
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.sync import MatchmakingLifecycle

logger = logging.getLogger("cupid_api.evaluations")


def apply_policy_cap(matchmaking: MatchmakingContext, policy: EvaluationsPolicy) -> None:
    """The per-pair assignment cap IS the evaluations-per-cycle of the policy: the policy is the
    single source. At start-up the engine's cap takes the policy's value (a different value in
    the engine file is overridden and logged, never a reason to fail)."""
    wanted = policy.support.max_evaluations_per_cycle
    cap = matchmaking.config.max_assignments_per_pair
    if cap != wanted:
        logger.info(
            "evaluations: matchmaking max_assignments_per_pair %s -> %s (policy %s)",
            cap,
            wanted,
            policy.support.version,
        )
        matchmaking.config = replace(matchmaking.config, max_assignments_per_pair=wanted)


def build_context(
    settings: Settings, matchmaking: MatchmakingContext, identity: IdentityContainer | None = None
) -> EvaluationsContext:
    policy = load_policy(settings.evaluations_policy_file, settings.evaluations_policy_preset)
    apply_policy_cap(matchmaking, policy)
    return EvaluationsContext(
        settings=settings, policy=policy, matchmaking=matchmaking, identity=identity
    )


def install_evaluations(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    """Register the context and the listeners (once per app instance; after matchmaking)."""
    matchmaking: MatchmakingContext = app.state.matchmaking
    ctx = build_context(settings, matchmaking, identity)
    app.state.evaluations = ctx
    hub: AccountChangeHub = app.state.account_changes
    hub.listeners.append(EvaluationsChangeListener(ctx))
    lifecycle = EvaluationsLifecycle(ctx, app.state.sessionmaker)
    position = next(
        (i for i, item in enumerate(identity.listeners) if isinstance(item, MatchmakingLifecycle)),
        len(identity.listeners),
    )
    identity.listeners.insert(position, lifecycle)


async def _loop(app: FastAPI) -> None:
    ctx: EvaluationsContext = app.state.evaluations
    interval = ctx.settings.matchmaking_generation_interval_seconds
    job = jobs_of(app).register("evaluations", interval)
    await asyncio.sleep(min(interval, 15))
    while True:
        try:
            with job.run():
                report = await sweep_cycles(app.state.sessionmaker, ctx, ctx.now())
                if report.opened:
                    logger.info("evaluations cycles", extra={"counts": report.as_counts()})
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("evaluations cycle sweep failed", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(interval)


@asynccontextmanager
async def evaluations_lifespan(app: FastAPI) -> AsyncIterator[None]:
    ctx: EvaluationsContext = app.state.evaluations
    # A version recorded with different content stops the start-up (`PolicyConflictError`).
    await register_policy(app.state.sessionmaker, ctx.policy, ctx.now())
    task: asyncio.Task[None] | None = None
    if ctx.settings.matchmaking_generation_interval_seconds > 0 and ctx.settings.app_env != "test":
        task = asyncio.create_task(_loop(app), name="evaluations")
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
