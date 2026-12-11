"""Wire schemas of the photos module (Phase 4 contract §2.2). Written by the orchestrator."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import ConfigDict, Field
from pydantic.alias_generators import to_camel

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.profiles.domain.catalog import (
    PhotoModerationStatus,
    PhotoProcessingStatus,
)
from cupid_api.modules.profiles.presentation.schemas import PhotoCrop

InputId = Annotated[str, Field(max_length=64)]


class _Input(ApiModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class PhotoCropInput(_Input):
    x: float
    y: float
    width: float
    height: float


class PhotoUploadRequest(_Input):
    """Reserve a slot. Idempotent by `clientUploadId` (a UUID the client keeps per attempt)."""

    client_upload_id: UUID
    mime_type: InputId
    byte_size: int = Field(ge=1)
    crop: PhotoCropInput | None = None
    # Replace this photo once the new one is ready (the old one is kept if the upload fails).
    replaces_photo_id: UUID | None = None


class PhotoCropUpdate(_Input):
    crop: PhotoCropInput


class PhotoOrder(_Input):
    photo_ids: Annotated[list[UUID], Field(max_length=6)]


class PhotoUrls(ApiModel):
    """Signed paths relative to the API origin (`/api/v1/media/...`); valid until urlsExpireAt."""

    full: str
    thumb: str


class PhotoMeta(ApiModel):
    id: UUID
    position: int
    width: int
    height: int
    mime_type: str  # of the served variants (image/webp)
    byte_size: int
    processing_status: PhotoProcessingStatus
    moderation_status: PhotoModerationStatus
    crop: PhotoCrop | None
    urls: PhotoUrls
    urls_expire_at: datetime
    created_at: datetime


class PhotoUpload(ApiModel):
    photo_id: UUID
    status: PhotoProcessingStatus
    # Relative path for the binary PUT (`/api/v1/me/photos/{id}/content`).
    upload_path: str
    expires_at: datetime
    # Present once the photo is ready (idempotent replay of a finished upload).
    photo: PhotoMeta | None = None
