"""Wiring of the moderation module (Phase 8).

`install_moderation` runs AFTER `install_connections`: it builds the module context from
`app.state.safety` / `app.state.photos`, applies the photo publication policy, registers the error
handlers and the account-deletion listener. Restriction expiry is evaluated at read time and
bookkeeping runs with `make moderation-reconcile`; the only background loop is the retention
purge (`moderation_retention_lifespan`, Phase 13).
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from cupid_api.core.config import Settings
from cupid_api.core.jobs import periodic_job
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.moderation.application import retention
from cupid_api.modules.moderation.application.context import ModerationContext
from cupid_api.modules.moderation.application.lifecycle import ModerationLifecycle
from cupid_api.modules.moderation.presentation.errors import register_moderation_exception_handlers
from cupid_api.modules.photos.application.queries import configure_publication_policy

logger = logging.getLogger("cupid_api.moderation")


def install_moderation(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    ctx = ModerationContext(
        settings=settings,
        safety=app.state.safety,
        identity=identity,
        photos=getattr(app.state, "photos", None),
        changes=getattr(app.state, "account_changes", None),
    )
    app.state.moderation = ctx
    configure_publication_policy(settings.photo_publication_policy or "post_review")
    register_moderation_exception_handlers(app)
    identity.listeners.append(ModerationLifecycle())


@asynccontextmanager
async def moderation_retention_lifespan(app: FastAPI) -> AsyncIterator[None]:
    ctx: ModerationContext = app.state.moderation
    identity: IdentityContainer = app.state.identity

    async def tick() -> None:
        counts = await retention.run_retention(app.state.sessionmaker, identity.clock.now())
        if any(counts.values()):
            logger.info("moderation retention", extra={"counts": counts})

    async with periodic_job(
        app,
        "moderation-retention",
        ctx.settings.retention_interval_seconds,
        tick,
        logger,
    ):
        yield
