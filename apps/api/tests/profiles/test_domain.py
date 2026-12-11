from datetime import date
from uuid import uuid4

import pytest

from cupid_api.modules.profiles.domain.catalog import (
    INTEREST_CATEGORIES,
    INTEREST_LABELS,
    LIFESTYLE_CATEGORIES,
    LIFESTYLE_LABELS,
    PROFILE_LIMITS,
    EligibilityBlocker,
    Gender,
    InterestId,
    LifestyleId,
    ProfileStatus,
    PromptId,
    RequirementId,
    ValidationCode,
)
from cupid_api.modules.profiles.domain.localities import normalize_search
from cupid_api.modules.profiles.domain.models import (
    About,
    AccountState,
    Basics,
    Locality,
    PhotoCrop,
    Profile,
    PromptAnswer,
    PublicPhotoView,
    Roles,
    SearchPreferences,
)
from cupid_api.modules.profiles.domain.rules import (
    RawBasics,
    RawCrop,
    approximate_distance_km,
    compute_completeness,
    compute_eligibility,
    declared_age,
    parse_birth_date,
    profile_status,
    to_cupid_view,
    to_owner_view,
    to_preview,
    to_recipient_view,
    validate_basics,
    validate_crop,
)

TODAY = date(2026, 12, 8)
MADRID = Locality("28079", "Madrid", "Madrid")
ACCOUNT = AccountState(
    birth_date=date(1995, 6, 15),
    age_declared=True,
    active=True,
    sensitive_consent_granted=True,
)


def _seeking_profile() -> Profile:
    return Profile(
        id=uuid4(),
        roles=Roles(cupid=True, seeking=True),
        basics=Basics("Ana", date(1995, 6, 15), MADRID, Gender.WOMAN),
        about=About(bio="Hola", interests=[InterestId.RUNNING, InterestId.BOOKS, InterestId.WINE]),
        prompts=[],
        photo_count=1,
        preferences=SearchPreferences([Gender.MAN], 25, 40, 50),
        version=3,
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
    assert len(PROFILE_LIMITS.photo_mime_types) == 3  # no HEIC (ADR 0014)


def test_catalog_is_consistent() -> None:
    listed = [i for c in INTEREST_CATEGORIES for i in c.interests]
    assert sorted(listed) == sorted(InterestId)
    assert set(INTEREST_LABELS) == set(InterestId)
    options = [o for c in LIFESTYLE_CATEGORIES for o in c.options]
    assert sorted(options) == sorted(LifestyleId)
    assert set(LIFESTYLE_LABELS) == set(LifestyleId)
    assert {c.id.value for c in LIFESTYLE_CATEGORIES if c.exclusive} == {"schedule", "pace"}


def _eligibility(profile: Profile, account: AccountState = ACCOUNT):  # type: ignore[no-untyped-def]
    return compute_eligibility(profile, compute_completeness(profile, TODAY), account, TODAY)


def test_completeness_and_eligibility_for_seeking() -> None:
    profile = _seeking_profile()
    result = compute_completeness(profile, TODAY)
    assert result.seeking_ready
    assert result.missing_required == []
    assert RequirementId.PROMPTS in result.missing_recommended
    eligibility = _eligibility(profile)
    assert eligibility.eligible
    assert eligibility.visible
    assert eligibility.blockers == []


def test_blockers_each_explain_why_not_eligible() -> None:
    profile = _seeking_profile()
    profile.roles = Roles(cupid=True, seeking=False)
    e = _eligibility(profile)
    assert e.eligible and not e.visible
    assert e.blockers == [EligibilityBlocker.SEEKING_OFF]

    profile.roles = Roles(cupid=True, seeking=True)
    profile.preferences = None
    e = _eligibility(profile)
    assert not e.eligible
    assert e.blockers == [EligibilityBlocker.PROFILE_INCOMPLETE]

    profile = _seeking_profile()
    no_consent = AccountState(ACCOUNT.birth_date, True, True, False)
    assert _eligibility(profile, no_consent).blockers == [EligibilityBlocker.CONSENT_MISSING]
    inactive = AccountState(ACCOUNT.birth_date, True, False, True)
    assert _eligibility(profile, inactive).blockers == [EligibilityBlocker.ACCOUNT_INACTIVE]
    undeclared = AccountState(ACCOUNT.birth_date, False, True, True)
    assert _eligibility(profile, undeclared).blockers == [EligibilityBlocker.AGE_UNCONFIRMED]
    no_birth = AccountState(None, True, True, True)
    assert EligibilityBlocker.AGE_UNCONFIRMED in _eligibility(profile, no_birth).blockers


def test_eligibility_needs_the_photo() -> None:
    profile = _seeking_profile()
    profile.photo_count = 0
    e = _eligibility(profile)
    assert not e.eligible
    assert EligibilityBlocker.PROFILE_INCOMPLETE in e.blockers


def test_profile_status_follows_active_roles() -> None:
    profile = _seeking_profile()
    assert profile_status(profile, compute_completeness(profile, TODAY)) == ProfileStatus.COMPLETE
    profile.preferences = None
    assert profile_status(profile, compute_completeness(profile, TODAY)) == ProfileStatus.INCOMPLETE
    profile.roles = Roles(cupid=True, seeking=False)
    assert profile_status(profile, compute_completeness(profile, TODAY)) == ProfileStatus.COMPLETE
    assert (
        profile_status(Profile(id=uuid4()), compute_completeness(Profile(id=uuid4()), TODAY))
        == ProfileStatus.NOT_STARTED
    )


def test_cupid_only_requires_just_name_and_birth_date() -> None:
    profile = Profile(id=uuid4(), basics=Basics("Ana", date(1995, 6, 15)))
    result = compute_completeness(profile, TODAY)
    assert result.cupid_ready
    assert not result.seeking_ready
    assert result.missing_required == []


def test_owner_view_takes_the_birth_date_from_the_account() -> None:
    profile = _seeking_profile()
    profile.basics.birth_date = None
    view = to_owner_view(profile, ACCOUNT, TODAY)
    assert view.profile.basics.birth_date == date(1995, 6, 15)
    assert view.declared_age == 31
    assert view.age_verified is False
    assert view.photo_count == 1
    assert view.status == ProfileStatus.COMPLETE


def _rich_profile() -> Profile:
    profile = _seeking_profile()
    profile.prompts = [PromptAnswer(PromptId.SUNDAY, "Un paseo largo")]
    profile.about.occupation = "Diseñadora"
    return profile


_PHOTO = PublicPhotoView(uuid4(), 0, 800, 1000, "/api/v1/media/x", PhotoCrop(0.0, 0.0, 0.8, 1.0))
_PRIVATE_WORDS = ("1995", "birth", "gender", "woman", "preferences", "roles", "seeking", "version")


def _assert_public(view: object) -> None:
    dumped = repr(view).lower()
    for word in _PRIVATE_WORDS:
        assert word not in dumped, word
    for attr in ("birth_date", "gender", "preferences", "roles", "email", "distance", "location"):
        assert not hasattr(view, attr), attr


def test_preview_has_no_private_data() -> None:
    view = to_preview(_rich_profile(), TODAY, [_PHOTO])
    assert view.age == 31
    assert view.city == "Madrid"
    assert view.photos == [_PHOTO]
    _assert_public(view)


def test_cupid_view_is_public_without_distance() -> None:
    view = to_cupid_view(_rich_profile(), TODAY, [_PHOTO])
    assert view.first_name == "Ana"
    _assert_public(view)
    # No surname exists in the model and no distance field is exposed in Cupid mode.
    assert not hasattr(view, "approx_distance_km")


def test_recipient_view_has_only_a_rounded_distance() -> None:
    view = to_recipient_view(_rich_profile(), TODAY, 12.7, [_PHOTO])
    assert view.approx_distance_km == 15
    _assert_public(view.profile)
    assert "12.7" not in repr(view)


def test_approximate_distance_rounds_to_five_km() -> None:
    assert approximate_distance_km(0.2) == 5
    assert approximate_distance_km(7.4) == 5
    assert approximate_distance_km(7.6) == 10
    assert approximate_distance_km(137.0) == 135


def test_projections_require_name_and_birth_date() -> None:
    with pytest.raises(ValueError, match="requires"):
        to_preview(Profile(id=uuid4()), TODAY)


def test_any_gender_satisfies_the_preference_requirement() -> None:
    profile = _seeking_profile()
    profile.preferences = SearchPreferences([], 25, 40, 50, any_gender=True)
    assert compute_completeness(profile, TODAY).seeking_ready
    profile.preferences = SearchPreferences([], 25, 40, 50)
    result = compute_completeness(profile, TODAY)
    assert not result.seeking_ready
    assert result.missing_required == [RequirementId.PREFERENCE_GENDERS]


def test_normalize_search() -> None:
    assert normalize_search("  Ávila ") == "avila"
    assert normalize_search("Peñíscola") == "peniscola"
    assert normalize_search("L'Hospitalet  de  Llobregat") == "l'hospitalet de llobregat"
    assert normalize_search("A Coruña") == "a coruna"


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


def test_basics_validation_has_no_birth_date_or_free_text_city() -> None:
    assert validate_basics(RawBasics("Ana", "28079", "woman")) == []
    assert validate_basics(RawBasics("Ana", None, None)) == []
    codes = {(e.field, e.code.value) for e in validate_basics(RawBasics("", "Madrid", "robot"))}
    assert codes == {
        ("basics.firstName", "required"),
        ("basics.cityId", "unknown_option"),
        ("basics.gender", "unknown_option"),
    }
