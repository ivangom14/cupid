"""Read interface for other modules (profiles) — contract §7."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.photos.application.signing import MediaUrlSigner
from cupid_api.modules.photos.infrastructure.models import ProfilePhotoModel as P
from cupid_api.modules.profiles.domain.catalog import PhotoVariant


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
        select(func.count()).select_from(P).where(P.account_id == account_id, P.status == "ready")
    )
    return int(result.scalar_one())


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
