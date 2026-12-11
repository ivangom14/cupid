"""Domain models (plain dataclasses) of a user profile."""

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

from cupid_api.modules.profiles.domain.catalog import (
    EligibilityBlocker,
    Gender,
    InterestId,
    LifestyleId,
    PhotoMimeType,
    PhotoModerationStatus,
    PhotoProcessingStatus,
    ProfileStatus,
    PromptId,
    RequirementId,
    TraitId,
)


@dataclass
class Roles:
    cupid: bool = True
    seeking: bool = False


@dataclass(frozen=True)
class Locality:
    """A Spanish municipality (approximate centre; never a user's exact position)."""

    id: str  # INE code
    name: str
    province: str


@dataclass
class Basics:
    first_name: str | None = None
    # PRIVATE. Never stored in profiles: filled at read time from the account (single source).
    birth_date: date | None = None
    city: Locality | None = None
    gender: Gender | None = None  # PRIVATE, sensitive


@dataclass
class About:
    bio: str = ""
    occupation: str | None = None
    interests: list[InterestId] = field(default_factory=list)
    lifestyle: list[LifestyleId] = field(default_factory=list)
    traits: list[TraitId] = field(default_factory=list)


@dataclass
class PromptAnswer:
    question_id: PromptId
    answer: str


@dataclass
class SearchPreferences:  # PRIVATE
    genders: list[Gender]
    age_min: int
    age_max: int
    max_distance_km: int
    any_gender: bool = False
    version: int = 0  # 0 = not stored yet


@dataclass(frozen=True)
class PhotoCrop:
    """Normalised rectangle (fractions 0-1 of the original image). Metadata only."""

    x: float
    y: float
    width: float
    height: float


@dataclass
class Photo:
    id: UUID
    position: int
    width: int
    height: int
    mime_type: PhotoMimeType
    byte_size: int
    processing_status: PhotoProcessingStatus = PhotoProcessingStatus.PENDING_UPLOAD
    moderation_status: PhotoModerationStatus = PhotoModerationStatus.NOT_REVIEWED
    url: str | None = None
    crop: PhotoCrop | None = None


@dataclass
class Profile:
    id: UUID
    roles: Roles = field(default_factory=Roles)
    basics: Basics = field(default_factory=Basics)
    about: About = field(default_factory=About)
    prompts: list[PromptAnswer] = field(default_factory=list)
    photos: list[Photo] = field(default_factory=list)  # legacy (not used by the Phase 4 service)
    photo_count: int = 0  # `ready` photos, supplied by the photos module
    preferences: SearchPreferences | None = None
    updated_at: datetime | None = None
    version: int = 0  # 0 = no row stored yet (`not_started`)


@dataclass(frozen=True)
class Completeness:
    cupid_ready: bool
    seeking_ready: bool
    missing_required: list[RequirementId]
    missing_recommended: list[RequirementId]
    percent: int


@dataclass(frozen=True)
class PublicPhotoView:
    id: UUID
    position: int
    width: int
    height: int
    url: str | None
    crop: PhotoCrop | None


@dataclass(frozen=True)
class PublicProfile:
    id: UUID
    first_name: str
    age: int
    city: str | None
    occupation: str | None
    bio: str
    interests: list[InterestId]
    lifestyle: list[LifestyleId]
    traits: list[TraitId]
    prompts: list[PromptAnswer]
    photos: list[PublicPhotoView]


@dataclass(frozen=True)
class AccountState:
    """What profiles needs to know about the account (from identity's `account_facts`)."""

    birth_date: date | None
    age_declared: bool  # the adult declaration exists (never `verified` in Phase 4)
    active: bool
    sensitive_consent_granted: bool


@dataclass(frozen=True)
class Eligibility:
    seeking_requested: bool
    profile_complete: bool
    consent_granted: bool
    account_active: bool
    age_confirmed: bool
    eligible: bool
    visible: bool
    blockers: list[EligibilityBlocker]


@dataclass(frozen=True)
class OwnerView:
    """Owner projection (PRIVATE: includes birth date, gender, preferences, eligibility)."""

    status: ProfileStatus
    profile: Profile
    completeness: Completeness
    eligibility: Eligibility
    declared_age: int | None
    age_verified: bool
    photo_count: int


@dataclass(frozen=True)
class RecipientProfile:
    """Public profile plus the approximate distance to the viewer (Phase 5 recipients)."""

    profile: PublicProfile
    approx_distance_km: int  # rounded, never the exact distance
