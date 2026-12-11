"""Database rows -> wire schemas."""

from datetime import datetime

from cupid_api.modules.photos.application.signing import MediaUrlSigner
from cupid_api.modules.photos.infrastructure.models import ProfilePhotoModel as P
from cupid_api.modules.photos.presentation import schemas as s
from cupid_api.modules.profiles.domain.catalog import (
    PhotoModerationStatus,
    PhotoProcessingStatus,
    PhotoVariant,
)
from cupid_api.modules.profiles.presentation.schemas import PhotoCrop


def to_meta(row: P, signer: MediaUrlSigner, now: datetime) -> s.PhotoMeta:
    crop = (
        PhotoCrop(x=row.crop_x, y=row.crop_y, width=row.crop_width, height=row.crop_height)
        if row.crop_x is not None
        and row.crop_y is not None
        and row.crop_width is not None
        and row.crop_height is not None
        else None
    )
    return s.PhotoMeta(
        id=row.id,
        position=row.position or 0,
        width=row.width or 0,
        height=row.height or 0,
        mime_type=row.mime_type,
        byte_size=row.byte_size or 0,
        processing_status=PhotoProcessingStatus(row.status),
        moderation_status=PhotoModerationStatus(row.moderation_status),
        crop=crop,
        urls=s.PhotoUrls(
            full=signer.sign(row.id, PhotoVariant.FULL, now),
            thumb=signer.sign(row.id, PhotoVariant.THUMB, now),
        ),
        urls_expire_at=signer.expires_at(now),
        created_at=row.created_at,
    )
