"""Wire schemas (camelCase). Requests use lax types so business rules yield domain codes."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.profiles.domain.catalog import (
    Gender,
    InterestCategoryId,
    InterestId,
    LifestyleCategoryId,
    LifestyleId,
    PhotoMimeType,
    PhotoModerationStatus,
    PhotoProcessingStatus,
    PromptId,
    RelationshipIntent,
    RequirementId,
    TraitId,
    ValidationCode,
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
    """RFC 9457 problem. Domain validation failures (422) carry `errors` as FieldError[]."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str | None
    errors: list[FieldError] | None = None


# ------------------------------------------------------------------------------ requests
class BasicsInput(ApiModel):
    first_name: InputText | None = None
    birth_date: InputId | None = None
    city: InputText | None = None
    gender: InputId | None = None


class AboutInput(ApiModel):
    bio: InputText = ""
    occupation: InputText | None = None
    interests: InputIds = Field(default_factory=list)
    lifestyle: InputIds = Field(default_factory=list)
    traits: InputIds = Field(default_factory=list)


class PromptAnswerInput(ApiModel):
    question_id: InputId
    answer: InputText


class ProfileUpdate(ApiModel):
    basics: BasicsInput | None = None
    about: AboutInput | None = None
    intent: InputId | None = None
    prompts: Annotated[list[PromptAnswerInput], Field(max_length=MAX_INPUT_ITEMS)] | None = None


class RolesUpdate(ApiModel):
    cupid: bool
    seeking: bool


class StrictPreferences(ApiModel):
    age: bool
    distance: bool
    intent: bool


class SearchPreferencesInput(ApiModel):
    genders: InputIds
    age_min: int
    age_max: int
    max_distance_km: int
    intents: InputIds = Field(default_factory=list)
    strict: StrictPreferences | None = None


class PhotoRegistration(ApiModel):
    mime_type: InputId
    byte_size: int
    width: int
    height: int


class PhotoOrder(ApiModel):
    photo_ids: InputIds


# ------------------------------------------------------------------------------ responses
class Roles(ApiModel):
    cupid: bool
    seeking: bool


class Basics(ApiModel):
    first_name: str | None
    birth_date: date | None
    city: str | None
    gender: Gender | None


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
    intents: list[RelationshipIntent]
    strict: StrictPreferences


class PhotoMeta(ApiModel):
    id: UUID
    position: int
    width: int
    height: int
    mime_type: PhotoMimeType
    byte_size: int
    processing_status: PhotoProcessingStatus
    moderation_status: PhotoModerationStatus
    url: str | None


class ProfileCompleteness(ApiModel):
    cupid_ready: bool
    seeking_ready: bool
    missing_required: list[RequirementId]
    missing_recommended: list[RequirementId]
    percent: int


class MyProfile(ApiModel):
    id: UUID
    roles: Roles
    basics: Basics
    about: About
    intent: RelationshipIntent | None
    prompts: list[PromptAnswer]
    photos: list[PhotoMeta]
    preferences: SearchPreferences | None
    declared_age: int | None
    age_verified: bool
    completeness: ProfileCompleteness
    updated_at: datetime
    version: int


class PublicPhoto(ApiModel):
    id: UUID
    position: int
    width: int
    height: int
    url: str | None


class PublicProfileView(ApiModel):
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
    photos: list[PublicPhoto]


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


class IntentOption(ApiModel):
    id: RelationshipIntent
    label: str
    description: str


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
    distance_options_km: list[int]
    photo_mime_types: list[PhotoMimeType]


class ProfileCatalog(ApiModel):
    interest_categories: list[InterestCategory]
    lifestyle_categories: list[LifestyleCategory]
    traits: list[TraitOption]
    intents: list[IntentOption]
    genders: list[GenderOption]
    prompts: list[PromptOption]
    limits: ProfileLimits
