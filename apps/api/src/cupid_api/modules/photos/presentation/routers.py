"""HTTP routers of the photos module (Phase 4 contract §2.2).

`/me/photos/*`: identity only from the access token. `/media/photos/*`: no Authorization header
(served to `<img>`); HMAC-signed, short-lived URLs plus a database check on every request.
Stubs written by the orchestrator; implemented by subagent B.
"""

from typing import Annotated, Any
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application.facts import account_facts
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.photos.application.container import PhotosContainer
from cupid_api.modules.photos.application.service import PhotoService, ReserveInput
from cupid_api.modules.photos.domain.crop import Crop
from cupid_api.modules.photos.domain.errors import not_found
from cupid_api.modules.photos.infrastructure.models import ProfilePhotoModel
from cupid_api.modules.photos.presentation import schemas as s
from cupid_api.modules.photos.presentation.mapping import to_meta
from cupid_api.modules.profiles.domain.catalog import PhotoProcessingStatus, PhotoVariant
from cupid_api.modules.profiles.presentation.schemas import ProblemDetail
from cupid_api.modules.safety.domain.vocabulary import Capability
from cupid_api.modules.safety.presentation.dependencies import member

_PROBLEM = {"model": ProblemDetail}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    404: {**_PROBLEM, "description": "Photo not found."},
    409: {**_PROBLEM, "description": "Photo limit reached or upload no longer pending."},
    413: {**_PROBLEM, "description": "File too large."},
    415: {**_PROBLEM, "description": "Unsupported media type."},
    422: {**_PROBLEM, "description": "Validation failed."},
    429: {**_PROBLEM, "description": "Too many uploads."},
}

photos_router = APIRouter(prefix="/me/photos", tags=["photos"], responses=_RESPONSES)
media_router = APIRouter(
    prefix="/media",
    tags=["media"],
    responses={422: {**_PROBLEM, "description": "Invalid query."}},
)

# Phase 8: reading my photos and deleting one only need an unsuspended account; reserving or
# uploading, reframing and reordering change PUBLIC content and need the `publish` capability.
Caller = Annotated[AuthenticatedAccount, member()]
Publisher = Annotated[AuthenticatedAccount, member(Capability.PUBLISH)]


def get_photos(request: Request) -> PhotosContainer:
    container: PhotosContainer = request.app.state.photos
    return container


Container = Annotated[PhotosContainer, Depends(get_photos)]
Session = Annotated[AsyncSession, Depends(get_session)]


def _crop(raw: s.PhotoCropInput | None) -> Crop | None:
    return Crop(raw.x, raw.y, raw.width, raw.height) if raw is not None else None


@photos_router.get("", summary="My ready photos, in order (position 0 = main)")
async def list_photos(auth: Caller, session: Session, c: Container) -> list[s.PhotoMeta]:
    now = c.now()
    rows = await PhotoService(session, c).ready_photos(auth.account.id)
    return [to_meta(r, c.signer, now) for r in rows]


@photos_router.post(
    "/uploads",
    status_code=status.HTTP_201_CREATED,
    summary="Reserve an upload slot (idempotent by clientUploadId)",
)
async def reserve_upload(
    body: s.PhotoUploadRequest, auth: Publisher, session: Session, c: Container, response: Response
) -> s.PhotoUpload:
    result = await PhotoService(session, c).reserve(
        auth.account.id,
        ReserveInput(
            client_upload_id=body.client_upload_id,
            mime_type=body.mime_type,
            byte_size=body.byte_size,
            crop=_crop(body.crop),
            replaces_photo_id=body.replaces_photo_id,
        ),
    )
    if not result.created:
        response.status_code = status.HTTP_200_OK
    row = result.photo
    ready = row.status == "ready"
    return s.PhotoUpload(
        photo_id=row.id,
        status=PhotoProcessingStatus(row.status),
        upload_path=f"/api/v1/me/photos/{row.id}/content",
        expires_at=PhotoService(session, c).reservation_expires_at(row),
        photo=to_meta(row, c.signer, c.now()) if ready else None,
    )


@photos_router.put(
    "/{photo_id}/content",
    summary="Upload the image bytes (raw body: image/jpeg, image/png or image/webp)",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ("image/jpeg", "image/png", "image/webp")
            },
        }
    },
)
async def upload_content(
    photo_id: UUID, request: Request, auth: Publisher, session: Session, c: Container
) -> s.PhotoMeta:
    length_header = request.headers.get("content-length")
    length = int(length_header) if length_header and length_header.isdigit() else None
    row = await PhotoService(session, c).upload_content(
        auth.account.id,
        photo_id,
        request.headers.get("content-type"),
        length,
        request.stream(),
    )
    return to_meta(row, c.signer, c.now())


@photos_router.patch("/{photo_id}", summary="Set the framing (crop) of a photo")
async def update_crop(
    photo_id: UUID, body: s.PhotoCropUpdate, auth: Publisher, session: Session, c: Container
) -> s.PhotoMeta:
    crop = _crop(body.crop)
    assert crop is not None  # noqa: S101
    row = await PhotoService(session, c).update_crop(auth.account.id, photo_id, crop)
    return to_meta(row, c.signer, c.now())


@photos_router.put("/order", summary="Reorder photos (exact permutation; first = main)")
async def put_order(
    body: s.PhotoOrder, auth: Publisher, session: Session, c: Container
) -> list[s.PhotoMeta]:
    rows = await PhotoService(session, c).reorder(auth.account.id, body.photo_ids)
    now = c.now()
    return [to_meta(r, c.signer, now) for r in rows]


@photos_router.delete(
    "/{photo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a photo or cancel a pending upload",
)
async def delete_photo(photo_id: UUID, auth: Caller, session: Session, c: Container) -> Response:
    await PhotoService(session, c).delete(auth.account.id, photo_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@media_router.get(
    "/photos/{photo_id}/{variant}",
    summary="Serve a photo variant through a signed, short-lived URL",
    response_class=Response,
    responses={200: {"content": {"image/webp": {}}}, 404: {"description": "Not available."}},
)
async def get_media(
    photo_id: UUID,
    variant: PhotoVariant,
    exp: Annotated[int, Query()],
    sig: Annotated[str, Query(max_length=128)],
    session: Session,
    c: Container,
) -> Response:
    """Every failure (bad/expired signature, unknown/deleted photo, inactive account, missing
    file) yields the same 404, so nothing can be probed."""
    now = c.now()
    if not c.signer.verify(photo_id, variant, exp, sig, now):
        raise not_found()
    row = await session.scalar(select(ProfilePhotoModel).where(ProfilePhotoModel.id == photo_id))
    if row is None or row.status != "ready":
        raise not_found()
    facts = await account_facts(session, row.account_id)
    if facts is None or not facts.active:
        raise not_found()
    data = await anyio.to_thread.run_sync(c.storage.open, row.storage_key, variant)
    if data is None:
        raise not_found()
    return Response(
        content=data,
        media_type="image/webp",
        headers={
            "Cache-Control": f"private, max-age={c.signer.max_age(exp, now)}",
            "X-Content-Type-Options": "nosniff",
        },
    )
