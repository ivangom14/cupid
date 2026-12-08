"""Domain models (plain dataclasses) of a user profile."""

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

from cupid_api.modules.profiles.domain.catalog import (
    Gender,
    InterestId,
    LifestyleId,
    PhotoMimeType,
    PhotoModerationStatus,
    PhotoProcessingStatus,
    PromptId,
    RelationshipIntent,
    RequirementId,
    TraitId,
)


@dataclass
class Roles:
    cupid: bool = True
    seeking: bool = False


@dataclass
class Basics:
    first_name: str | None = None
    birth_date: date | None = None  # PRIVATE
    city: str | None = None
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
class StrictPreferences:
    age: bool = True
    distance: bool = False
    intent: bool = False


@dataclass
class SearchPreferences:  # PRIVATE
    genders: list[Gender]
    age_min: int
    age_max: int
    max_distance_km: int
    intents: list[RelationshipIntent] = field(default_factory=list)
    strict: StrictPreferences = field(default_factory=StrictPreferences)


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


@dataclass
class Profile:
    id: UUID
    roles: Roles = field(default_factory=Roles)
    basics: Basics = field(default_factory=Basics)
    about: About = field(default_factory=About)
    intent: RelationshipIntent | None = None
    prompts: list[PromptAnswer] = field(default_factory=list)
    photos: list[Photo] = field(default_factory=list)
    preferences: SearchPreferences | None = None
    updated_at: datetime | None = None
    version: int = 0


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
    intent: RelationshipIntent | None
    prompts: list[PromptAnswer]
    photos: list[PublicPhotoView]
