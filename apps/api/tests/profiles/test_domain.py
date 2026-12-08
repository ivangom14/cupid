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
    RelationshipIntent,
    RequirementId,
)
from cupid_api.modules.profiles.domain.models import (
    About,
    Basics,
    Photo,
    Profile,
    Roles,
    SearchPreferences,
)
from cupid_api.modules.profiles.domain.rules import (
    compute_completeness,
    declared_age,
    is_candidate_eligible,
    parse_birth_date,
    to_public_view,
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
        intent=RelationshipIntent.LONG_TERM,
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
    assert PROFILE_LIMITS.distance_options_km == (5, 10, 25, 50, 100, 200, 300)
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
    profile.intent = None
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
