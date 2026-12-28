"""Profile vocabulary: stable ids, labels and limits (single source of truth)."""

from dataclasses import dataclass
from enum import StrEnum


class InterestId(StrEnum):
    """Flat catalog `interests-2`; declaration order is the presentation order."""

    SPORT = "sport"
    MUSIC = "music"
    TRAVEL = "travel"
    FOOD = "food"
    FILM_SERIES = "film_series"
    NATURE = "nature"
    TECHNOLOGY = "technology"
    ART_CULTURE = "art_culture"
    READING = "reading"
    PLANS = "plans"


class Gender(StrEnum):
    """Private and sensitive: never part of the public profile."""

    WOMAN = "woman"
    MAN = "man"
    NONBINARY = "nonbinary"
    ANOTHER = "another"


class ValidationCode(StrEnum):
    REQUIRED = "required"
    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"
    INVALID_FORMAT = "invalid_format"
    INVALID_DATE = "invalid_date"
    FUTURE_DATE = "future_date"
    UNDERAGE = "underage"
    TOO_OLD = "too_old"
    UNKNOWN_OPTION = "unknown_option"
    DUPLICATE = "duplicate"
    TOO_MANY = "too_many"
    INVALID_RANGE = "invalid_range"
    OUT_OF_RANGE = "out_of_range"
    UNSUPPORTED_TYPE = "unsupported_type"
    FILE_TOO_LARGE = "file_too_large"
    TOO_SMALL = "too_small"
    CONFLICT = "conflict"
    INVALID_CROP = "invalid_crop"
    # Phase 4 (server-side photo validation)
    INVALID_IMAGE = "invalid_image"
    DIMENSIONS_TOO_LARGE = "dimensions_too_large"
    INVALID_ASPECT = "invalid_aspect"


class ProfileErrorCode(StrEnum):
    """`code` of the problem+json errors of /me/* (Phase 4); 422s also carry `errors`."""

    VALIDATION_FAILED = "validation_failed"
    VERSION_CONFLICT = "version_conflict"
    CONSENT_REQUIRED = "consent_required"
    NOT_FOUND = "not_found"
    PHOTO_LIMIT_REACHED = "photo_limit_reached"
    FILE_TOO_LARGE = "file_too_large"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    UPLOAD_NOT_PENDING = "upload_not_pending"
    RATE_LIMITED = "rate_limited"


class ProfileStatus(StrEnum):
    NOT_STARTED = "not_started"  # no saved sections yet (a draft may exist)
    INCOMPLETE = "incomplete"  # saved, missing requirements of the active roles
    COMPLETE = "complete"  # requirements of the active roles fulfilled


class EligibilityBlocker(StrEnum):
    """Why an account would not be a candidate (future matching, Phase 5)."""

    SEEKING_OFF = "seeking_off"
    PROFILE_INCOMPLETE = "profile_incomplete"
    CONSENT_MISSING = "consent_missing"
    ACCOUNT_INACTIVE = "account_inactive"
    AGE_UNCONFIRMED = "age_unconfirmed"


class WizardStep(StrEnum):
    BASICS = "basics"
    PHOTOS = "photos"
    ABOUT = "about"
    PREFERENCES = "preferences"
    PREVIEW = "preview"


class PhotoVariant(StrEnum):
    FULL = "full"
    THUMB = "thumb"


class RequirementId(StrEnum):
    # required
    FIRST_NAME = "first_name"
    BIRTH_DATE = "birth_date"
    CITY = "city"
    GENDER = "gender"
    PHOTO = "photo"
    PREFERENCE_GENDERS = "preference_genders"
    # recommended
    BIO = "bio"
    OCCUPATION = "occupation"
    INTERESTS = "interests"
    MORE_PHOTOS = "more_photos"


class PhotoProcessingStatus(StrEnum):
    PENDING_UPLOAD = "pending_upload"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class PhotoModerationStatus(StrEnum):
    NOT_REVIEWED = "not_reviewed"
    APPROVED = "approved"
    REJECTED = "rejected"
    # Phase 8 (ADR 0023): never visible to third parties; the owner sees a notice.
    RESTRICTED = "restricted"
    REMOVED = "removed"
    NEEDS_REVIEW = "needs_review"  # escalated: hidden from third parties until reviewed


class PhotoMimeType(StrEnum):
    """Accepted uploads. HEIC/HEIF is converted to JPEG by the clients (ADR 0014)."""

    JPEG = "image/jpeg"
    PNG = "image/png"
    WEBP = "image/webp"


REQUIRED_REQUIREMENTS: tuple[RequirementId, ...] = (
    RequirementId.FIRST_NAME,
    RequirementId.BIRTH_DATE,
    RequirementId.CITY,
    RequirementId.GENDER,
    RequirementId.PHOTO,
    RequirementId.PREFERENCE_GENDERS,
)
RECOMMENDED_REQUIREMENTS: tuple[RequirementId, ...] = (
    RequirementId.BIO,
    RequirementId.OCCUPATION,
    RequirementId.INTERESTS,
    RequirementId.MORE_PHOTOS,
)
CUPID_REQUIREMENTS: tuple[RequirementId, ...] = (
    RequirementId.FIRST_NAME,
    RequirementId.BIRTH_DATE,
)


@dataclass(frozen=True)
class ProfileLimits:
    first_name_min: int = 1
    first_name_max: int = 30
    min_age: int = 18
    max_age: int = 99
    city_min: int = 2
    city_max: int = 60
    bio_max: int = 300
    occupation_max: int = 50
    interests_max: int = 5
    interests_recommended: int = 3
    photos_max: int = 6
    photos_min_for_seeking: int = 1
    photo_max_bytes: int = 10_485_760
    photo_min_dimension: int = 320
    distance_min_km: int = 1
    distance_max_km: int = 300
    distance_step_km: int = 5
    distance_slider_min_km: int = 5
    photo_aspect: float = 0.8
    photo_mime_types: tuple[PhotoMimeType, ...] = (
        PhotoMimeType.JPEG,
        PhotoMimeType.PNG,
        PhotoMimeType.WEBP,
    )
    # Phase 4: server-side image limits and drafts.
    photo_max_dimension: int = 8000
    photo_max_pixels: int = 40_000_000
    photo_max_aspect_ratio: float = 3.0
    draft_max_bytes: int = 32_768
    locality_query_min: int = 2
    locality_results_max: int = 20


PROFILE_LIMITS = ProfileLimits()


INTERESTS_CATALOG_VERSION = "interests-2"
INTERESTS: tuple[InterestId, ...] = tuple(InterestId)

INTEREST_LABELS: dict[InterestId, str] = {
    InterestId.SPORT: "Deporte",
    InterestId.MUSIC: "Música",
    InterestId.TRAVEL: "Viajar",
    InterestId.FOOD: "Gastronomía",
    InterestId.FILM_SERIES: "Cine y series",
    InterestId.NATURE: "Naturaleza",
    InterestId.TECHNOLOGY: "Tecnología",
    InterestId.ART_CULTURE: "Arte y cultura",
    InterestId.READING: "Lectura",
    InterestId.PLANS: "Planes y ocio",
}

GENDER_LABELS: dict[Gender, str] = {
    Gender.WOMAN: "Mujer",
    Gender.MAN: "Hombre",
    Gender.NONBINARY: "Persona no binaria",
    Gender.ANOTHER: "Otra identidad",
}
