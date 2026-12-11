"""Persistence, optimistic concurrency, consent lifecycle, account deletion and drafts."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.main import create_app
from tests.identity.conftest import PASSWORD, TEST_DB, Harness, HarnessFactory, make_settings
from tests.profiles.conftest import ABOUT, BASICS, PREFS, User, make_user

PROMPTS = [{"questionId": "sunday", "answer": "Un paseo largo y café."}]


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(TEST_DB, poolclass=NullPool)
    yield eng
    await eng.dispose()


async def _scalar(engine: AsyncEngine, sql: str, **params: Any) -> Any:
    async with engine.connect() as conn:
        return (await conn.execute(text(sql), params)).scalar_one()


# ------------------------------------------------------------------ persistence
async def test_profile_survives_a_new_app_instance(
    h: Harness, make_harness: HarnessFactory, consenting: User
) -> None:
    assert (await consenting.put("/preferences", PREFS)).status_code == 200
    r = await consenting.patch({"basics": BASICS, "about": ABOUT, "prompts": PROMPTS})
    assert r.status_code == 200
    expected = r.json()

    # A brand-new application (nothing in memory) against the same database.
    app2 = create_app(make_settings())
    app2.state.identity.clock = h.clock  # the token was issued by the harness' fake clock
    client2 = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app2, raise_app_exceptions=False), base_url="http://test"
    )
    try:
        again = await client2.get(
            "/api/v1/me/profile", headers={"Authorization": f"Bearer {consenting.token}"}
        )
        assert again.status_code == 200, again.text
        body = again.json()
        assert body["basics"] == expected["basics"]
        assert body["about"] == expected["about"]
        assert body["prompts"] == expected["prompts"]
        assert body["preferences"] == expected["preferences"]
        assert body["version"] == expected["version"]
    finally:
        await client2.aclose()
        await app2.state.engine.dispose()


async def test_birth_date_is_not_stored_in_profiles(engine: AsyncEngine, consenting: User) -> None:
    await consenting.patch({"basics": BASICS})
    columns = await _scalar(
        engine,
        "SELECT string_agg(column_name, ',') FROM information_schema.columns "
        "WHERE table_name = 'profiles'",
    )
    assert "birth" not in columns
    assert "age" not in columns.replace("manage", "").split(",")


async def test_lists_are_stored_normalised_and_ordered(
    engine: AsyncEngine, consenting: User
) -> None:
    await consenting.patch({"about": {"interests": ["wine", "running", "books"]}})
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text("SELECT interest_id, position FROM profile_interests ORDER BY position")
            )
        ).all()
    assert [tuple(r) for r in rows] == [("wine", 0), ("running", 1), ("books", 2)]


# ------------------------------------------------------------------ optimistic concurrency
async def test_expected_version_conflict_on_patch(consenting: User) -> None:
    first = (await consenting.patch({"basics": BASICS})).json()
    assert first["version"] == 1
    ok = await consenting.patch({"expectedVersion": 1, "about": {"bio": "uno"}})
    assert ok.status_code == 200
    assert ok.json()["version"] == 2
    stale = await consenting.patch({"expectedVersion": 1, "about": {"bio": "dos"}})
    assert stale.status_code == 409
    assert stale.headers["content-type"].startswith("application/problem+json")
    assert stale.json()["code"] == "version_conflict"
    assert stale.json()["currentVersion"] == 2
    assert (await consenting.get("/profile")).json()["about"]["bio"] == "uno"


async def test_expected_version_on_a_missing_profile(consenting: User) -> None:
    r = await consenting.patch({"expectedVersion": 3, "basics": BASICS})
    assert r.status_code == 409
    assert r.json()["currentVersion"] == 0
    assert (await consenting.get("/profile")).json()[
        "profileStatus"
    ] == "not_started"  # rolled back
    ok = await consenting.patch({"expectedVersion": 0, "basics": BASICS})
    assert ok.status_code == 200 and ok.json()["version"] == 1


async def test_concurrent_patches_serialise_and_versions_are_coherent(consenting: User) -> None:
    await consenting.patch({"basics": BASICS})
    bios = [f"bio {i}" for i in range(8)]
    results = await asyncio.gather(*(consenting.patch({"about": {"bio": b}}) for b in bios))
    assert [r.status_code for r in results] == [200] * 8
    versions = sorted(r.json()["version"] for r in results)
    assert versions == list(range(2, 10))  # each write got its own, consecutive version
    final = (await consenting.get("/profile")).json()
    assert final["version"] == 9
    assert final["about"]["bio"] in bios


async def test_concurrent_first_writes_create_a_single_row(
    engine: AsyncEngine, consenting: User
) -> None:
    results = await asyncio.gather(
        *(consenting.patch({"basics": {"firstName": f"Ana{'a' * i}"}}) for i in range(6))
    )
    assert [r.status_code for r in results] == [200] * 6
    assert sorted(r.json()["version"] for r in results) == [1, 2, 3, 4, 5, 6]
    assert await _scalar(engine, "SELECT count(*) FROM profiles") == 1


async def test_concurrent_writes_with_the_same_expected_version_only_one_wins(
    consenting: User,
) -> None:
    await consenting.patch({"basics": BASICS})
    results = await asyncio.gather(
        *(consenting.patch({"expectedVersion": 1, "about": {"bio": f"b{i}"}}) for i in range(5))
    )
    codes = sorted(r.status_code for r in results)
    assert codes == [200, 409, 409, 409, 409]
    assert (await consenting.get("/profile")).json()["version"] == 2


async def test_concurrent_preferences_keep_a_coherent_version(consenting: User) -> None:
    results = await asyncio.gather(
        *(consenting.put("/preferences", PREFS | {"ageMax": 30 + i}) for i in range(5))
    )
    assert [r.status_code for r in results] == [200] * 5
    assert sorted(r.json()["preferences"]["version"] for r in results) == [1, 2, 3, 4, 5]


async def test_concurrent_roles_and_patch_do_not_lose_updates(consenting: User) -> None:
    await consenting.patch({"basics": BASICS})
    a, b = await asyncio.gather(
        consenting.put("/roles", {"cupid": True, "seeking": True}),
        consenting.patch({"about": {"bio": "x"}}),
    )
    assert a.status_code == b.status_code == 200
    final = (await consenting.get("/profile")).json()
    assert final["roles"]["seeking"] is True
    assert final["about"]["bio"] == "x"
    assert final["version"] == 3


# ------------------------------------------------------------------ consent lifecycle
async def test_withdrawing_the_consent_retires_sensitive_data(
    engine: AsyncEngine, consenting: User
) -> None:
    consenting.photos(1)
    await consenting.patch({"basics": BASICS, "about": ABOUT})
    await consenting.put("/preferences", PREFS)
    body = (await consenting.put("/roles", {"cupid": False, "seeking": True})).json()
    assert body["eligibility"]["visible"] is True
    version_before = body["version"]

    assert (await consenting.consent(False)).status_code == 200
    after = (await consenting.get("/profile")).json()
    assert after["roles"] == {"cupid": True, "seeking": False}  # never left without a role
    assert after["basics"]["gender"] is None
    assert after["preferences"] is None
    assert after["basics"]["firstName"] == "Ana"  # public data stays
    assert after["about"]["bio"] == ABOUT["bio"]
    assert after["eligibility"]["consentGranted"] is False
    assert after["eligibility"]["visible"] is False
    assert "consent_missing" in after["eligibility"]["blockers"]
    assert after["version"] == version_before + 1
    assert await _scalar(engine, "SELECT count(*) FROM search_preferences") == 0
    assert await _scalar(engine, "SELECT count(*) FROM profiles WHERE gender IS NOT NULL") == 0

    # Seeking again is impossible until the consent is granted again.
    assert (await consenting.put("/roles", {"cupid": True, "seeking": True})).status_code == 403
    await consenting.consent(True)
    assert (await consenting.put("/roles", {"cupid": True, "seeking": True})).status_code == 200


async def test_withdrawing_keeps_cupid_roles_and_ignores_other_consents(
    consenting: User,
) -> None:
    await consenting.patch({"basics": BASICS})
    await consenting.put("/roles", {"cupid": True, "seeking": True})
    marketing = await consenting.h.put(
        "/api/v1/account/consents",
        {"decisions": [{"kind": "marketing_emails", "version": "2026-12-dev", "granted": True}]},
        token=consenting.token,
    )
    assert marketing.status_code == 200
    body = (await consenting.get("/profile")).json()
    assert body["roles"]["seeking"] is True  # unrelated consent: untouched
    assert body["basics"]["gender"] == "woman"


async def test_consent_withdrawal_without_profile_is_harmless(user: User) -> None:
    await user.consent()
    assert (await user.consent(False)).status_code == 200
    assert (await user.get("/profile")).json()["profileStatus"] == "not_started"


# ------------------------------------------------------------------ account deletion
async def test_account_deletion_erases_the_profile(engine: AsyncEngine, consenting: User) -> None:
    await consenting.patch({"basics": BASICS, "about": ABOUT, "prompts": PROMPTS})
    await consenting.put("/preferences", PREFS)
    await consenting.put("/roles", {"cupid": True, "seeking": True})
    await consenting.put("/onboarding-draft", {"step": "about", "values": {"bio": "borrador"}})
    other = await make_user(consenting.h, "otra@example.com")
    await other.patch({"basics": {"firstName": "Otra"}})

    r = await consenting.h.post(
        "/api/v1/account/deletion",
        {"password": PASSWORD, "confirm": "DELETE"},
        token=consenting.token,
    )
    assert r.status_code == 202, r.text
    for table in (
        "profiles",
        "profile_interests",
        "profile_lifestyle",
        "profile_traits",
        "profile_prompts",
        "search_preferences",
        "onboarding_drafts",
    ):
        count = await _scalar(
            engine, f"SELECT count(*) FROM {table} WHERE account_id = :a", a=consenting.id
        )
        assert count == 0, table
    # The other account is untouched.
    assert await _scalar(engine, "SELECT count(*) FROM profiles") == 1
    assert (await consenting.get("/profile")).status_code == 401


# ------------------------------------------------------------------ onboarding draft
async def test_draft_lifecycle(consenting: User) -> None:
    empty = await consenting.get("/onboarding-draft")
    assert empty.status_code == 200
    assert empty.json() == {"draft": None}

    saved = await consenting.put(
        "/onboarding-draft", {"step": "basics", "values": {"firstName": "An", "gender": "woman"}}
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 1
    assert saved.json()["step"] == "basics"
    assert saved.json()["values"] == {"firstName": "An", "gender": "woman"}

    second = await consenting.put(
        "/onboarding-draft",
        {"step": "about", "values": {"bio": "x"}, "expectedRevision": 1},
    )
    assert second.json()["revision"] == 2
    stale = await consenting.put(
        "/onboarding-draft", {"step": "about", "values": {}, "expectedRevision": 1}
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "version_conflict"
    assert stale.json()["currentVersion"] == 2

    got = (await consenting.get("/onboarding-draft")).json()["draft"]
    assert got["step"] == "about" and got["values"] == {"bio": "x"} and got["revision"] == 2
    assert (await consenting.delete("/onboarding-draft")).status_code == 204
    assert (await consenting.get("/onboarding-draft")).json() == {"draft": None}
    assert (await consenting.delete("/onboarding-draft")).status_code == 204  # idempotent


async def test_draft_never_publishes_anything(engine: AsyncEngine, consenting: User) -> None:
    await consenting.put(
        "/onboarding-draft", {"step": "basics", "values": {"firstName": "Zed", "city": "Nowhere"}}
    )
    assert await _scalar(engine, "SELECT count(*) FROM profiles") == 0
    assert (await consenting.get("/profile")).json()["profileStatus"] == "not_started"


async def test_draft_validation(consenting: User) -> None:
    unknown = await consenting.put("/onboarding-draft", {"step": "nope", "values": {}})
    assert unknown.status_code == 422
    assert {"field": "step", "code": "unknown_option"} in unknown.json()["errors"]
    big = await consenting.put(
        "/onboarding-draft", {"step": "about", "values": {"bio": "x" * 40_000}}
    )
    assert big.status_code == 422
    assert {"field": "values", "code": "too_long"} in big.json()["errors"]
    for values in ([1, 2], "text", 5, None):
        r = await consenting.put("/onboarding-draft", {"step": "about", "values": values})
        assert r.status_code == 422, values
    extra = await consenting.put(
        "/onboarding-draft", {"step": "about", "values": {}, "accountId": consenting.id}
    )
    assert extra.status_code == 422
    just_fits = await consenting.put(
        "/onboarding-draft", {"step": "about", "values": {"bio": "x" * 32_000}}
    )
    assert just_fits.status_code == 200


async def test_drafts_are_per_account(h: Harness, consenting: User) -> None:
    other = await make_user(h, "otra@example.com")
    await consenting.put("/onboarding-draft", {"step": "about", "values": {"bio": "mio"}})
    assert (await other.get("/onboarding-draft")).json() == {"draft": None}
    await other.put("/onboarding-draft", {"step": "about", "values": {"bio": "suyo"}})
    assert (await consenting.get("/onboarding-draft")).json()["draft"]["values"] == {"bio": "mio"}


async def test_concurrent_first_draft_writes(engine: AsyncEngine, consenting: User) -> None:
    results = await asyncio.gather(
        *(
            consenting.put("/onboarding-draft", {"step": "about", "values": {"n": i}})
            for i in range(5)
        )
    )
    assert [r.status_code for r in results] == [200] * 5
    assert sorted(r.json()["revision"] for r in results) == [1, 2, 3, 4, 5]
    assert await _scalar(engine, "SELECT count(*) FROM onboarding_drafts") == 1


# ------------------------------------------------------------------ database constraints
async def test_database_rejects_invalid_rows(engine: AsyncEngine, consenting: User) -> None:
    from sqlalchemy.exc import IntegrityError

    await consenting.patch({"basics": BASICS})
    bad = [
        "UPDATE profiles SET is_cupid = false, is_seeking = false",
        "UPDATE profiles SET gender = 'robot'",
        "UPDATE profiles SET bio = repeat('x', 301)",
        "UPDATE profiles SET first_name = ''",
        "UPDATE profiles SET locality_id = '00000'",
        "INSERT INTO search_preferences (account_id, genders, any_gender, age_min, age_max, "
        f"max_distance_km) VALUES ('{consenting.id}', '{{man}}', true, 20, 30, 10)",
        "INSERT INTO search_preferences (account_id, genders, any_gender, age_min, age_max, "
        f"max_distance_km) VALUES ('{consenting.id}', '{{alien}}', false, 20, 30, 10)",
        "INSERT INTO search_preferences (account_id, genders, any_gender, age_min, age_max, "
        f"max_distance_km) VALUES ('{consenting.id}', '{{man}}', false, 17, 30, 10)",
        "INSERT INTO search_preferences (account_id, genders, any_gender, age_min, age_max, "
        f"max_distance_km) VALUES ('{consenting.id}', '{{man}}', false, 40, 30, 10)",
        "INSERT INTO search_preferences (account_id, genders, any_gender, age_min, age_max, "
        f"max_distance_km) VALUES ('{consenting.id}', '{{man}}', false, 20, 30, 301)",
        f"INSERT INTO profile_interests VALUES ('{consenting.id}', 'yoga', 12)",
        f"INSERT INTO onboarding_drafts (account_id, step, values) VALUES ('{consenting.id}', 'zz', '{{}}')",
    ]
    for sql in bad:
        with pytest.raises(IntegrityError):
            async with engine.begin() as conn:
                await conn.execute(text(sql))
    # Duplicate position and cascade from the profile.
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO profile_interests VALUES (:a, 'yoga', 0), (:a, 'gym', 1)"),
            {"a": consenting.id},
        )
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO profile_interests VALUES (:a, 'padel', 1)"), {"a": consenting.id}
            )
    async with engine.begin() as conn:
        await conn.execute(text("DELETE FROM profiles WHERE account_id = :a"), {"a": consenting.id})
    assert await _scalar(engine, "SELECT count(*) FROM profile_interests") == 0


async def test_withdrawing_the_consent_filters_sensitive_keys_from_the_draft(
    consenting: User,
) -> None:
    values = {"firstName": "Ana", "gender": "woman", "preferences": {"ageMin": 20}, "bio": "hola"}
    await consenting.put("/onboarding-draft", {"step": "basics", "values": values})
    await consenting.consent(False)
    draft = (await consenting.get("/onboarding-draft")).json()["draft"]
    assert draft["values"] == {"firstName": "Ana", "bio": "hola"}
    assert draft["revision"] == 2
    await consenting.consent(True)
    await consenting.consent(False)  # nothing sensitive left: revision untouched
    assert (await consenting.get("/onboarding-draft")).json()["draft"]["revision"] == 2
