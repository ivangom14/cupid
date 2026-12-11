"""Wiring of the profiles module (Phase 4).

`install_profiles` registers the exception handlers, the photo directory (the only dependency on
the photos module, resolved lazily) and the account-lifecycle listener (consent withdrawal,
account deletion) in the identity container.
"""

from datetime import datetime
from uuid import UUID

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.profiles.application.lifecycle import ProfilesLifecycleListener
from cupid_api.modules.profiles.application.ports import PhotoRef
from cupid_api.modules.profiles.presentation.errors import register_profile_exception_handlers


class PhotosModuleDirectory:
    """`PhotoDirectory` backed by the photos module's query interface (contract §7).

    Imports are lazy so that profiles starts even if the photos module is not wired.
    """

    def __init__(self, app: FastAPI) -> None:
        self._app = app

    async def count_ready(self, session: AsyncSession, account_id: UUID) -> int:
        from cupid_api.modules.photos.application.queries import count_ready_photos

        return await count_ready_photos(session, account_id)

    async def summaries(
        self, session: AsyncSession, account_id: UUID, now: datetime
    ) -> list[PhotoRef]:
        from cupid_api.modules.photos.application.queries import photo_summaries

        container = getattr(self._app.state, "photos", None)
        if container is None:
            return []
        found = await photo_summaries(session, account_id, container.signer, now)
        return [PhotoRef(p.id, p.position, p.width, p.height, p.full_url, p.crop) for p in found]


def install_profiles(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    """Register handlers and listeners. Idempotent per app instance."""
    if getattr(app.state, "profiles_installed", False):
        return
    app.state.profiles_installed = True
    app.state.profile_photos = PhotosModuleDirectory(app)
    register_profile_exception_handlers(app)
    identity.listeners.append(ProfilesLifecycleListener())
