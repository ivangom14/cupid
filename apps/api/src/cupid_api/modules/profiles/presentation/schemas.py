"""Wire schemas (camelCase). Requests use lax types so business rules yield domain codes."""

from datetime import date, datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import ConfigDict, Field
from pydantic.alias_generators import to_camel

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.profiles.domain.catalog import (
    EligibilityBlocker,
    Gender,
    InterestCategoryId,
    InterestId,
    LifestyleCategoryId,
    LifestyleId,
    PhotoMimeType,
    ProfileErrorCode,
    ProfileStatus,
    PromptId,
    RequirementId,
    TraitId,
    ValidationCode,
    WizardStep,
)

# Anti-abuse caps on request payloads, far above the business limits (PROFILE_LIMITS), so that
# ordinary over-limit inputs still get domain codes while absurd payloads are rejected early with
# a generic 422 (and never produce huge error lists).
MAX_INPUT_TEXT = 2000
MAX_INPUT_ID = 64
MAX_INPUT_ITEMS = 50

InputText = Annotated[str, Field(max_length=MAX_INPUT_TEXT)]
InputId = Annotated[str, Field(max_length=MAX_INPUT_ID)]
InputIds = Annotated[list[InputId], Field(max_length=MAX_INPUT_ITEMS)]


# ------------------------------------------------------------------------------ errors
class FieldError(ApiModel):
    field: str
    code: ValidationCode


class ProblemDetail(ApiModel):
    """RFC 9457 problem. 422s carry `errors` as FieldError[]; 409 conflicts `currentVersion`."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str | None
    code: ProfileErrorCode | None = None
    errors: list[FieldError] | None = None
    current_version: int | None = None
    retry_after_seconds: int | None = None


# ------------------------------------------------------------------------------ requests
class InputModel(ApiModel):
    """Request bodies reject unknown fields (e.g. a client trying to set `completeness`)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class BasicsInput(InputModel):
    """The birth date is NOT accepted: it comes from the account (Phase 3, locked)."""

    first_name: InputText | None = None
    city_id: InputId | None = None  # locality id (INE code) from GET /catalog/localities
    gender: InputId | None = None  # sensitive: requires `sensitive_profile_data`


class AboutInput(InputModel):
    bio: InputText = ""
    occupation: InputText | None = None
    interests: InputIds = Field(default_factory=list)
    lifestyle: InputIds = Field(default_factory=list)
    traits: InputIds = Field(default_factory=list)


class PromptAnswerInput(InputModel):
    question_id: InputId
    answer: InputText


class ProfileUpdate(InputModel):
    """Sections present replace the stored ones. `expectedVersion`: optimistic concurrency."""

    expected_version: int | None = None
    basics: BasicsInput | None = None
    about: AboutInput | None = None
    prompts: Annotated[list[PromptAnswerInput], Field(max_length=MAX_INPUT_ITEMS)] | None = None


class RolesUpdate(InputModel):
    cupid: bool
    seeking: bool


class SearchPreferencesInput(InputModel):
    expected_version: int | None = None
    genders: InputIds
    age_min: int
    age_max: int
    max_distance_km: int
    any_gender: bool = False


class OnboardingDraftInput(InputModel):
    """Wizard values exactly as typed (never published). Size-capped on the server."""

    step: InputId
    values: dict[str, Any]
    expected_revision: int | None = None


# ------------------------------------------------------------------------------ responses
class Roles(ApiModel):
    cupid: bool
    seeking: bool


class LocalityOption(ApiModel):
    """A Spanish municipality (approximate location; never the user's exact position)."""

    id: str
    name: str
    province: str


class Basics(ApiModel):
    first_name: str | None
    birth_date: date | None  # PRIVATE, from the account (single source of truth)
    city: LocalityOption | None
    gender: Gender | None  # PRIVATE, sensitive


class About(ApiModel):
    bio: str
    occupation: str | None
    interests: list[InterestId]
    lifestyle: list[LifestyleId]
    traits: list[TraitId]


class PromptAnswer(ApiModel):
    question_id: PromptId
    answer: str


class SearchPreferences(ApiModel):
    genders: list[Gender]
    age_min: int
    age_max: int
    max_distance_km: int
    any_gender: bool


class StoredSearchPreferences(SearchPreferences):
    version: int


class PhotoCrop(ApiModel):
    """Normalised rectangle (fractions 0-1 of the full image); aspect 4:5 in pixels."""

    x: float
    y: float
    width: float
    height: float


class ProfileCompleteness(ApiModel):
    cupid_ready: bool
    seeking_ready: bool
    missing_required: list[RequirementId]
    missing_recommended: list[RequirementId]
    percent: int


class Eligibility(ApiModel):
    """Computed by the server on every read (never stored, never sent by the client)."""

    seeking_requested: bool
    profile_complete: bool
    consent_granted: bool
    account_active: bool
    age_confirmed: bool
    eligible: bool
    visible: bool
    blockers: list[EligibilityBlocker]


class MyProfile(ApiModel):
    """Owner projection (private). Photos are listed by GET /me/photos."""

    profile_status: ProfileStatus
    roles: Roles
    basics: Basics
    about: About
    prompts: list[PromptAnswer]
    preferences: StoredSearchPreferences | None
    declared_age: int | None
    age_verified: bool
    completeness: ProfileCompleteness
    eligibility: Eligibility
    photo_count: int
    updated_at: datetime | None
    version: int


class PublicPhoto(ApiModel):
    id: UUID
    position: int
    width: int
    height: int
    url: str | None
    crop: PhotoCrop | None


class PublicProfileView(ApiModel):
    """What others may see. No birth date, gender, preferences, roles, email or location."""

    first_name: str
    age: int
    city: str | None
    occupation: str | None
    bio: str
    interests: list[InterestId]
    lifestyle: list[LifestyleId]
    traits: list[TraitId]
    prompts: list[PromptAnswer]
    photos: list[PublicPhoto]


class OnboardingDraft(ApiModel):
    step: WizardStep
    values: dict[str, Any]
    revision: int
    updated_at: datetime


class OnboardingDraftEnvelope(ApiModel):
    draft: OnboardingDraft | None


class VersionConflict(ApiModel):
    """409 `version_conflict` problem extension."""

    current_version: int


# ------------------------------------------------------------------------------ catalog
class InterestOption(ApiModel):
    id: InterestId
    label: str


class InterestCategory(ApiModel):
    id: InterestCategoryId
    label: str
    interests: list[InterestOption]


class LifestyleOption(ApiModel):
    id: LifestyleId
    label: str


class LifestyleCategory(ApiModel):
    id: LifestyleCategoryId
    label: str
    exclusive: bool
    options: list[LifestyleOption]


class TraitOption(ApiModel):
    id: TraitId
    label: str


class GenderOption(ApiModel):
    id: Gender
    label: str


class PromptOption(ApiModel):
    id: PromptId
    label: str


class ProfileLimits(ApiModel):
    first_name_min: int
    first_name_max: int
    min_age: int
    max_age: int
    city_min: int
    city_max: int
    bio_max: int
    occupation_max: int
    interests_max: int
    interests_recommended: int
    lifestyle_max: int
    traits_max: int
    prompts_max: int
    prompt_answer_max: int
    photos_max: int
    photos_min_for_seeking: int
    photo_max_bytes: int
    photo_min_dimension: int
    distance_min_km: int
    distance_max_km: int
    distance_step_km: int
    distance_slider_min_km: int
    photo_aspect: float
    photo_mime_types: list[PhotoMimeType]
    photo_max_dimension: int
    photo_max_pixels: int
    photo_max_aspect_ratio: float
    draft_max_bytes: int
    locality_query_min: int
    locality_results_max: int


class ProfileCatalog(ApiModel):
    interest_categories: list[InterestCategory]
    lifestyle_categories: list[LifestyleCategory]
    traits: list[TraitOption]
    genders: list[GenderOption]
    prompts: list[PromptOption]
    limits: ProfileLimits
