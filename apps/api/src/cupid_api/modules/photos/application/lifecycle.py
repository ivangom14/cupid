"""Account-lifecycle listener of the photos module (contract §3)."""

import logging
import uuid
from datetime import datetime

import anyio
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.photos.application.container import PhotosContainer
from cupid_api.modules.photos.application.service import lock_account
from cupid_api.modules.photos.infrastructure.models import ProfilePhotoModel as P

logger = logging.getLogger("cupid_api.photos")


class PhotosLifecycle:
    def __init__(self, container: PhotosContainer) -> None:
        self._c = container

    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        """Cut access to every photo at once; files are removed right after the commit."""
        await lock_account(session, account_id)
        await session.execute(
            update(P)
            .where(P.account_id == account_id, P.status != "deleted")
            .values(status="deleted", position=None, deleted_at=now, updated_at=now)
        )

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        """Photos do not depend on any consent (profiles decide what is visible)."""

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        """Delete the files now (grace period 0). True if anything is left for the maintenance."""
        try:
            rows = (
                await session.execute(
                    select(P.id, P.storage_key).where(
                        P.account_id == account_id,
                        P.status == "deleted",
                        # Phase 8: files held as moderation evidence wait for maintenance.
                        or_(
                            P.moderation_hold_until.is_(None),
                            P.moderation_hold_until <= self._c.now(),
                        ),
                    )
                )
            ).all()
            done: list[uuid.UUID] = []
            for photo_id, key in rows:
                try:
                    await anyio.to_thread.run_sync(self._c.storage.delete, key)
                except OSError:
                    logger.warning("could not delete files of a deleted account; will retry")
                    continue
                done.append(photo_id)
            if done:
                await session.execute(delete(P).where(P.id.in_(done)))
            await session.commit()
            left = await session.scalar(
                select(func.count())
                .select_from(P)
                .where(
                    P.account_id == account_id,
                    P.status == "deleted",
                    # Held evidence is not "pending": reporting it would tip off the subject of a
                    # case (second security review, Phase 15). It waits for the maintenance.
                    or_(
                        P.moderation_hold_until.is_(None),
                        P.moderation_hold_until <= self._c.now(),
                    ),
                )
            )
            return bool(left)
        except Exception as exc:
            # B-05: the type only (a traceback may carry PostgreSQL DETAIL with row data).
            logger.warning(
                "photo cleanup after account deletion failed",
                extra={"error_type": type(exc).__name__},
            )
            return True


async def photos_cleanup_pending(session: AsyncSession, account_id: uuid.UUID) -> bool:
    """Deletion-receipt probe (Phase 15): photo files of the account not yet erased because a
    deletion failed. Files held as moderation evidence are not reported (that would reveal a
    case to its subject); the public texts say that legally retained evidence may be kept."""
    left = await session.scalar(
        select(func.count())
        .select_from(P)
        .where(
            P.account_id == account_id,
            or_(P.moderation_hold_until.is_(None), P.moderation_hold_until <= func.now()),
        )
    )
    return bool(left)
