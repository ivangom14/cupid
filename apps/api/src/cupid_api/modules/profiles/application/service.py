"""Profile use cases (contract §4), independent of web framework and storage."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Protocol
from uuid import UUID, uuid4

from cupid_api.modules.profiles.domain.catalog import (
    PROFILE_LIMITS,
    PhotoMimeType,
    ValidationCode,
)
from cupid_api.modules.profiles.domain.errors import (
    DomainValidationError,
    FieldError,
    ProfileNotFoundError,
)
from cupid_api.modules.profiles.domain.models import (
    Completeness,
    Photo,
    Profile,
    PublicProfile,
    Roles,
)
from cupid_api.modules.profiles.domain.rules import (
    RawAbout,
    RawBasics,
    RawCrop,
    RawPhoto,
    RawPreferences,
    RawPrompt,
    build_about,
    build_basics,
    build_crop,
    build_preferences,
    build_prompts,
    compute_completeness,
    declared_age,
    to_public_view,
    validate_about,
    validate_basics,
    validate_crop,
    validate_photo,
    validate_preferences,
    validate_prompts,
)


class ProfileStore(Protocol):
    """Persistence port. Implementations must return independent copies."""

    async def get(self, user_id: UUID) -> Profile | None: ...

    async def save(self, user_id: UUID, profile: Profile) -> None: ...


@dataclass
class ProfileUpdateInput:
    """Sections present replace the stored ones entirely."""

    basics: RawBasics | None = None
    about: RawAbout | None = None
    prompts: list[RawPrompt] | None = None


@dataclass(frozen=True)
class ProfileSnapshot:
    profile: Profile
    completeness: Completeness
    declared_age: int | None


class ProfileService:
    def __init__(
        self,
        store: ProfileStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._store = store
        self._clock = clock or (lambda: datetime.now(UTC))
        self._lock = asyncio.Lock()

    def today(self) -> date:
        return self._clock().date()

    # ------------------------------------------------------------------ helpers
    def _snapshot(self, profile: Profile) -> ProfileSnapshot:
        today = self.today()
        born = profile.basics.birth_date
        return ProfileSnapshot(
            profile=profile,
            completeness=compute_completeness(profile, today),
            declared_age=declared_age(born, today) if born is not None else None,
        )

    async def _load(self, user_id: UUID) -> Profile:
        profile = await self._store.get(user_id)
        if profile is None:
            raise ProfileNotFoundError
        return profile

    async def _load_or_new(self, user_id: UUID) -> Profile:
        return await self._store.get(user_id) or Profile(id=user_id)

    async def _commit(self, user_id: UUID, profile: Profile) -> ProfileSnapshot:
        profile.version += 1
        profile.updated_at = self._clock()
        await self._store.save(user_id, profile)
        return self._snapshot(profile)

    # ------------------------------------------------------------------ use cases
    async def get_profile(self, user_id: UUID) -> ProfileSnapshot:
        return self._snapshot(await self._load(user_id))

    async def update_profile(self, user_id: UUID, data: ProfileUpdateInput) -> ProfileSnapshot:
        today = self.today()
        errors: list[FieldError] = []
        if data.basics is not None:
            errors += validate_basics(data.basics, today)
        if data.about is not None:
            errors += validate_about(data.about)
        if data.prompts is not None:
            errors += validate_prompts(data.prompts)
        if errors:
            raise DomainValidationError(errors)
        async with self._lock:
            profile = await self._load_or_new(user_id)
            if data.basics is not None:
                profile.basics = build_basics(data.basics)
            if data.about is not None:
                profile.about = build_about(data.about)
            if data.prompts is not None:
                profile.prompts = build_prompts(data.prompts)
            return await self._commit(user_id, profile)

    async def set_roles(self, user_id: UUID, cupid: bool, seeking: bool) -> ProfileSnapshot:
        if not (cupid or seeking):
            raise DomainValidationError([FieldError("roles", ValidationCode.REQUIRED)])
        async with self._lock:
            profile = await self._load_or_new(user_id)
            profile.roles = Roles(cupid=cupid, seeking=seeking)
            return await self._commit(user_id, profile)

    async def set_preferences(self, user_id: UUID, raw: RawPreferences) -> ProfileSnapshot:
        errors = validate_preferences(raw)
        if errors:
            raise DomainValidationError(errors)
        async with self._lock:
            profile = await self._load_or_new(user_id)
            profile.preferences = build_preferences(raw)
            return await self._commit(user_id, profile)

    async def completeness(self, user_id: UUID) -> Completeness:
        return self._snapshot(await self._load(user_id)).completeness

    async def preview(self, user_id: UUID) -> PublicProfile:
        profile = await self._load(user_id)
        errors: list[FieldError] = []
        if not profile.basics.first_name:
            errors.append(FieldError("basics.firstName", ValidationCode.REQUIRED))
        if profile.basics.birth_date is None:
            errors.append(FieldError("basics.birthDate", ValidationCode.REQUIRED))
        if errors:
            raise DomainValidationError(errors)
        return to_public_view(profile, self.today())

    async def register_photo(self, user_id: UUID, raw: RawPhoto) -> Photo:
        errors = validate_photo(raw)
        if errors:
            raise DomainValidationError(errors)
        async with self._lock:
            profile = await self._load_or_new(user_id)
            if len(profile.photos) >= PROFILE_LIMITS.photos_max:
                raise DomainValidationError([FieldError("photos", ValidationCode.TOO_MANY)])
            photo = Photo(
                id=uuid4(),
                position=len(profile.photos),
                width=raw.width,
                height=raw.height,
                mime_type=PhotoMimeType(raw.mime_type),
                byte_size=raw.byte_size,
                crop=build_crop(raw.crop) if raw.crop is not None else None,
            )
            profile.photos.append(photo)
            await self._commit(user_id, profile)
            return photo

    async def reorder_photos(self, user_id: UUID, photo_ids: list[str]) -> ProfileSnapshot:
        async with self._lock:
            profile = await self._load(user_id)
            by_id = {str(p.id): p for p in profile.photos}
            errors: list[FieldError] = []
            seen: set[str] = set()
            for index, pid in enumerate(photo_ids):
                if pid not in by_id:
                    errors.append(FieldError(f"photoIds[{index}]", ValidationCode.UNKNOWN_OPTION))
                elif pid in seen:
                    errors.append(FieldError(f"photoIds[{index}]", ValidationCode.DUPLICATE))
                seen.add(pid)
            if not errors and len(seen) != len(by_id):
                errors.append(FieldError("photoIds", ValidationCode.REQUIRED))
            if errors:
                raise DomainValidationError(errors)
            ordered = [by_id[pid] for pid in photo_ids]
            for position, photo in enumerate(ordered):
                photo.position = position
            profile.photos = ordered
            return await self._commit(user_id, profile)

    async def delete_photo(self, user_id: UUID, photo_id: UUID) -> None:
        async with self._lock:
            profile = await self._load(user_id)
            remaining = [p for p in profile.photos if p.id != photo_id]
            if len(remaining) == len(profile.photos):
                raise ProfileNotFoundError
            for position, photo in enumerate(remaining):
                photo.position = position
            profile.photos = remaining
            await self._commit(user_id, profile)

    async def set_photo_crop(self, user_id: UUID, photo_id: UUID, raw: RawCrop) -> Photo:
        async with self._lock:
            profile = await self._load(user_id)
            photo = next((p for p in profile.photos if p.id == photo_id), None)
            if photo is None:
                raise ProfileNotFoundError
            errors = validate_crop(raw, photo.width, photo.height)
            if errors:
                raise DomainValidationError(errors)
            photo.crop = build_crop(raw)
            await self._commit(user_id, profile)
            return photo
