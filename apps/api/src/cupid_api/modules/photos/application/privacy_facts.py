"""Metadata of the requester's own photos for the export (Phase 15).

Never storage keys, paths, URLs or bytes.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.privacy_facts import capped
from cupid_api.modules.photos.infrastructure.models import ProfilePhotoModel


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    rows, truncated = await capped(
        session,
        sa.select(ProfilePhotoModel)
        .where(ProfilePhotoModel.account_id == account_id)
        .order_by(ProfilePhotoModel.created_at, ProfilePhotoModel.id),
    )
    return {
        "photos": [
            {
                "id": p.id,
                "position": p.position,
                "status": p.status,
                "moderationStatus": p.moderation_status,
                "width": p.width,
                "height": p.height,
                "crop": None
                if p.crop_x is None
                else {
                    "x": p.crop_x,
                    "y": p.crop_y,
                    "width": p.crop_width,
                    "height": p.crop_height,
                },
                "createdAt": p.created_at,
                "deletedAt": p.deleted_at,
            }
            for p in rows
        ],
        "note": "Los archivos de imagen no van en este documento.",
        "truncated": truncated,
    }
