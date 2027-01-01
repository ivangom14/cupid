"""Photo use cases: reservation, upload, framing, order, deletion.

Concurrency: every mutation of an account's photos takes `pg_advisory_xact_lock` for that account,
which is what guarantees the limit of 6 and compact positions under concurrent requests. The
lock is held only for short database work, never during image processing.
"""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta

import anyio
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.photos.application.container import PhotosContainer
from cupid_api.modules.photos.application.ports import ProcessedImage
from cupid_api.modules.photos.domain.crop import Crop, crop_fits, crop_in_bounds
from cupid_api.modules.photos.domain.errors import (
    FieldIssue,
    ImageRejected,
    PhotoError,
    invalid,
    not_found,
)
from cupid_api.modules.photos.infrastructure.models import ProfilePhotoModel as P
from cupid_api.modules.photos.infrastructure.storage import new_storage_key
from cupid_api.modules.profiles.domain.catalog import (
    PROFILE_LIMITS,
    PhotoMimeType,
    PhotoVariant,
    ProfileErrorCode,
    ValidationCode,
)

logger = logging.getLogger("cupid_api.photos")

ACTIVE = ("pending_upload", "processing", "ready")
LOCK_NAMESPACE = 40_001  # first key of the two-int advisory lock (second: hash of the account)
_ACCEPTED = {m.value for m in PhotoMimeType}


async def lock_account(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Serialise photo mutations of one account until the transaction ends."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(:ns, hashtext(:account))"),
        {"ns": LOCK_NAMESPACE, "account": str(account_id)},
    )


@dataclass(frozen=True, slots=True)
class ReserveInput:
    client_upload_id: uuid.UUID
    mime_type: str
    byte_size: int
    crop: Crop | None
    replaces_photo_id: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class Reservation:
    photo: P
    created: bool


def _crop_of(row: P) -> Crop | None:
    if (
        row.crop_x is None
        or row.crop_y is None
        or row.crop_width is None
        or row.crop_height is None
    ):
        return None
    return Crop(row.crop_x, row.crop_y, row.crop_width, row.crop_height)


def _set_crop(row: P, crop: Crop | None) -> None:
    row.crop_x = crop.x if crop else None
    row.crop_y = crop.y if crop else None
    row.crop_width = crop.width if crop else None
    row.crop_height = crop.height if crop else None


class PhotoService:
    def __init__(self, session: AsyncSession, container: PhotosContainer) -> None:
        self.s = session
        self.c = container

    # ------------------------------------------------------------------ reads
    async def ready_photos(self, account_id: uuid.UUID) -> list[P]:
        result = await self.s.scalars(
            select(P)
            .where(P.account_id == account_id, P.status == "ready")
            .order_by(P.position)
            .execution_options(populate_existing=True)
        )
        return list(result.all())

    async def _own(self, account_id: uuid.UUID, photo_id: uuid.UUID) -> P | None:
        # `populate_existing`: this session lives across commits (long uploads), so a row loaded
        # earlier may be stale; always take the current database state.
        return await self.s.scalar(
            select(P)
            .where(P.id == photo_id, P.account_id == account_id)
            .execution_options(populate_existing=True)
        )

    def _reservation_expired(self, row: P, now: datetime) -> bool:
        ttl = timedelta(seconds=self.c.settings.photo_pending_ttl_seconds)
        return row.status == "pending_upload" and row.created_at + ttl <= now

    def reservation_expires_at(self, row: P) -> datetime:
        return row.created_at + timedelta(seconds=self.c.settings.photo_pending_ttl_seconds)

    # ------------------------------------------------------------------ reserve
    async def reserve(self, account_id: uuid.UUID, req: ReserveInput) -> Reservation:
        issues: list[FieldIssue] = []
        if req.mime_type.lower() not in _ACCEPTED:
            issues.append(FieldIssue("mimeType", ValidationCode.UNSUPPORTED_TYPE))
        if req.byte_size > PROFILE_LIMITS.photo_max_bytes:
            issues.append(FieldIssue("byteSize", ValidationCode.FILE_TOO_LARGE))
        if req.crop is not None and not crop_in_bounds(req.crop):
            issues.append(FieldIssue("crop", ValidationCode.INVALID_CROP))
        if issues:
            raise PhotoError(
                422,
                ProfileErrorCode.VALIDATION_FAILED,
                "Validation failed.",
                issues=tuple(issues),
            )
        now = self.c.now()
        await lock_account(self.s, account_id)
        existing = await self.s.scalar(
            select(P).where(P.account_id == account_id, P.client_upload_id == req.client_upload_id)
        )
        if existing is not None:  # idempotent replay
            if existing.status == "deleted" or self._reservation_expired(existing, now):
                raise PhotoError(
                    409, ProfileErrorCode.UPLOAD_NOT_PENDING, "This upload is no longer available."
                )
            await self.s.commit()  # release the lock; `commit` keeps the loaded row usable
            return Reservation(existing, created=False)

        retry = self.c.identity.limiter.hit(
            f"photo_upload:{account_id}", self.c.settings.photo_uploads_per_hour, 3600, now
        )
        if retry is not None:
            await self.s.rollback()
            raise PhotoError(
                429,
                ProfileErrorCode.RATE_LIMITED,
                "Too many uploads. Try again later.",
                retry_after_seconds=retry,
            )
        if req.replaces_photo_id is not None:
            target = await self._own(account_id, req.replaces_photo_id)
            if target is None or target.status != "ready":
                await self.s.rollback()
                raise not_found()
        else:
            active = await self.s.scalar(
                select(func.count())
                .select_from(P)
                .where(
                    P.account_id == account_id,
                    P.status.in_(ACTIVE),
                    # A ready photo holds a slot even if it was born replacing another one;
                    # pending replacements do not (they reuse the slot of the photo they replace).
                    or_(P.status == "ready", P.replaces_photo_id.is_(None)),
                )
            )
            if (active or 0) >= PROFILE_LIMITS.photos_max:
                await self.s.rollback()
                raise PhotoError(
                    409,
                    ProfileErrorCode.PHOTO_LIMIT_REACHED,
                    f"You can have at most {PROFILE_LIMITS.photos_max} photos.",
                )
        row = P(
            id=uuid.uuid4(),
            account_id=account_id,
            client_upload_id=req.client_upload_id,
            status="pending_upload",
            replaces_photo_id=req.replaces_photo_id,
            storage_key=new_storage_key(),
            created_at=now,
            updated_at=now,
        )
        _set_crop(row, req.crop)
        self.s.add(row)
        try:
            await self.s.commit()
        except IntegrityError:  # cannot happen under the lock; never leak it as a 500
            await self.s.rollback()
            raise PhotoError(
                409, ProfileErrorCode.UPLOAD_NOT_PENDING, "This upload is no longer available."
            ) from None
        return Reservation(row, created=True)

    # ------------------------------------------------------------------ upload
    async def upload_content(
        self,
        account_id: uuid.UUID,
        photo_id: uuid.UUID,
        content_type: str | None,
        content_length: int | None,
        chunks: AsyncIterator[bytes],
    ) -> P:
        # Authorization first: someone else's (or an unknown) photo is always a plain 404.
        if await self._own(account_id, photo_id) is None:
            await self.s.rollback()
            raise not_found()
        await self.s.rollback()
        mime = (content_type or "").split(";", 1)[0].strip().lower()
        if mime not in _ACCEPTED:
            raise PhotoError(
                415, ProfileErrorCode.UNSUPPORTED_MEDIA_TYPE, "Use a JPEG, PNG or WebP image."
            )
        if content_length is None:
            raise invalid("Content-Length", ValidationCode.REQUIRED, "Content-Length is required.")
        if content_length > PROFILE_LIMITS.photo_max_bytes:
            raise _too_large()
        if content_length < 1:
            raise invalid("file", ValidationCode.INVALID_IMAGE)

        claimed = await self._claim(account_id, photo_id)
        if claimed.status == "ready":  # idempotent replay of a finished upload
            return claimed
        key, crop = claimed.storage_key, _crop_of(claimed)
        stored = False
        try:
            data = await _read_limited(chunks, PROFILE_LIMITS.photo_max_bytes)
            try:
                processed = await self.c.processor.process(data, mime)
            finally:
                del data
            flagged = await self._scan(processed.full)
            await anyio.to_thread.run_sync(
                self.c.storage.put_atomic, key, PhotoVariant.FULL, processed.full
            )
            stored = True
            await anyio.to_thread.run_sync(
                self.c.storage.put_atomic, key, PhotoVariant.THUMB, processed.thumb
            )
            finished = await self._finalize(account_id, photo_id, processed, crop, flagged=flagged)
            stored = False  # the files now belong to a ready photo
            return finished
        except ImageRejected as exc:
            await self._fail(photo_id, exc.failure_code)
            raise exc.error from None
        except PhotoError as exc:
            if exc.status == 413:
                await self._fail(photo_id, "file_too_large")
            raise
        except BaseException:
            with anyio.CancelScope(shield=True):  # client gone or crash: release the slot
                await self._fail(photo_id, "interrupted")
            raise
        finally:
            if stored:
                await self._discard_unless_ready(account_id, photo_id, key)

    async def _scan(self, image: bytes) -> bool:
        """Screen the processed image. A failing scanner fails closed (human review)."""
        try:
            result = await self.c.scanner.scan_image(image, content_type="image/webp")
        except Exception as exc:
            logger.warning("content scan failed", extra={"error_type": type(exc).__name__})
            return True
        return result.flagged

    async def _claim(self, account_id: uuid.UUID, photo_id: uuid.UUID) -> P:
        """pending/failed -> processing (or the finished photo, for an idempotent replay)."""
        now = self.c.now()
        await lock_account(self.s, account_id)
        row = await self._own(account_id, photo_id)
        if row is None:
            await self.s.rollback()
            raise not_found()
        gone = PhotoError(
            409, ProfileErrorCode.UPLOAD_NOT_PENDING, "This upload is no longer available."
        )
        if row.status == "ready":
            await self.s.commit()
            return row
        stale = row.status == "processing" and (
            row.updated_at + timedelta(seconds=self.c.settings.photo_pending_ttl_seconds) <= now
        )
        if row.status == "deleted" or self._reservation_expired(row, now):
            await self.s.rollback()
            raise gone
        if row.status == "processing" and not stale:
            await self.s.rollback()
            raise gone
        if row.status == "failed" and row.replaces_photo_id is None:
            active = await self.s.scalar(
                select(func.count())
                .select_from(P)
                .where(
                    P.account_id == account_id,
                    P.status.in_(ACTIVE),
                    P.replaces_photo_id.is_(None),
                    P.id != row.id,
                )
            )
            if (active or 0) >= PROFILE_LIMITS.photos_max:
                await self.s.rollback()
                raise PhotoError(
                    409, ProfileErrorCode.PHOTO_LIMIT_REACHED, "You have reached the photo limit."
                )
        row.status = "processing"
        row.failure_code = None
        row.updated_at = now
        await self.s.commit()
        return row

    async def _fail(self, photo_id: uuid.UUID, code: str) -> None:
        try:
            await self.s.rollback()
            await self.s.execute(
                update(P)
                .where(P.id == photo_id, P.status == "processing")
                .values(status="failed", failure_code=code, updated_at=self.c.now())
            )
            await self.s.commit()
        except Exception as exc:
            # B-05: the type only (a traceback may carry PostgreSQL DETAIL with row data).
            logger.warning(
                "could not mark an upload as failed", extra={"error_type": type(exc).__name__}
            )
            await self.s.rollback()

    async def _discard_unless_ready(
        self, account_id: uuid.UUID, photo_id: uuid.UUID, key: str
    ) -> None:
        try:
            await self.s.rollback()
            row = await self._own(account_id, photo_id)
            keep = row is not None and row.status == "ready"
            await self.s.rollback()
            if not keep:
                await anyio.to_thread.run_sync(self.c.storage.delete, key)
        except Exception:
            logger.warning("could not remove files of a discarded upload")

    async def _finalize(
        self,
        account_id: uuid.UUID,
        photo_id: uuid.UUID,
        processed: ProcessedImage,
        reserved_crop: Crop | None,
        *,
        flagged: bool = False,
    ) -> P:
        now = self.c.now()
        await lock_account(self.s, account_id)
        row = await self._own(account_id, photo_id)
        if row is None or row.status != "processing":  # cancelled or expired meanwhile
            await self.s.rollback()
            raise PhotoError(
                409, ProfileErrorCode.UPLOAD_NOT_PENDING, "This upload is no longer available."
            )
        old = None
        if row.replaces_photo_id is not None:
            old = await self._own(account_id, row.replaces_photo_id)
            if old is None or old.status != "ready":
                # The photo to replace is gone (deleted, or already replaced by a concurrent
                # upload): a replacement never turns into an extra photo.
                row.status = "failed"
                row.failure_code = "replaced_gone"
                row.updated_at = now
                await self.s.commit()
                raise PhotoError(
                    409,
                    ProfileErrorCode.UPLOAD_NOT_PENDING,
                    "The photo to replace is no longer available.",
                )
        await self.s.execute(text("SET CONSTRAINTS uq_profile_photos_position DEFERRED"))
        if old is not None:
            position = old.position or 0
            old.status = "deleted"
            old.position = None
            old.deleted_at = now
            old.updated_at = now
        else:
            position = int(
                await self.s.scalar(
                    select(func.count())
                    .select_from(P)
                    .where(P.account_id == account_id, P.status == "ready")
                )
                or 0
            )
            if position >= PROFILE_LIMITS.photos_max:  # the replaced photo vanished meanwhile
                row.status = "failed"
                row.failure_code = "limit"
                row.updated_at = now
                await self.s.commit()
                raise PhotoError(
                    409, ProfileErrorCode.PHOTO_LIMIT_REACHED, "You have reached the photo limit."
                )
        row.status = "ready"
        row.position = position
        row.width, row.height, row.byte_size = (
            processed.width,
            processed.height,
            len(processed.full),
        )
        row.mime_type = "image/webp"
        row.ready_at = now
        row.updated_at = now
        row.failure_code = None
        if flagged:
            # Hidden from third parties under both policies until a moderator decides
            # (`moderated_at` stays null: that is how the review queue knows it is waiting).
            row.moderation_status = "needs_review"
        # The framing sent at reservation must fit the processed image; otherwise null.
        _set_crop(
            row,
            reserved_crop
            if reserved_crop and crop_fits(reserved_crop, processed.width, processed.height)
            else None,
        )
        await self.s.flush()
        await self._publish(account_id, "photos")
        await self.s.commit()
        return row

    async def _publish(self, account_id: uuid.UUID, reason: str) -> None:
        """Tell the account-change hub (matchmaking index) before committing (Phase 5 §3.3)."""
        if self.c.changes is not None:
            await self.c.changes.publish(self.s, account_id, reason)

    # ------------------------------------------------------------------ crop / order / delete
    async def update_crop(self, account_id: uuid.UUID, photo_id: uuid.UUID, crop: Crop) -> P:
        await lock_account(self.s, account_id)
        row = await self._own(account_id, photo_id)
        if row is None or row.status != "ready":
            await self.s.rollback()
            raise not_found()
        if not crop_fits(crop, row.width or 0, row.height or 0):
            await self.s.rollback()
            raise invalid("crop", ValidationCode.INVALID_CROP)
        _set_crop(row, crop)
        row.updated_at = self.c.now()
        await self.s.commit()
        return row

    async def reorder(self, account_id: uuid.UUID, photo_ids: list[uuid.UUID]) -> list[P]:
        await lock_account(self.s, account_id)
        if len(set(photo_ids)) != len(photo_ids):
            await self.s.rollback()
            raise invalid("photoIds", ValidationCode.DUPLICATE)
        rows = await self.ready_photos(account_id)
        if {r.id for r in rows} != set(photo_ids):
            await self.s.rollback()
            raise PhotoError(
                409, ProfileErrorCode.VERSION_CONFLICT, "Your photo list is out of date."
            )
        by_id = {r.id: r for r in rows}
        now = self.c.now()
        await self.s.execute(text("SET CONSTRAINTS uq_profile_photos_position DEFERRED"))
        for position, photo_id in enumerate(photo_ids):
            row = by_id[photo_id]
            if row.position != position:
                row.position = position
                row.updated_at = now
        await self.s.flush()
        await self.s.commit()
        return [by_id[i] for i in photo_ids]

    async def delete(self, account_id: uuid.UUID, photo_id: uuid.UUID) -> None:
        now = self.c.now()
        await lock_account(self.s, account_id)
        row = await self._own(account_id, photo_id)
        if row is None or row.status == "deleted":
            await self.s.rollback()
            raise not_found()
        was_ready = row.status == "ready"
        row.status = "deleted"
        row.position = None
        row.deleted_at = now
        row.updated_at = now
        await self.s.flush()
        if was_ready:
            await compact_positions(self.s, account_id)
            await self._publish(account_id, "photos")
        await self.s.commit()


async def compact_positions(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Renumber the ready photos 0..n-1 keeping their order (caller holds the account lock)."""
    rows = (
        await session.scalars(
            select(P).where(P.account_id == account_id, P.status == "ready").order_by(P.position)
        )
    ).all()
    await session.execute(text("SET CONSTRAINTS uq_profile_photos_position DEFERRED"))
    for position, row in enumerate(rows):
        if row.position != position:
            row.position = position
    await session.flush()


def _too_large() -> PhotoError:
    return PhotoError(
        413,
        ProfileErrorCode.FILE_TOO_LARGE,
        "The image exceeds the maximum size.",
        issues=(FieldIssue("file", ValidationCode.FILE_TOO_LARGE),),
    )


async def _read_limited(chunks: AsyncIterator[bytes], limit: int) -> bytes:
    """Collect the body, cutting off once it exceeds `limit` (Content-Length is not trusted)."""
    buffer = bytearray()
    async for chunk in chunks:
        buffer += chunk
        if len(buffer) > limit:
            raise _too_large()
        await asyncio.sleep(0)
    if not buffer:
        raise invalid("file", ValidationCode.INVALID_IMAGE)
    return bytes(buffer)
