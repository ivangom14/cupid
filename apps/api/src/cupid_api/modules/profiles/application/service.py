"""Profile use cases (Phase 4): transactional, PostgreSQL-backed, identity from the token only.

One instance per request (it owns the request's `AsyncSession` and therefore the transaction).
Writes lock the owner's `profiles` row (`SELECT ... FOR UPDATE`), check `expectedVersion`, bump
`version` and commit. The birth date and the consent come from identity's `account_facts` (the
only coupling); the number of ready photos comes from the photos module through `PhotoDirectory`.
"""

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.modules.identity.application.facts import AccountFacts, account_facts
from cupid_api.modules.identity.domain.vocabulary import AgeStatus
from cupid_api.modules.profiles.application.moderation import clear_rewritten_notices
from cupid_api.modules.profiles.application.ports import PhotoDirectory
from cupid_api.modules.profiles.domain.catalog import (
    PROFILE_LIMITS,
    ValidationCode,
    WizardStep,
)
from cupid_api.modules.profiles.domain.errors import (
    ConsentRequiredError,
    DomainValidationError,
    FieldError,
    ProfileNotFoundError,
    ProfileTextNotAllowedError,
    VersionConflictError,
)
from cupid_api.modules.profiles.domain.localities import normalize_search
from cupid_api.modules.profiles.domain.models import (
    AccountState,
    Locality,
    OwnerView,
    PhotoCrop,
    Profile,
    PublicPhotoView,
    PublicProfile,
    Roles,
    SearchPreferences,
)
from cupid_api.modules.profiles.domain.rules import (
    RawAbout,
    RawBasics,
    RawPreferences,
    RawPrompt,
    build_about,
    build_basics,
    build_preferences,
    build_prompts,
    has_forbidden_controls,
    to_owner_view,
    to_preview,
    validate_about,
    validate_basics,
    validate_preferences,
    validate_prompts,
)
from cupid_api.modules.profiles.domain.text_rules import contains_link_or_email
from cupid_api.modules.profiles.infrastructure.models import (
    ProfileInterestModel,
    ProfileLifestyleModel,
    ProfileModel,
    ProfileTraitModel,
)
from cupid_api.modules.profiles.infrastructure.repository import ProfileRepository


@dataclass
class ProfileUpdateInput:
    """Sections present replace the stored ones entirely."""

    expected_version: int | None = None
    basics: RawBasics | None = None
    about: RawAbout | None = None
    prompts: list[RawPrompt] | None = None


@dataclass(frozen=True)
class DraftView:
    step: WizardStep
    values: dict[str, Any]
    revision: int
    updated_at: datetime


def account_state(facts: AccountFacts) -> AccountState:
    return AccountState(
        birth_date=facts.birth_date,
        # The adult declaration (never `verified` in Phase 4): anything but `undeclared`.
        age_declared=facts.age_status != AgeStatus.UNDECLARED,
        active=facts.active,
        sensitive_consent_granted=facts.sensitive_consent_granted,
    )


_account_state = account_state  # backwards-compatible alias


class ProfileService:
    def __init__(
        self,
        session: AsyncSession,
        now: Callable[[], datetime],
        photos: PhotoDirectory,
        changes: AccountChangeHub | None = None,
    ) -> None:
        self.s = session
        self._now = now
        self._photos = photos
        self._changes = changes
        self.repo = ProfileRepository(session)

    async def _publish(self, account_id: UUID, reason: str) -> None:
        """Phase 5 §3.3: tell the hub (matchmaking index) after writing, before committing."""
        if self._changes is not None:
            await self._changes.publish(self.s, account_id, reason)

    def today(self) -> date:
        return self._now().date()

    # ------------------------------------------------------------------ helpers
    async def _facts(self, account_id: UUID) -> AccountFacts:
        facts = await account_facts(self.s, account_id)
        if facts is None:  # a valid token for a vanished account: treat as not found
            raise ProfileNotFoundError
        return facts

    async def _view(self, account_id: UUID, facts: AccountFacts) -> OwnerView:
        # No row yet: roles are reported as NOT chosen (both false) so clients show «elige cómo
        # usar cupii»; a stored row always has at least one role (CHECK constraint).
        profile = await self.repo.load(account_id) or Profile(
            id=account_id, roles=Roles(cupid=False, seeking=False)
        )
        profile.photo_count = await self._photos.count_ready(self.s, account_id)
        return to_owner_view(profile, _account_state(facts), self.today())

    async def _lock_or_create(
        self, account_id: UUID, expected_version: int | None
    ) -> tuple[ProfileModel, bool]:
        """Lock (creating on first write) the profile row and check `expectedVersion`."""
        created = await self.repo.create_if_missing(account_id, self._now())
        row = await self.repo.lock_row(account_id)
        assert row is not None  # noqa: S101 (inserted above or already present)
        current = 0 if created else row.version
        if expected_version is not None and expected_version != current:
            raise VersionConflictError(current)
        return row, created

    @staticmethod
    def _require_consent(facts: AccountFacts) -> None:
        if not facts.sensitive_consent_granted:
            raise ConsentRequiredError

    async def _require_consent_locked(self, account_id: UUID) -> None:
        """Re-read the consent once the profile row is locked.

        A withdrawal locks that same row before cleaning up, so either it committed before this
        read (and we refuse) or it waits for our commit and then removes what we wrote.
        """
        fresh = await account_facts(self.s, account_id)
        if fresh is None or not fresh.sensitive_consent_granted:
            await self.s.rollback()
            raise ConsentRequiredError

    # ------------------------------------------------------------------ queries
    async def get_profile(self, account_id: UUID) -> OwnerView:
        """`not_started` (no row, nothing created) when the user has not saved anything."""
        facts = await self._facts(account_id)
        return await self._view(account_id, facts)

    async def search_localities(self, query: str, limit: int) -> list[Locality]:
        normalized = normalize_search(query)
        if len(normalized) < PROFILE_LIMITS.locality_query_min:
            raise DomainValidationError([FieldError("q", ValidationCode.TOO_SHORT)])
        limit = max(1, min(limit, PROFILE_LIMITS.locality_results_max))
        return await self.repo.search_localities(normalized, limit)

    async def preview(self, account_id: UUID) -> PublicProfile:
        facts = await self._facts(account_id)
        view = await self._view(account_id, facts)
        profile = view.profile
        errors: list[FieldError] = []
        if not profile.basics.first_name:
            errors.append(FieldError("basics.firstName", ValidationCode.REQUIRED))
        if profile.basics.birth_date is None:
            errors.append(FieldError("basics.birthDate", ValidationCode.REQUIRED))
        if errors:
            raise DomainValidationError(errors)
        refs = await self._photos.summaries(self.s, account_id, self._now())
        photos = [
            PublicPhotoView(
                ref.id,
                ref.position,
                ref.width,
                ref.height,
                ref.url,
                PhotoCrop(*ref.crop) if ref.crop is not None else None,
            )
            for ref in refs
        ]
        return to_preview(profile, self.today(), photos)

    # ------------------------------------------------------------------ commands
    async def update_profile(self, account_id: UUID, data: ProfileUpdateInput) -> OwnerView:
        errors: list[FieldError] = []
        if data.basics is not None:
            errors += validate_basics(data.basics)
        if data.about is not None:
            errors += validate_about(data.about)
        if data.prompts is not None:
            errors += validate_prompts(data.prompts)
        if errors:
            raise DomainValidationError(errors)
        self._reject_links(data)
        facts = await self._facts(account_id)

        locality: Locality | None = None
        if data.basics is not None:
            if data.basics.gender and data.basics.gender.strip():
                self._require_consent(facts)
            city_id = (data.basics.city_id or "").strip()
            if city_id:
                locality = await self.repo.locality(city_id)
                if locality is None:
                    raise DomainValidationError(
                        [FieldError("basics.cityId", ValidationCode.UNKNOWN_OPTION)]
                    )

        row, created = await self._lock_or_create(account_id, data.expected_version)
        if data.basics is not None and data.basics.gender and data.basics.gender.strip():
            await self._require_consent_locked(account_id)
        if data.basics is not None:
            basics = build_basics(data.basics)
            row.first_name = basics.first_name
            row.gender = basics.gender.value if basics.gender else None
            row.locality_id = locality.id if locality else None
        if data.about is not None:
            about = build_about(data.about)
            row.bio = about.bio
            row.occupation = about.occupation
            await self.repo.replace_list(
                ProfileInterestModel, account_id, [i.value for i in about.interests], "interest_id"
            )
            await self.repo.replace_list(
                ProfileLifestyleModel,
                account_id,
                [i.value for i in about.lifestyle],
                "lifestyle_id",
            )
            await self.repo.replace_list(
                ProfileTraitModel, account_id, [i.value for i in about.traits], "trait_id"
            )
        if data.prompts is not None:
            await self.repo.replace_prompts(account_id, build_prompts(data.prompts))
        self._touch(row, created)
        await clear_rewritten_notices(self.s, account_id, self._now())
        view = await self._view(account_id, facts)  # still under the row lock: this write's state
        await self._publish(account_id, "profile")
        await self.s.commit()
        return view

    @staticmethod
    def _reject_links(data: ProfileUpdateInput) -> None:
        """Phase 8 (ADR 0023): no links or e-mail addresses in public texts."""
        if data.about is not None:
            if contains_link_or_email(data.about.bio):
                raise ProfileTextNotAllowedError("about.bio")
            if contains_link_or_email(data.about.occupation):
                raise ProfileTextNotAllowedError("about.occupation")
        for index, prompt in enumerate(data.prompts or []):
            if contains_link_or_email(prompt.answer):
                raise ProfileTextNotAllowedError(f"prompts[{index}].answer")

    async def set_roles(self, account_id: UUID, cupid: bool, seeking: bool) -> OwnerView:
        if not (cupid or seeking):
            raise DomainValidationError([FieldError("roles", ValidationCode.REQUIRED)])
        facts = await self._facts(account_id)
        if seeking:
            self._require_consent(facts)
        row, created = await self._lock_or_create(account_id, None)
        if seeking:
            await self._require_consent_locked(account_id)
        row.is_cupid = cupid
        row.is_seeking = seeking
        self._touch(row, created)
        view = await self._view(account_id, facts)  # still under the row lock: this write's state
        await self._publish(account_id, "roles")
        await self.s.commit()
        return view

    async def set_preferences(
        self, account_id: UUID, raw: RawPreferences, expected_version: int | None
    ) -> OwnerView:
        errors = validate_preferences(raw)
        if errors:
            raise DomainValidationError(errors)
        facts = await self._facts(account_id)
        self._require_consent(facts)
        row, _created = await self._lock_or_create(account_id, None)
        await self._require_consent_locked(account_id)
        current = await self.repo.preferences_version(account_id)
        if expected_version is not None and expected_version != current:
            raise VersionConflictError(current)
        prefs: SearchPreferences = build_preferences(raw)
        await self.repo.save_preferences(account_id, prefs, self._now())
        # Preferences have their own version; the profile row only records the modification.
        row.updated_at = self._now()
        view = await self._view(account_id, facts)  # still under the row lock: this write's state
        await self._publish(account_id, "preferences")
        await self.s.commit()
        return view

    def _touch(self, row: ProfileModel, created: bool) -> None:
        """New rows start at version 1; later writes add one."""
        if not created:
            row.version = row.version + 1
        row.updated_at = self._now()

    # ------------------------------------------------------------------ onboarding draft
    async def get_draft(self, account_id: UUID) -> DraftView | None:
        row = await self.repo.draft(account_id)
        return _draft_view(row) if row is not None else None

    async def put_draft(
        self,
        account_id: UUID,
        step: str,
        values: dict[str, Any],
        expected_revision: int | None,
    ) -> DraftView:
        errors: list[FieldError] = []
        try:
            wizard_step = WizardStep(step)
        except ValueError:
            wizard_step = None
            errors.append(FieldError("step", ValidationCode.UNKNOWN_OPTION))
        shape = draft_shape_error(values)
        if shape is not None:
            errors.append(FieldError("values", shape))
        else:
            size = len(json.dumps(values, separators=(",", ":"), ensure_ascii=False).encode())
            if size > PROFILE_LIMITS.draft_max_bytes:
                errors.append(FieldError("values", ValidationCode.TOO_LONG))
        if errors or wizard_step is None:
            raise DomainValidationError(errors)
        await self._facts(account_id)
        now = self._now()
        try:
            created = await self.repo.create_draft_if_missing(
                account_id, wizard_step.value, {}, now
            )
            row = await self.repo.lock_draft(account_id)
            assert row is not None  # noqa: S101
            current = 0 if created else row.revision
            if expected_revision is not None and expected_revision != current:
                raise VersionConflictError(current)
            # Gender and preferences are sensitive: without a valid consent they are never kept,
            # not even in the draft. Read under the draft lock (a withdrawal cleans this same row).
            fresh = await account_facts(self.s, account_id)
            if fresh is None or not fresh.sensitive_consent_granted:
                values = {k: v for k, v in values.items() if k not in _SENSITIVE_DRAFT_KEYS}
            row.step = wizard_step.value
            row.values = values
            row.revision = 1 if created else row.revision + 1
            row.updated_at = now
            await self.s.flush()
        except IntegrityError as exc:  # the stored (jsonb) form exceeded the size CHECK
            await self.s.rollback()
            raise DomainValidationError([FieldError("values", ValidationCode.TOO_LONG)]) from exc
        await self.s.commit()
        return _draft_view(row)

    async def delete_draft(self, account_id: UUID) -> None:
        await self.repo.delete_draft(account_id)
        await self.s.commit()


_SENSITIVE_DRAFT_KEYS = frozenset({"gender", "preferences"})
_DRAFT_MAX_DEPTH = 8
_DRAFT_MAX_NODES = 2000


def draft_shape_error(values: dict[str, Any]) -> ValidationCode | None:
    """Drafts are free-form JSON but small and plain: bounded depth and size, finite numbers,
    no control characters (PostgreSQL `jsonb` cannot store NUL nor NaN)."""
    nodes = 0
    stack: list[tuple[Any, int]] = [(values, 1)]
    while stack:
        node, depth = stack.pop()
        nodes += 1
        if nodes > _DRAFT_MAX_NODES or depth > _DRAFT_MAX_DEPTH:
            return ValidationCode.TOO_LONG
        if isinstance(node, dict):
            for key, child in node.items():
                if has_forbidden_controls(key):
                    return ValidationCode.INVALID_FORMAT
                stack.append((child, depth + 1))
        elif isinstance(node, list):
            stack.extend((child, depth + 1) for child in node)
        elif isinstance(node, str):
            if has_forbidden_controls(node):
                return ValidationCode.INVALID_FORMAT
        elif isinstance(node, float) and not math.isfinite(node):
            return ValidationCode.INVALID_FORMAT
    return None


def _draft_view(row: Any) -> DraftView:
    return DraftView(WizardStep(row.step), dict(row.values), row.revision, row.updated_at)
