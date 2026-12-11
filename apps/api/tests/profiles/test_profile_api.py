"""Profile persistence API (Phase 4): sections, roles, preferences, completeness, eligibility."""

from typing import Any

import pytest

from tests.profiles.conftest import ABOUT, BASICS, MADRID, PREFS, P, User

PROMPTS = [{"questionId": "sunday", "answer": "Un paseo largo y café."}]


async def _full_profile(user: User, photos: int = 2) -> Any:
    assert (await user.consent()).status_code == 200
    r = await user.patch({"basics": BASICS, "about": ABOUT, "prompts": PROMPTS})
    assert r.status_code == 200, r.text
    assert (await user.put("/preferences", PREFS)).status_code == 200
    user.photos(photos)
    r = await user.put("/roles", {"cupid": True, "seeking": True})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ not started / create
async def test_get_without_row_is_not_started_and_creates_nothing(user: User) -> None:
    r = await user.get("/profile")
    assert r.status_code == 200
    body = r.json()
    assert body["profileStatus"] == "not_started"
    assert body["roles"] == {"cupid": False, "seeking": False}  # not chosen yet (no row)
    assert body["version"] == 0
    assert body["basics"]["birthDate"] == "1990-05-17"  # from the account
    assert body["declaredAge"] == 36
    assert body["ageVerified"] is False
    assert body["photoCount"] == 0
    assert body["preferences"] is None
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from tests.identity.conftest import TEST_DB

    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.connect() as conn:
        count = (await conn.execute(text("SELECT count(*) FROM profiles"))).scalar_one()
    await engine.dispose()
    assert count == 0


async def test_patch_creates_and_get_recovers(consenting: User) -> None:
    r = await consenting.patch({"basics": BASICS, "about": ABOUT, "prompts": PROMPTS})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["version"] == 1
    assert body["profileStatus"] == "complete"  # cupid role: name + birth date
    assert body["basics"]["firstName"] == "Ana"
    assert body["basics"]["city"] == {"id": MADRID, "name": "Madrid", "province": "Madrid"}
    assert body["basics"]["gender"] == "woman"
    assert body["about"]["interests"] == ["running", "books", "wine"]  # order kept
    assert body["prompts"] == [{"questionId": "sunday", "answer": "Un paseo largo y café."}]
    again = (await consenting.get("/profile")).json()
    assert again == body | {"updatedAt": again["updatedAt"]}


async def test_cupid_only_profile_is_complete_with_name(user: User) -> None:
    r = await user.patch({"basics": {"firstName": "Ana"}})
    body = r.json()
    assert body["profileStatus"] == "complete"
    assert body["completeness"]["cupidReady"] is True
    assert body["completeness"]["seekingReady"] is False


async def test_sections_not_sent_are_kept_and_sent_ones_replace(consenting: User) -> None:
    await consenting.patch({"basics": BASICS, "about": ABOUT, "prompts": PROMPTS})
    r = await consenting.patch({"about": {"bio": "Otra", "interests": ["yoga"]}})
    body = r.json()
    assert body["basics"]["firstName"] == "Ana"  # untouched
    assert body["prompts"] == [{"questionId": "sunday", "answer": "Un paseo largo y café."}]
    assert body["about"] == {
        "bio": "Otra",
        "occupation": None,
        "interests": ["yoga"],
        "lifestyle": [],
        "traits": [],
    }
    assert body["version"] == 2
    cleared = (await consenting.patch({"prompts": []})).json()
    assert cleared["prompts"] == []
    assert cleared["version"] == 3


async def test_basics_replacement_clears_missing_fields(consenting: User) -> None:
    await consenting.patch({"basics": BASICS})
    body = (await consenting.patch({"basics": {"firstName": "Ana"}})).json()
    assert body["basics"]["city"] is None
    assert body["basics"]["gender"] is None


# ------------------------------------------------------------------ validation
@pytest.mark.parametrize(
    ("body", "field", "code"),
    [
        ({"basics": {"firstName": ""}}, "basics.firstName", "required"),
        ({"basics": {"firstName": "Ana2"}}, "basics.firstName", "invalid_format"),
        ({"basics": {"firstName": "Ana", "cityId": "99999"}}, "basics.cityId", "unknown_option"),
        ({"basics": {"firstName": "Ana", "cityId": "Madrid"}}, "basics.cityId", "unknown_option"),
        ({"basics": {"firstName": "Ana", "gender": "robot"}}, "basics.gender", "unknown_option"),
        ({"about": {"bio": "x" * 301}}, "about.bio", "too_long"),
        ({"about": {"interests": ["nope"]}}, "about.interests[0]", "unknown_option"),
        ({"about": {"interests": ["yoga", "yoga"]}}, "about.interests[1]", "duplicate"),
        (
            {
                "about": {
                    "interests": [
                        i
                        for i in (
                            "running",
                            "yoga",
                            "gym",
                            "padel",
                            "football",
                            "swimming",
                            "cycling",
                            "climbing",
                            "surfing",
                            "skating",
                            "books",
                        )
                    ]
                }
            },
            "about.interests",
            "too_many",
        ),
        (
            {"about": {"lifestyle": ["early_bird", "night_owl"]}},
            "about.lifestyle[1]",
            "exclusive_conflict",
        ),
        (
            {"about": {"traits": ["calm", "humor", "empathy", "curiosity"]}},
            "about.traits",
            "too_many",
        ),
        (
            {"prompts": [{"questionId": "zzz", "answer": "x"}]},
            "prompts[0].questionId",
            "unknown_option",
        ),
        (
            {
                "prompts": [
                    {"questionId": "sunday", "answer": "a"},
                    {"questionId": "sunday", "answer": "b"},
                ]
            },
            "prompts[1].questionId",
            "duplicate",
        ),
        (
            {"prompts": [{"questionId": "sunday", "answer": "x" * 141}]},
            "prompts[0].answer",
            "too_long",
        ),
    ],
)
async def test_validation_errors_have_code_and_field(
    consenting: User, body: dict[str, Any], field: str, code: str
) -> None:
    r = await consenting.patch(body)
    assert r.status_code == 422, r.text
    assert r.headers["content-type"].startswith("application/problem+json")
    problem = r.json()
    assert problem["code"] == "validation_failed"
    assert {"field": field, "code": code} in problem["errors"]
    # nothing was written
    assert (await consenting.get("/profile")).json()["profileStatus"] == "not_started"


async def test_extra_fields_are_forbidden(user: User) -> None:
    for body in (
        {"basics": {"firstName": "Ana", "birthDate": "1990-05-17"}},
        {"basics": {"firstName": "Ana", "city": "Madrid"}},
        {"completeness": {"percent": 100}},
        {"eligibility": {"eligible": True}},
        {"version": 9},
        {"accountId": "00000000-0000-0000-0000-000000000000"},
    ):
        r = await user.patch(body)
        assert r.status_code == 422, body
        assert r.json()["code"] == "invalid_request"
    assert (await user.put("/roles", {"cupid": True, "seeking": False, "x": 1})).status_code == 422
    assert (await user.put("/preferences", PREFS | {"extra": True})).status_code == 422


async def test_birth_date_cannot_be_written_to_the_profile(user: User) -> None:
    r = await user.patch({"basics": {"firstName": "Ana", "birthDate": "2000-01-01"}})
    assert r.status_code == 422
    assert (await user.get("/profile")).json()["basics"]["birthDate"] == "1990-05-17"


# ------------------------------------------------------------------ localities
async def test_localities_search(h: Any, user: User) -> None:
    r = await h.get("/api/v1/catalog/localities", params={"q": "Mad"})  # public, no token
    assert r.status_code == 200
    names = [x["name"] for x in r.json()]
    assert names[0] == "Madrid"  # by population
    assert r.json()[0] == {"id": MADRID, "name": "Madrid", "province": "Madrid"}
    accents = (await h.get("/api/v1/catalog/localities", params={"q": "ávi"})).json()
    assert any(x["name"] == "Ávila" for x in accents)
    plain = (await h.get("/api/v1/catalog/localities", params={"q": "avi"})).json()
    assert [x["id"] for x in plain] == [x["id"] for x in accents]
    limited = (await h.get("/api/v1/catalog/localities", params={"q": "san", "limit": 3})).json()
    assert len(limited) == 3
    article = (await h.get("/api/v1/catalog/localities", params={"q": "el ballestero"})).json()
    assert article and article[0]["name"] == "El Ballestero"


@pytest.mark.parametrize(
    "params", [{"q": "a"}, {"q": ""}, {}, {"q": "ma", "limit": 21}, {"q": "ma", "limit": 0}]
)
async def test_localities_search_rejects_bad_queries(h: Any, params: dict[str, Any]) -> None:
    assert (await h.get("/api/v1/catalog/localities", params=params)).status_code == 422


async def test_localities_search_is_not_a_like_injection(h: Any) -> None:
    for q in ("%%", "__", "m%", "\\\\"):
        r = await h.get("/api/v1/catalog/localities", params={"q": q})
        assert r.status_code == 200
        assert r.json() == []


# ------------------------------------------------------------------ roles
async def test_roles_need_one_active(user: User) -> None:
    r = await user.put("/roles", {"cupid": False, "seeking": False})
    assert r.status_code == 422
    assert r.json()["errors"] == [{"field": "roles", "code": "required"}]


async def test_roles_create_the_row_and_bump_version(user: User) -> None:
    r = await user.put("/roles", {"cupid": True, "seeking": False})
    assert r.status_code == 200
    assert r.json()["version"] == 1
    assert r.json()["profileStatus"] == "incomplete"  # no name yet
    assert (await user.put("/roles", {"cupid": True, "seeking": False})).json()["version"] == 2


async def test_seeking_requires_the_sensitive_consent(user: User) -> None:
    r = await user.put("/roles", {"cupid": True, "seeking": True})
    assert r.status_code == 403
    assert r.json()["code"] == "consent_required"
    assert (await user.get("/profile")).json()["profileStatus"] == "not_started"
    await user.consent()
    ok = await user.put("/roles", {"cupid": False, "seeking": True})
    assert ok.status_code == 200
    assert ok.json()["roles"] == {"cupid": False, "seeking": True}


async def test_gender_and_preferences_need_the_consent(user: User) -> None:
    r = await user.patch({"basics": {"firstName": "Ana", "gender": "woman"}})
    assert r.status_code == 403 and r.json()["code"] == "consent_required"
    r = await user.put("/preferences", PREFS)
    assert r.status_code == 403 and r.json()["code"] == "consent_required"
    # Without gender the section is allowed (Cupid-only users never need the consent).
    assert (await user.patch({"basics": {"firstName": "Ana"}})).status_code == 200
    await user.consent()
    assert (await user.patch({"basics": BASICS})).status_code == 200


async def test_seeking_off_does_not_need_consent(user: User) -> None:
    assert (await user.put("/roles", {"cupid": True, "seeking": False})).status_code == 200


# ------------------------------------------------------------------ preferences
async def test_preferences_roundtrip_and_versions(consenting: User) -> None:
    r = await consenting.put("/preferences", PREFS)
    assert r.status_code == 200, r.text
    prefs = r.json()["preferences"]
    assert prefs == {
        "genders": ["man"],
        "anyGender": False,
        "ageMin": 25,
        "ageMax": 40,
        "maxDistanceKm": 50,
        "version": 1,
    }
    assert r.json()["version"] == 1  # row created by this write
    second = (
        await consenting.put("/preferences", PREFS | {"ageMax": 45, "expectedVersion": 1})
    ).json()
    assert second["preferences"]["version"] == 2
    assert second["preferences"]["ageMax"] == 45
    stale = await consenting.put("/preferences", PREFS | {"expectedVersion": 1})
    assert stale.status_code == 409
    assert stale.json()["code"] == "version_conflict"
    assert stale.json()["currentVersion"] == 2
    assert (await consenting.get("/profile")).json()["preferences"]["ageMax"] == 45


@pytest.mark.parametrize(
    ("override", "field", "code"),
    [
        ({"ageMin": 17}, "preferences.ageMin", "out_of_range"),
        ({"ageMax": 100}, "preferences.ageMax", "out_of_range"),
        ({"ageMin": 50, "ageMax": 30}, "preferences.ageMin", "invalid_range"),
        ({"maxDistanceKm": 0}, "preferences.maxDistanceKm", "out_of_range"),
        ({"maxDistanceKm": 301}, "preferences.maxDistanceKm", "out_of_range"),
        ({"genders": ["man", "man"]}, "preferences.genders[1]", "duplicate"),
        ({"genders": ["alien"]}, "preferences.genders[0]", "unknown_option"),
        ({"genders": ["man"], "anyGender": True}, "preferences.genders", "conflict"),
    ],
)
async def test_preferences_are_strict(
    consenting: User, override: dict[str, Any], field: str, code: str
) -> None:
    r = await consenting.put("/preferences", PREFS | override)
    assert r.status_code == 422, r.text
    assert {"field": field, "code": code} in r.json()["errors"]
    assert (await consenting.get("/profile")).json()["preferences"] is None


async def test_any_gender_is_explicit_and_exclusive(consenting: User) -> None:
    ok = await consenting.put("/preferences", PREFS | {"genders": [], "anyGender": True})
    assert ok.status_code == 200
    assert ok.json()["completeness"]["missingRequired"] is not None
    # An empty list without anyGender is stored but does NOT satisfy the requirement.
    empty = (
        await consenting.put("/preferences", PREFS | {"genders": [], "anyGender": False})
    ).json()
    assert empty["preferences"]["genders"] == []
    assert empty["preferences"]["anyGender"] is False
    await consenting.put("/roles", {"cupid": True, "seeking": True})
    again = (await consenting.get("/profile")).json()
    assert "preference_genders" in again["completeness"]["missingRequired"]


# ------------------------------------------------------------------ completeness and eligibility
async def test_full_profile_is_complete_and_visible(user: User) -> None:
    body = await _full_profile(user)
    assert body["profileStatus"] == "complete"
    assert body["completeness"]["seekingReady"] is True
    assert body["completeness"]["missingRequired"] == []
    assert body["photoCount"] == 2
    e = body["eligibility"]
    assert e == {
        "seekingRequested": True,
        "profileComplete": True,
        "consentGranted": True,
        "accountActive": True,
        "ageConfirmed": True,
        "eligible": True,
        "visible": True,
        "blockers": [],
    }


async def test_missing_photo_blocks_eligibility(user: User) -> None:
    body = await _full_profile(user, photos=0)
    assert body["profileStatus"] == "incomplete"
    assert "photo" in body["completeness"]["missingRequired"]
    assert body["eligibility"]["eligible"] is False
    assert body["eligibility"]["blockers"] == ["profile_incomplete"]
    user.photos(1)
    assert (await user.get("/profile")).json()["eligibility"]["visible"] is True


async def test_seeking_off_is_a_blocker_but_eligible(user: User) -> None:
    await _full_profile(user)
    body = (await user.put("/roles", {"cupid": True, "seeking": False})).json()
    assert body["eligibility"]["eligible"] is True
    assert body["eligibility"]["visible"] is False
    assert body["eligibility"]["blockers"] == ["seeking_off"]


async def test_eligibility_cannot_be_forced_by_the_client(user: User) -> None:
    await user.consent()
    await user.patch({"basics": {"firstName": "Ana"}})
    body = (await user.get("/profile")).json()
    assert body["eligibility"]["eligible"] is False


# ------------------------------------------------------------------ preview
async def test_preview_is_the_public_projection(user: User) -> None:
    await _full_profile(user)
    r = await user.get("/profile/preview")
    assert r.status_code == 200
    body = r.json()
    assert body["firstName"] == "Ana"
    assert body["age"] == 36
    assert body["city"] == "Madrid"
    assert len(body["photos"]) == 2
    assert set(body) == {
        "firstName", "age", "city", "occupation", "bio", "interests", "lifestyle", "traits",
        "prompts", "photos",
    }  # fmt: skip
    text = r.text.lower()
    for private in (
        "1990",
        "birthdate",
        "gender",
        "woman",
        "preferences",
        "maxdistance",
        "roles",
        "email",
    ):
        assert private not in text, private


async def test_preview_requires_a_name(user: User) -> None:
    r = await user.get("/profile/preview")
    assert r.status_code == 422
    assert {"field": "basics.firstName", "code": "required"} in r.json()["errors"]


# ------------------------------------------------------------------ authentication
async def test_all_routes_require_a_token(h: Any) -> None:
    for method, path in (
        ("GET", f"{P}/profile"),
        ("PATCH", f"{P}/profile"),
        ("PUT", f"{P}/roles"),
        ("PUT", f"{P}/preferences"),
        ("GET", f"{P}/profile/preview"),
        ("GET", f"{P}/onboarding-draft"),
        ("PUT", f"{P}/onboarding-draft"),
        ("DELETE", f"{P}/onboarding-draft"),
    ):
        r = await h.client.request(method, path, json={})
        assert r.status_code == 401, (method, path)
        r = await h.client.request(
            method, path, json={}, headers={"X-Dev-User-Id": "0b0c1f0e-6c1d-4f5b-9a63-0f6a4c1f3b11"}
        )
        assert r.status_code == 401, (method, path)


async def test_pending_account_gets_403(h: Any) -> None:
    token = (await h.signup())["tokens"]["accessToken"]  # no age declaration yet
    r = await h.get(f"{P}/profile", token=token)
    assert r.status_code == 403
    assert r.json()["code"] == "account_requirements_pending"


async def test_each_account_only_sees_its_own_profile(h: Any, user: User) -> None:
    from tests.profiles.conftest import make_user

    await user.patch({"basics": {"firstName": "Ana"}, "about": {"bio": "secreto de Ana"}})
    other = await make_user(h, "otro@example.com")
    body = (await other.get("/profile")).json()
    assert body["profileStatus"] == "not_started"
    assert "secreto" not in str(body)
    await other.patch({"basics": {"firstName": "Beto"}})
    mine = (await user.get("/profile")).json()
    assert mine["basics"]["firstName"] == "Ana"
