"""Pure profile rules: validation, derived age, completeness, eligibility and public view.

Mirrored by `apps/mobile/src/domain/profile/*`; both are exercised with the same cases in
`contracts/validation-cases.json`.
"""

import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from cupid_api.modules.profiles.domain.catalog import (
    CUPID_REQUIREMENTS,
    LIFESTYLE_CATEGORY_OF,
    PROFILE_LIMITS,
    RECOMMENDED_REQUIREMENTS,
    REQUIRED_REQUIREMENTS,
    EligibilityBlocker,
    Gender,
    InterestId,
    LifestyleId,
    PhotoMimeType,
    ProfileStatus,
    PromptId,
    RequirementId,
    TraitId,
    ValidationCode,
)
from cupid_api.modules.profiles.domain.errors import FieldError
from cupid_api.modules.profiles.domain.models import (
    About,
    AccountState,
    Basics,
    Completeness,
    Eligibility,
    OwnerView,
    PhotoCrop,
    Profile,
    PromptAnswer,
    PublicPhotoView,
    PublicProfile,
    RecipientProfile,
    SearchPreferences,
)

C = ValidationCode
_LIMITS = PROFILE_LIMITS
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_NAME_EXTRA = frozenset(" -'\u2019")
_LOCALITY_ID = re.compile(r"[0-9]{5}")


# ----------------------------------------------------------------------------- raw inputs
@dataclass
class RawBasics:
    """The birth date is not part of the profile: it comes from the account."""

    first_name: str | None = None
    city_id: str | None = None
    gender: str | None = None


@dataclass
class RawAbout:
    bio: str = ""
    occupation: str | None = None
    interests: list[str] = field(default_factory=list)
    lifestyle: list[str] = field(default_factory=list)
    traits: list[str] = field(default_factory=list)


@dataclass
class RawPrompt:
    question_id: str
    answer: str


@dataclass
class RawPreferences:
    genders: list[str]
    age_min: int
    age_max: int
    max_distance_km: int
    any_gender: bool = False


@dataclass
class RawCrop:
    x: float
    y: float
    width: float
    height: float


@dataclass
class RawPhoto:
    mime_type: str
    byte_size: int
    width: int
    height: int
    crop: RawCrop | None = None


# ----------------------------------------------------------------------------- helpers
_TEXT_ALLOWED_CONTROLS = frozenset("\n\t")


def has_forbidden_controls(text: str) -> bool:
    """Control characters (NUL included) are never valid profile text; only newline and tab are.

    PostgreSQL cannot store NUL in text, so letting one through would turn into a 500.
    """
    return any(
        unicodedata.category(ch) in ("Cc", "Cs") and ch not in _TEXT_ALLOWED_CONTROLS for ch in text
    )


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def declared_age(birth_date: date, today: date) -> int:
    """Age in whole years at `today` (a 29 Feb birthday counts from 1 March in common years)."""
    before_birthday = (today.month, today.day) < (birth_date.month, birth_date.day)
    return today.year - birth_date.year - (1 if before_birthday else 0)


def parse_birth_date(raw: str) -> date | None:
    """Strict ISO `YYYY-MM-DD`; None when malformed or not a real calendar date."""
    if not _ISO_DATE.fullmatch(raw):
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _parse_enum[E: StrEnum](enum_cls: type[E], value: str | None) -> E | None:
    if value is None:
        return None
    try:
        return enum_cls(value)
    except ValueError:
        return None


def _check_ids[E: StrEnum](
    values: list[str], enum_cls: type[E], path: str, max_count: int, errors: list[FieldError]
) -> list[E | None]:
    """Validate a list of ids: members only, unique, bounded. Returns the valid member (or None)."""
    if len(values) > max_count:
        errors.append(FieldError(path, C.TOO_MANY))
    seen: set[str] = set()
    result: list[E | None] = []
    for index, value in enumerate(values):
        member = _parse_enum(enum_cls, value)
        if member is None:
            errors.append(FieldError(f"{path}[{index}]", C.UNKNOWN_OPTION))
            result.append(None)
        elif value in seen:
            errors.append(FieldError(f"{path}[{index}]", C.DUPLICATE))
            result.append(None)
        else:
            seen.add(value)
            result.append(member)
    return result


# ----------------------------------------------------------------------------- validators
def validate_basics(raw: RawBasics) -> list[FieldError]:
    """`firstName` is mandatory when the section is present. `cityId` is checked against the
    localities catalog by the service (`unknown_option`); the age comes from the account."""
    errors: list[FieldError] = []
    name = (raw.first_name or "").strip()
    if not name:
        errors.append(FieldError("basics.firstName", C.REQUIRED))
    elif len(name) > _LIMITS.first_name_max:
        errors.append(FieldError("basics.firstName", C.TOO_LONG))
    elif not (name[0].isalpha() and all(ch.isalpha() or ch in _NAME_EXTRA for ch in name)):
        errors.append(FieldError("basics.firstName", C.INVALID_FORMAT))

    city_id = _clean(raw.city_id)
    if city_id is not None and not _LOCALITY_ID.fullmatch(city_id):
        errors.append(FieldError("basics.cityId", C.UNKNOWN_OPTION))

    gender = _clean(raw.gender)
    if gender is not None and _parse_enum(Gender, gender) is None:
        errors.append(FieldError("basics.gender", C.UNKNOWN_OPTION))
    return errors


def validate_about(raw: RawAbout) -> list[FieldError]:
    errors: list[FieldError] = []
    if has_forbidden_controls(raw.bio):
        errors.append(FieldError("about.bio", C.INVALID_FORMAT))
    elif len(raw.bio.strip()) > _LIMITS.bio_max:
        errors.append(FieldError("about.bio", C.TOO_LONG))
    occupation = _clean(raw.occupation)
    if occupation is not None and has_forbidden_controls(occupation):
        errors.append(FieldError("about.occupation", C.INVALID_FORMAT))
    elif occupation is not None and len(occupation) > _LIMITS.occupation_max:
        errors.append(FieldError("about.occupation", C.TOO_LONG))

    _check_ids(raw.interests, InterestId, "about.interests", _LIMITS.interests_max, errors)
    lifestyle = _check_ids(
        raw.lifestyle, LifestyleId, "about.lifestyle", _LIMITS.lifestyle_max, errors
    )
    exclusive_taken: set[object] = set()
    for index, option in enumerate(lifestyle):
        if option is None:
            continue
        category = LIFESTYLE_CATEGORY_OF[option]
        if category.exclusive:
            if category.id in exclusive_taken:
                errors.append(FieldError(f"about.lifestyle[{index}]", C.EXCLUSIVE_CONFLICT))
            exclusive_taken.add(category.id)
    _check_ids(raw.traits, TraitId, "about.traits", _LIMITS.traits_max, errors)
    return errors


def validate_prompts(raw: list[RawPrompt]) -> list[FieldError]:
    errors: list[FieldError] = []
    if len(raw) > _LIMITS.prompts_max:
        errors.append(FieldError("prompts", C.TOO_MANY))
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if _parse_enum(PromptId, item.question_id) is None:
            errors.append(FieldError(f"prompts[{index}].questionId", C.UNKNOWN_OPTION))
        elif item.question_id in seen:
            errors.append(FieldError(f"prompts[{index}].questionId", C.DUPLICATE))
        else:
            seen.add(item.question_id)
        answer = item.answer.strip()
        if not answer:
            errors.append(FieldError(f"prompts[{index}].answer", C.REQUIRED))
        elif has_forbidden_controls(answer):
            errors.append(FieldError(f"prompts[{index}].answer", C.INVALID_FORMAT))
        elif len(answer) > _LIMITS.prompt_answer_max:
            errors.append(FieldError(f"prompts[{index}].answer", C.TOO_LONG))
    return errors


def validate_preferences(raw: RawPreferences) -> list[FieldError]:
    errors: list[FieldError] = []
    _check_ids(raw.genders, Gender, "preferences.genders", len(Gender), errors)
    if raw.any_gender and raw.genders:
        errors.append(FieldError("preferences.genders", C.CONFLICT))
    min_ok = _LIMITS.min_age <= raw.age_min <= _LIMITS.max_age
    max_ok = _LIMITS.min_age <= raw.age_max <= _LIMITS.max_age
    if not min_ok:
        errors.append(FieldError("preferences.ageMin", C.OUT_OF_RANGE))
    if not max_ok:
        errors.append(FieldError("preferences.ageMax", C.OUT_OF_RANGE))
    if min_ok and max_ok and raw.age_min > raw.age_max:
        errors.append(FieldError("preferences.ageMin", C.INVALID_RANGE))
    if not _LIMITS.distance_min_km <= raw.max_distance_km <= _LIMITS.distance_max_km:
        errors.append(FieldError("preferences.maxDistanceKm", C.OUT_OF_RANGE))
    return errors


_CROP_EPSILON = 1e-6
_CROP_ASPECT_TOLERANCE = 0.01


def validate_crop(crop: RawCrop, width: int, height: int) -> list[FieldError]:
    """Normalised rectangle inside the image whose pixel aspect ratio is 4:5 (+-1 %)."""
    values = (crop.x, crop.y, crop.width, crop.height)
    inside = (
        all(math.isfinite(v) for v in values)
        and crop.x >= -_CROP_EPSILON
        and crop.y >= -_CROP_EPSILON
        and crop.width > 0
        and crop.height > 0
        and crop.x + crop.width <= 1 + _CROP_EPSILON
        and crop.y + crop.height <= 1 + _CROP_EPSILON
    )
    if not inside:
        return [FieldError("photo.crop", C.INVALID_CROP)]
    ratio = (crop.width * width) / (crop.height * height)
    if abs(ratio - _LIMITS.photo_aspect) > _LIMITS.photo_aspect * _CROP_ASPECT_TOLERANCE:
        return [FieldError("photo.crop", C.INVALID_CROP)]
    return []


def validate_photo(raw: RawPhoto) -> list[FieldError]:
    errors: list[FieldError] = []
    if _parse_enum(PhotoMimeType, raw.mime_type) is None:
        errors.append(FieldError("photo.mimeType", C.UNSUPPORTED_TYPE))
    if raw.byte_size < 1:
        errors.append(FieldError("photo.byteSize", C.OUT_OF_RANGE))
    elif raw.byte_size > _LIMITS.photo_max_bytes:
        errors.append(FieldError("photo.byteSize", C.FILE_TOO_LARGE))
    if raw.width < _LIMITS.photo_min_dimension:
        errors.append(FieldError("photo.width", C.TOO_SMALL))
    if raw.height < _LIMITS.photo_min_dimension:
        errors.append(FieldError("photo.height", C.TOO_SMALL))
    if raw.crop is not None and raw.width > 0 and raw.height > 0:
        errors += validate_crop(raw.crop, raw.width, raw.height)
    return errors


# ----------------------------------------------------------------------------- builders
# Convert RAW input that already passed validation into domain values.
def build_basics(raw: RawBasics) -> Basics:
    """Without `city` (the service resolves `cityId`) and without birth date (from the account)."""
    return Basics(
        first_name=_clean(raw.first_name),
        gender=_parse_enum(Gender, _clean(raw.gender)),
    )


def _members[E: StrEnum](enum_cls: type[E], values: list[str]) -> list[E]:
    return [member for v in values if (member := _parse_enum(enum_cls, v)) is not None]


def build_about(raw: RawAbout) -> About:
    return About(
        bio=raw.bio.strip(),
        occupation=_clean(raw.occupation),
        interests=_members(InterestId, raw.interests),
        lifestyle=_members(LifestyleId, raw.lifestyle),
        traits=_members(TraitId, raw.traits),
    )


def build_prompts(raw: list[RawPrompt]) -> list[PromptAnswer]:
    return [PromptAnswer(PromptId(p.question_id), p.answer.strip()) for p in raw]


def build_crop(raw: RawCrop) -> PhotoCrop:
    return PhotoCrop(x=raw.x, y=raw.y, width=raw.width, height=raw.height)


def build_preferences(raw: RawPreferences) -> SearchPreferences:
    return SearchPreferences(
        genders=_members(Gender, raw.genders),
        age_min=raw.age_min,
        age_max=raw.age_max,
        max_distance_km=raw.max_distance_km,
        any_gender=raw.any_gender,
    )


# ----------------------------------------------------------------------------- derived data
def _fulfilled(profile: Profile, today: date) -> set[RequirementId]:
    done: set[RequirementId] = set()
    basics = profile.basics
    if basics.first_name:
        done.add(RequirementId.FIRST_NAME)
    if basics.birth_date is not None:
        age = declared_age(basics.birth_date, today)
        if basics.birth_date <= today and _LIMITS.min_age <= age <= _LIMITS.max_age:
            done.add(RequirementId.BIRTH_DATE)
    if basics.city is not None:
        done.add(RequirementId.CITY)
    if basics.gender is not None:
        done.add(RequirementId.GENDER)
    photos = profile.photo_count
    if photos >= _LIMITS.photos_min_for_seeking:
        done.add(RequirementId.PHOTO)
    prefs = profile.preferences
    if prefs is not None and (prefs.genders or prefs.any_gender):
        done.add(RequirementId.PREFERENCE_GENDERS)
    if profile.about.bio:
        done.add(RequirementId.BIO)
    if len(profile.about.interests) >= _LIMITS.interests_recommended:
        done.add(RequirementId.INTERESTS)
    if profile.prompts:
        done.add(RequirementId.PROMPTS)
    if photos >= 2:
        done.add(RequirementId.MORE_PHOTOS)
    if profile.about.lifestyle:
        done.add(RequirementId.LIFESTYLE)
    return done


def compute_completeness(profile: Profile, today: date) -> Completeness:
    done = _fulfilled(profile, today)
    cupid_ready = all(r in done for r in CUPID_REQUIREMENTS)
    seeking_ready = all(r in done for r in REQUIRED_REQUIREMENTS)
    relevant = REQUIRED_REQUIREMENTS if profile.roles.seeking else CUPID_REQUIREMENTS
    total = len(REQUIRED_REQUIREMENTS) + len(RECOMMENDED_REQUIREMENTS)
    return Completeness(
        cupid_ready=cupid_ready,
        seeking_ready=seeking_ready,
        missing_required=[r for r in relevant if r not in done],
        missing_recommended=[r for r in RECOMMENDED_REQUIREMENTS if r not in done],
        # Integer round-half-up so TypeScript yields exactly the same value.
        percent=(200 * len(done) + total) // (2 * total),
    )


def profile_status(profile: Profile, completeness: Completeness) -> ProfileStatus:
    """`not_started` = no stored row; otherwise complete for the ACTIVE roles or incomplete."""
    if profile.version == 0:
        return ProfileStatus.NOT_STARTED
    ready = completeness.seeking_ready if profile.roles.seeking else completeness.cupid_ready
    return ProfileStatus.COMPLETE if ready else ProfileStatus.INCOMPLETE


def compute_eligibility(
    profile: Profile, completeness: Completeness, account: AccountState, today: date
) -> Eligibility:
    """Computed on every read (never stored). `eligible` = complete + consent + active + age;
    `visible` additionally requires the seeking role."""
    born = account.birth_date
    age_confirmed = (
        account.age_declared
        and born is not None
        and _LIMITS.min_age <= declared_age(born, today) <= _LIMITS.max_age
    )
    requested = profile.roles.seeking
    complete = completeness.seeking_ready
    eligible = complete and account.sensitive_consent_granted and account.active and age_confirmed
    blockers: list[EligibilityBlocker] = []
    if not requested:
        blockers.append(EligibilityBlocker.SEEKING_OFF)
    if not complete:
        blockers.append(EligibilityBlocker.PROFILE_INCOMPLETE)
    if not account.sensitive_consent_granted:
        blockers.append(EligibilityBlocker.CONSENT_MISSING)
    if not account.active:
        blockers.append(EligibilityBlocker.ACCOUNT_INACTIVE)
    if not age_confirmed:
        blockers.append(EligibilityBlocker.AGE_UNCONFIRMED)
    return Eligibility(
        seeking_requested=requested,
        profile_complete=complete,
        consent_granted=account.sensitive_consent_granted,
        account_active=account.active,
        age_confirmed=age_confirmed,
        eligible=eligible,
        visible=requested and eligible,
        blockers=blockers,
    )


# ----------------------------------------------------------------------------- projections
def to_owner_view(
    profile: Profile, account: AccountState, today: date, *, age_verified: bool = False
) -> OwnerView:
    """The owner sees everything of their own profile (birth date comes from the account)."""
    if profile.basics.birth_date != account.birth_date:
        profile.basics.birth_date = account.birth_date
    completeness = compute_completeness(profile, today)
    born = account.birth_date
    return OwnerView(
        status=profile_status(profile, completeness),
        profile=profile,
        completeness=completeness,
        eligibility=compute_eligibility(profile, completeness, account, today),
        declared_age=declared_age(born, today) if born is not None else None,
        age_verified=age_verified,
        photo_count=profile.photo_count,
    )


def to_preview(
    profile: Profile, today: date, photos: list[PublicPhotoView] | None = None
) -> PublicProfile:
    """What other people may see. Never birth date, gender, preferences, roles or location.

    The age is derived from `profile.basics.birth_date` (the account's date) and not exposed.
    """
    basics = profile.basics
    if not basics.first_name or basics.birth_date is None:
        msg = "A public view requires first name and birth date."
        raise ValueError(msg)
    return PublicProfile(
        id=profile.id,
        first_name=basics.first_name,
        age=declared_age(basics.birth_date, today),
        city=basics.city.name if basics.city is not None else None,
        occupation=profile.about.occupation,
        bio=profile.about.bio,
        interests=list(profile.about.interests),
        lifestyle=list(profile.about.lifestyle),
        traits=list(profile.about.traits),
        prompts=[PromptAnswer(p.question_id, p.answer) for p in profile.prompts],
        photos=sorted(photos or [], key=lambda ph: ph.position),
    )


to_public_view = to_preview


def to_cupid_view(
    profile: Profile, today: date, photos: list[PublicPhotoView] | None = None
) -> PublicProfile:
    """What the Cupid sees: the public profile, no distance (and no surname exists)."""
    return to_preview(profile, today, photos)


def approximate_distance_km(distance_km: float) -> int:
    """Rounded to the nearest 5 km (minimum 5): «a unos N km», never the exact distance."""
    step = _LIMITS.distance_step_km
    return max(step, step * round(distance_km / step))


def to_recipient_view(
    profile: Profile,
    today: date,
    distance_km: float,
    photos: list[PublicPhotoView] | None = None,
) -> RecipientProfile:
    """What a candidate's recipient sees: public profile plus a rounded distance."""
    return RecipientProfile(
        profile=to_preview(profile, today, photos),
        approx_distance_km=approximate_distance_km(distance_km),
    )
