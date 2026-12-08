from datetime import date
from uuid import uuid4

from cupid_api.modules.profiles.domain.catalog import (
    INTEREST_CATEGORIES,
    INTEREST_LABELS,
    LIFESTYLE_CATEGORIES,
    LIFESTYLE_LABELS,
    PROFILE_LIMITS,
    Gender,
    InterestId,
    LifestyleId,
    PhotoMimeType,
    PhotoModerationStatus,
    PhotoProcessingStatus,
    RequirementId,
    ValidationCode,
)
from cupid_api.modules.profiles.domain.models import (
    About,
    Basics,
    Photo,
    PhotoCrop,
    Profile,
    Roles,
    SearchPreferences,
)
from cupid_api.modules.profiles.domain.rules import (
    RawBasics,
    RawCrop,
    compute_completeness,
    declared_age,
    is_candidate_eligible,
    parse_birth_date,
    to_public_view,
    validate_basics,
    validate_crop,
)

TODAY = date(2026, 12, 8)


def _photo(position: int = 0) -> Photo:
    return Photo(
        id=uuid4(),
        position=position,
        width=800,
        height=1000,
        mime_type=PhotoMimeType.JPEG,
        byte_size=1000,
        processing_status=PhotoProcessingStatus.READY,
        moderation_status=PhotoModerationStatus.APPROVED,
    )


def _seeking_profile() -> Profile:
    return Profile(
        id=uuid4(),
        roles=Roles(cupid=True, seeking=True),
        basics=Basics("Ana", date(1995, 6, 15), "Madrid", Gender.WOMAN),
        about=About(bio="Hola", interests=[InterestId.RUNNING, InterestId.BOOKS, InterestId.WINE]),
        prompts=[],
        photos=[_photo()],
        preferences=SearchPreferences([Gender.MAN], 25, 40, 50),
    )


def test_declared_age_boundaries() -> None:
    assert declared_age(date(2008, 12, 8), TODAY) == 18
    assert declared_age(date(2008, 12, 9), TODAY) == 17
    assert declared_age(date(1926, 12, 8), TODAY) == 100


def test_declared_age_leap_day_birthday() -> None:
    born = date(2008, 2, 29)
    assert declared_age(born, date(2026, 2, 28)) == 17
    assert declared_age(born, date(2026, 3, 1)) == 18
    assert declared_age(born, date(2028, 2, 29)) == 20


def test_parse_birth_date_is_strict() -> None:
    assert parse_birth_date("2000-02-29") == date(2000, 2, 29)
    assert parse_birth_date("1900-02-29") is None
    assert parse_birth_date("2000-2-9") is None
    assert parse_birth_date("0000-01-01") is None


def test_limits_are_the_contract_values() -> None:
    assert PROFILE_LIMITS.photo_max_bytes == 10 * 1024 * 1024
    assert PROFILE_LIMITS.distance_step_km == 5
    assert PROFILE_LIMITS.distance_slider_min_km == 5
    assert PROFILE_LIMITS.photo_aspect == 0.8
    assert not hasattr(PROFILE_LIMITS, "distance_options_km")
    assert len(PROFILE_LIMITS.photo_mime_types) == 4


def test_catalog_is_consistent() -> None:
    listed = [i for c in INTEREST_CATEGORIES for i in c.interests]
    assert sorted(listed) == sorted(InterestId)
    assert set(INTEREST_LABELS) == set(InterestId)
    options = [o for c in LIFESTYLE_CATEGORIES for o in c.options]
    assert sorted(options) == sorted(LifestyleId)
    assert set(LIFESTYLE_LABELS) == set(LifestyleId)
    assert {c.id.value for c in LIFESTYLE_CATEGORIES if c.exclusive} == {"schedule", "pace"}


def test_completeness_and_eligibility_for_seeking() -> None:
    profile = _seeking_profile()
    result = compute_completeness(profile, TODAY)
    assert result.seeking_ready
    assert result.missing_required == []
    assert RequirementId.PROMPTS in result.missing_recommended
    assert is_candidate_eligible(profile, TODAY)


def test_not_eligible_without_seeking_role_or_with_incomplete_profile() -> None:
    profile = _seeking_profile()
    profile.roles = Roles(cupid=True, seeking=False)
    assert not is_candidate_eligible(profile, TODAY)
    profile.roles = Roles(cupid=True, seeking=True)
    profile.preferences = None
    assert not is_candidate_eligible(profile, TODAY)


def test_cupid_only_requires_just_name_and_birth_date() -> None:
    profile = Profile(id=uuid4(), basics=Basics("Ana", date(1995, 6, 15)))
    result = compute_completeness(profile, TODAY)
    assert result.cupid_ready
    assert not result.seeking_ready
    assert result.missing_required == []


def test_public_view_has_no_private_data() -> None:
    profile = _seeking_profile()
    view = to_public_view(profile, TODAY)
    assert view.age == 31
    dumped = repr(view)
    assert "1995" not in dumped
    assert "birth" not in dumped
    assert "gender" not in dumped
    assert "preferences" not in dumped
    assert not hasattr(view, "birth_date")
    assert not hasattr(view, "gender")
    assert not hasattr(view, "preferences")


def test_any_gender_satisfies_the_preference_requirement() -> None:
    profile = _seeking_profile()
    profile.preferences = SearchPreferences([], 25, 40, 50, any_gender=True)
    assert compute_completeness(profile, TODAY).seeking_ready
    profile.preferences = SearchPreferences([], 25, 40, 50)
    result = compute_completeness(profile, TODAY)
    assert not result.seeking_ready
    assert result.missing_required == [RequirementId.PREFERENCE_GENDERS]


def test_public_view_only_exposes_the_photo_crop() -> None:
    profile = _seeking_profile()
    crop = PhotoCrop(0.0, 0.0, 1.0, 1.0)
    profile.photos[0].crop = crop
    view = to_public_view(profile, TODAY)
    assert view.photos[0].crop == crop
    assert not hasattr(view, "preferences")
    assert not hasattr(view, "intent")


def test_requirements_have_no_intent() -> None:
    assert "intent" not in {r.value for r in RequirementId}


def test_crop_validation() -> None:
    ok = validate_crop(RawCrop(0.1, 0, 0.8, 1), 1000, 1000)
    assert ok == []
    assert validate_crop(RawCrop(0, 0, 1, 1), 1000, 1000)[0].code == ValidationCode.INVALID_CROP
    assert validate_crop(RawCrop(0.3, 0, 0.8, 1), 1000, 1000)
    assert validate_crop(RawCrop(float("nan"), 0, 0.8, 1), 1000, 1000)
    # 1e-6 tolerance on the edges
    assert validate_crop(RawCrop(0.2 + 5e-7, 0, 0.8, 1), 1000, 1000) == []


def test_birth_date_calendar_edges() -> None:
    assert parse_birth_date("1995-02-31") is None
    assert parse_birth_date("2000-02-29") == date(2000, 2, 29)
    assert parse_birth_date("2001-02-29") is None
    assert parse_birth_date("1995-06-58") is None
    assert parse_birth_date("1995-25-10") is None
    assert parse_birth_date("2222-06-15") == date(2222, 6, 15)


def _basics_errors(birth: str) -> list[str]:
    raw = RawBasics("Ana", birth, "Madrid", "woman")
    return [e.code.value for e in validate_basics(raw, TODAY)]


def test_birth_date_rules_against_today() -> None:
    assert _basics_errors("2222-06-15") == ["future_date"]
    assert _basics_errors("2026-12-09") == ["future_date"]
    assert _basics_errors("2008-12-08") == []  # exactly 18 today
    assert _basics_errors("2008-12-09") == ["underage"]  # 17 the day before the birthday
    assert _basics_errors("1927-12-08") == []  # 99
    assert _basics_errors("1926-12-08") == ["too_old"]  # 100
