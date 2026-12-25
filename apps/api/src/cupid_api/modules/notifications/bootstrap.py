"""Wiring of the notifications module (Phase 12, ADR 0027). OWNER: subagent A completes it.

`install_notifications` builds the context (`app.state.notifications`), registers the error
handlers and the identity lifecycle listener (erases devices, notifications and pending work of a
deleted account). Installed LAST: it only READS other modules through their `application`
facades (`*/application/notification_facts.py`) and nobody imports it.
`notifications_lifespan` runs the periodic loop (`notifications_interval_seconds`; 0 disables it,
and so do the tests).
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
from cupid_api.modules.notifications.application.context import NotificationsContext
from cupid_api.modules.notifications.application.lifecycle import NotificationsLifecycle
from cupid_api.modules.notifications.application.ports import PushProvider
from cupid_api.modules.notifications.application.runner import run_once
from cupid_api.modules.notifications.infrastructure.expo import ExpoPushProvider
from cupid_api.modules.notifications.infrastructure.fake import FakePushProvider
from cupid_api.modules.notifications.presentation.errors import (
    register_notification_exception_handlers,
)

logger = logging.getLogger("cupid_api.notifications")


def build_provider(settings: Settings) -> PushProvider | None:
    if settings.push_provider == "expo":
        token = settings.expo_access_token
        return ExpoPushProvider(
            None if token is None else token.get_secret_value(),
            settings.expo_push_timeout_seconds,
        )
    if settings.push_provider == "fake":
        return FakePushProvider()
    return None


def build_context(
    settings: Settings, identity: IdentityContainer | None = None
) -> NotificationsContext:
    return NotificationsContext(
        settings=settings, provider=build_provider(settings), identity=identity
    )


def install_notifications(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    app.state.notifications = build_context(settings, identity)
    register_notification_exception_handlers(app)
    identity.listeners.append(NotificationsLifecycle())


async def _loop(app: FastAPI) -> None:
    ctx: NotificationsContext = app.state.notifications
    interval = ctx.settings.notifications_interval_seconds
    job = jobs_of(app).register("notifications", interval)
    await asyncio.sleep(min(interval, 10))
    while True:
        try:
            with job.run():
                counts = await run_once(app.state.sessionmaker, ctx, ctx.now())
                busy = {k: v for k, v in counts.items() if v}
                if busy:
                    logger.info("notifications run", extra={"counts": busy})
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("notifications run failed", extra={"error": type(exc).__name__})
        await asyncio.sleep(interval)


@asynccontextmanager
async def notifications_lifespan(app: FastAPI) -> AsyncIterator[None]:
    ctx: NotificationsContext = app.state.notifications
    task: asyncio.Task[None] | None = None
    if ctx.settings.notifications_interval_seconds > 0 and ctx.settings.app_env != "test":
        task = asyncio.create_task(_loop(app), name="notifications")
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
