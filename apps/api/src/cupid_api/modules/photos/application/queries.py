"""Read interface for other modules (profiles) — contract §7.

Phase 8: every function that serves OTHER people (counts, refs, bytes) applies the publication
policy (`public_photo_clause`); the owner's own views (`photo_summaries`) keep every ready photo."""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

import anyio
from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.photos.application.ports import ObjectStorage
from cupid_api.modules.photos.application.signing import MediaUrlSigner
from cupid_api.modules.photos.infrastructure.models import ProfilePhotoModel as P
from cupid_api.modules.profiles.domain.catalog import PhotoVariant

# ---- Phase 8 (ADR 0023): what OTHER people may see ----
# `post_review`: not yet reviewed photos are visible; `pre_review`: only approved ones. Never
# visible to third parties: rejected, restricted, removed, needs_review. The owner always sees
# their own photos (`photo_summaries`, the owner endpoints) with their state.
VISIBLE_POST_REVIEW = ("not_reviewed", "approved")
VISIBLE_PRE_REVIEW = ("approved",)
_publication_policy = "post_review"


def configure_publication_policy(policy: str) -> None:
    """Set once at start-up from `PHOTO_PUBLICATION_POLICY` (`install_moderation`)."""
    global _publication_policy
    if policy not in ("post_review", "pre_review"):
        msg = f"unknown photo publication policy: {policy!r}"
        raise ValueError(msg)
    _publication_policy = policy


def publication_policy() -> str:
    return _publication_policy


def visible_statuses() -> tuple[str, ...]:
    return VISIBLE_PRE_REVIEW if _publication_policy == "pre_review" else VISIBLE_POST_REVIEW


def public_photo_clause() -> ColumnElement[bool]:
    """SQL predicate: a ready photo that third parties may see (matchmaking/connections reuse)."""
    return and_(P.status == "ready", P.moderation_status.in_(visible_statuses()))


@dataclass(frozen=True, slots=True)
class PhotoSummary:
    id: uuid.UUID
    position: int
    width: int
    height: int
    full_url: str
    thumb_url: str
    crop: tuple[float, float, float, float] | None


async def count_ready_photos(session: AsyncSession, account_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count()).select_from(P).where(P.account_id == account_id, public_photo_clause())
    )
    return int(result.scalar_one())


@dataclass(frozen=True, slots=True)
class PhotoRefLite:
    """A ready photo as another module may know it: NO storage key, no URL (Phase 5 §3.1)."""

    id: uuid.UUID
    position: int
    width: int
    height: int
    crop: tuple[float, float, float, float] | None


def _crop_tuple(row: P) -> tuple[float, float, float, float] | None:
    if (
        row.crop_x is None
        or row.crop_y is None
        or row.crop_width is None
        or row.crop_height is None
    ):
        return None
    return (row.crop_x, row.crop_y, row.crop_width, row.crop_height)


async def count_ready_photos_many(
    session: AsyncSession, account_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Ready photos per account (one query); accounts without photos are absent."""
    ids = list(set(account_ids))
    if not ids:
        return {}
    rows = await session.execute(
        select(P.account_id, func.count())
        .where(P.account_id.in_(ids), public_photo_clause())
        .group_by(P.account_id)
    )
    return {row[0]: int(row[1]) for row in rows.all()}


async def ready_photo_refs_many(
    session: AsyncSession, account_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[PhotoRefLite]]:
    """Ready photos of many accounts in position order (one query, no N+1)."""
    ids = list(set(account_ids))
    if not ids:
        return {}
    rows = await session.scalars(
        select(P)
        .where(P.account_id.in_(ids), public_photo_clause())
        .order_by(P.account_id, P.position)
        .execution_options(populate_existing=True)
    )
    out: dict[uuid.UUID, list[PhotoRefLite]] = {}
    for row in rows.all():
        out.setdefault(row.account_id, []).append(
            PhotoRefLite(
                row.id, row.position or 0, row.width or 0, row.height or 0, _crop_tuple(row)
            )
        )
    return out


async def read_ready_variant(
    session: AsyncSession,
    storage: ObjectStorage,
    account_id: uuid.UUID,
    position: int,
    variant: PhotoVariant,
) -> tuple[uuid.UUID, bytes] | None:
    """The bytes of the READY photo at `position` of `account_id`, or None (any failure)."""
    row = (
        await session.execute(
            select(P.id, P.storage_key).where(
                P.account_id == account_id, public_photo_clause(), P.position == position
            )
        )
    ).one_or_none()
    if row is None:
        return None
    data = await anyio.to_thread.run_sync(storage.open, row.storage_key, variant)
    return (row.id, data) if data is not None else None


async def ready_photo_id_at(
    session: AsyncSession, account_id: uuid.UUID, position: int
) -> uuid.UUID | None:
    """Id of the ready photo at `position` (used to bind a signature; never sent to clients)."""
    return await session.scalar(
        select(P.id).where(
            P.account_id == account_id, public_photo_clause(), P.position == position
        )
    )


async def photo_summaries(
    session: AsyncSession, account_id: uuid.UUID, signer: MediaUrlSigner, now: datetime
) -> list[PhotoSummary]:
    rows = (
        await session.scalars(
            select(P).where(P.account_id == account_id, P.status == "ready").order_by(P.position)
        )
    ).all()
    return [
        PhotoSummary(
            id=row.id,
            position=row.position or 0,
            width=row.width or 0,
            height=row.height or 0,
            full_url=signer.sign(row.id, PhotoVariant.FULL, now),
            thumb_url=signer.sign(row.id, PhotoVariant.THUMB, now),
            crop=(
                (row.crop_x, row.crop_y, row.crop_width, row.crop_height)
                if row.crop_x is not None
                and row.crop_y is not None
                and row.crop_width is not None
                and row.crop_height is not None
                else None
            ),
        )
        for row in rows
    ]


async def pending_storage_cleanup(session: AsyncSession, account_id: uuid.UUID) -> bool:
    """True while files of this account (deleted photos) may still exist."""
    result = await session.execute(
        select(func.count()).select_from(P).where(P.account_id == account_id)
    )
    return int(result.scalar_one()) > 0
