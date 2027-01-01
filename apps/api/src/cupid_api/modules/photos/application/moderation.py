"""Photo operations for the moderation module (Phase 8, ADR 0022 §6, ADR 0023).

Moderation never touches `profile_photos` directly: it changes a photo's moderation status, places
or releases the evidence hold on the ORIGINAL file (never a copy) and reads the bytes for a
moderator. Visibility changes are published to `core.account_changes` («photos») so that the
candidate index, assignments and recommendations are revalidated. Nothing here commits.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

import anyio
from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.modules.photos.application.ports import ObjectStorage
from cupid_api.modules.photos.application.queries import visible_statuses
from cupid_api.modules.photos.application.service import lock_account
from cupid_api.modules.photos.infrastructure.models import ProfilePhotoModel as P
from cupid_api.modules.profiles.domain.catalog import PhotoVariant

MODERATION_STATUSES = frozenset(
    {"not_reviewed", "approved", "rejected", "restricted", "removed", "needs_review"}
)


@dataclass(frozen=True, slots=True)
class PhotoOwnerRef:
    photo_id: uuid.UUID
    account_id: uuid.UUID
    position: int | None
    status: str
    moderation_status: str


async def photo_owner(session: AsyncSession, photo_id: uuid.UUID) -> PhotoOwnerRef | None:
    row = (
        await session.execute(
            select(P.id, P.account_id, P.position, P.status, P.moderation_status).where(
                P.id == photo_id
            )
        )
    ).one_or_none()
    return None if row is None else PhotoOwnerRef(*row)


async def set_moderation_status(
    session: AsyncSession,
    photo_id: uuid.UUID,
    status: str,
    now: datetime,
    *,
    changes: AccountChangeHub | None = None,
) -> PhotoOwnerRef | None:
    """Set the moderation state of a photo and publish the visibility change. None if unknown.

    The file is NOT deleted (evidence): it just stops being served to third parties."""
    if status not in MODERATION_STATUSES:
        msg = f"unknown moderation status: {status!r}"
        raise ValueError(msg)
    ref = await photo_owner(session, photo_id)
    if ref is None:
        return None
    await lock_account(session, ref.account_id)
    row = await session.get(P, photo_id, with_for_update=True)
    if row is None:
        return None
    before = row.moderation_status
    if before != status:
        row.moderation_status = status
        row.moderated_at = now
        row.updated_at = now
        await session.flush()
        visible = visible_statuses()
        if (before in visible) != (status in visible) and changes is not None:
            await changes.publish(session, row.account_id, "photos")
    return PhotoOwnerRef(row.id, row.account_id, row.position, row.status, row.moderation_status)


async def place_hold(session: AsyncSession, photo_id: uuid.UUID, until: datetime) -> bool:
    """Keep the ORIGINAL file at least until `until` (never shortens an existing hold)."""
    result = await session.execute(
        update(P)
        .where(
            P.id == photo_id,
            (P.moderation_hold_until.is_(None)) | (P.moderation_hold_until < until),
        )
        .values(moderation_hold_until=until)
    )
    return bool(result.rowcount)  # type: ignore[attr-defined]


async def set_hold(session: AsyncSession, photo_id: uuid.UUID, until: datetime | None) -> None:
    """Replace the hold (case closed: the retention period starts counting)."""
    await session.execute(update(P).where(P.id == photo_id).values(moderation_hold_until=until))


async def release_holds(session: AsyncSession, photo_ids: Collection[uuid.UUID]) -> int:
    """Drop the holds; the regular maintenance then deletes the files of deleted photos."""
    if not photo_ids:
        return 0
    result = await session.execute(
        update(P).where(P.id.in_(list(photo_ids))).values(moderation_hold_until=None)
    )
    return int(result.rowcount)  # type: ignore[attr-defined]


async def read_variant_for_moderation(
    session: AsyncSession, storage: ObjectStorage, photo_id: uuid.UUID, variant: PhotoVariant
) -> bytes | None:
    """The bytes of a photo for an authorised moderator (any state, held originals included)."""
    key = await session.scalar(select(P.storage_key).where(P.id == photo_id))
    if key is None:
        return None
    return await anyio.to_thread.run_sync(storage.open, key, variant)


def _awaiting_review() -> ColumnElement[bool]:
    """New photos, plus those the content scanner held back (`needs_review` that no moderator has
    touched; an escalation by a moderator sets `moderated_at` and leaves the queue as before)."""
    return or_(
        P.moderation_status == "not_reviewed",
        and_(P.moderation_status == "needs_review", P.moderated_at.is_(None)),
    )


async def review_queue(
    session: AsyncSession, after: tuple[datetime, uuid.UUID] | None, limit: int
) -> list[tuple[uuid.UUID, datetime, int | None]]:
    """Ready photos waiting for review, oldest first: `(photo id, created_at, position)`.
    Never the owner: a moderator reaches the person only through a case or an explicit id."""
    stmt = (
        select(P.id, P.created_at, P.position)
        .where(P.status == "ready", _awaiting_review())
        .order_by(P.created_at, P.id)
        .limit(limit)
    )
    if after is not None:
        from sqlalchemy import tuple_

        stmt = stmt.where(tuple_(P.created_at, P.id) > tuple_(after[0], after[1]))
    return [(r[0], r[1], r[2]) for r in (await session.execute(stmt)).all()]


async def count_review_queue(session: AsyncSession) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(P).where(P.status == "ready", _awaiting_review())
        )
        or 0
    )


async def owner_notices(
    session: AsyncSession, account_id: uuid.UUID
) -> list[tuple[uuid.UUID, str, datetime | None]]:
    """The owner's photos hidden by moderation: `(id, state, when)` (they may delete/replace)."""
    rows = await session.execute(
        select(P.id, P.moderation_status, P.moderated_at)
        .where(
            P.account_id == account_id,
            P.status == "ready",
            P.moderation_status.in_(("rejected", "restricted", "removed", "needs_review")),
        )
        .order_by(P.position)
    )
    return [(r[0], r[1], r[2]) for r in rows.all()]
