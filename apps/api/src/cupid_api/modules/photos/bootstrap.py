"""Wiring of the photos module (Phase 4).

`install_photos` builds the storage/processing container (`app.state.photos`), registers the
exception handler and the account-lifecycle listener. `photos_lifespan` runs the periodic
maintenance loop (expired uploads, deferred deletions, orphans, reconciliation).
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.core.config import Settings
from cupid_api.core.content_scan import build_content_scanner
from cupid_api.core.jobs import jobs_of
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.application.lifecycle import register_cleanup_probe
from cupid_api.modules.photos.application.container import PhotosContainer
from cupid_api.modules.photos.application.lifecycle import (
    PhotosLifecycle,
    photos_cleanup_pending,
)
from cupid_api.modules.photos.application.maintenance import run_photo_maintenance
from cupid_api.modules.photos.application.signing import MediaUrlSigner
from cupid_api.modules.photos.infrastructure.processing import PillowProcessor
from cupid_api.modules.photos.infrastructure.storage import LocalFileStorage
from cupid_api.modules.photos.presentation.errors import register_photo_exception_handlers

logger = logging.getLogger("cupid_api.photos")


def build_photos_container(
    settings: Settings, identity: IdentityContainer, changes: AccountChangeHub | None = None
) -> PhotosContainer:
    return PhotosContainer(
        settings=settings,
        identity=identity,
        storage=LocalFileStorage(settings.media_root),
        processor=PillowProcessor(settings.photo_processing_concurrency),
        signer=MediaUrlSigner(settings.media_signing_key(), settings.media_url_ttl_seconds),
        changes=changes,
        scanner=build_content_scanner(settings),
    )


def install_photos(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    """Register the photos container, handlers and listeners (once per app instance)."""
    container = build_photos_container(
        settings, identity, getattr(app.state, "account_changes", None)
    )
    app.state.photos = container
    register_photo_exception_handlers(app)
    identity.listeners.append(PhotosLifecycle(container))
    register_cleanup_probe(identity, photos_cleanup_pending)


async def _maintenance_loop(app: FastAPI) -> None:
    container: PhotosContainer = app.state.photos
    interval = container.settings.photo_maintenance_interval_seconds
    job = jobs_of(app).register("photo-maintenance", interval)
    await asyncio.sleep(min(interval, 15))
    while True:
        try:
            with job.run():
                report = await run_photo_maintenance(
                    app.state.sessionmaker, container.storage, container.settings, container.now()
                )
                if report.ran and any(v for k, v in report.as_counts().items() if k != "ran"):
                    logger.info("photo maintenance", extra={"counts": report.as_counts()})
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("photo maintenance failed", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(interval)


@asynccontextmanager
async def photos_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start/stop the background maintenance loop (disabled when the interval is 0)."""
    task: asyncio.Task[None] | None = None
    if app.state.photos.settings.photo_maintenance_interval_seconds > 0:
        task = asyncio.create_task(_maintenance_loop(app), name="photo-maintenance")
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
