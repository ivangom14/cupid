"""Phase 4 review (D): profiles API — privacy, mass assignment, consent, robustness."""

import json
from typing import Any

import httpx
import pytest

from tests.security.phase4.conftest import ME, Harness, Session, bearer, consent, sql

from .conftest import ph  # noqa: F401

BASICS = {"firstName": "Zoe", "cityId": "28079", "gender": "woman"}
ABOUT = {
    "bio": "BIO-MARKER-77 camino por la sierra.",
    "occupation": "Diseñadora",
    "interests": ["running", "books", "wine"],
    "lifestyle": ["early_bird"],
    "traits": ["curiosity"],
}
PREFS = {"genders": ["man"], "anyGender": False, "ageMin": 25, "ageMax": 40, "maxDistanceKm": 50}


async def seed(ana: Session, *, with_consent: bool = True) -> None:
    h = ana.h
    if with_consent:
        assert (await consent(h, ana.token)).status_code == 200
    r = await h.client.patch(
        f"{ME}/profile",
        json={"basics": BASICS, "about": ABOUT},
        headers=bearer(ana.token),
    )
    assert r.status_code == 200, r.text
    if with_consent:
        r = await h.put(f"{ME}/preferences", PREFS, token=ana.token)
        assert r.status_code == 200, r.text
        r = await h.put(f"{ME}/roles", {"cupid": True, "seeking": True}, token=ana.token)
        assert r.status_code == 200, r.text


def walk(value: Any) -> tuple[set[str], list[str]]:
    keys: set[str] = set()
    strings: list[str] = []

    def rec(v: Any) -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                keys.add(k)
                rec(x)
        elif isinstance(v, list):
            for x in v:
                rec(x)
        elif isinstance(v, str):
            strings.append(v)

    rec(value)
    return keys, strings


# ---------------------------------------------------------------------------- exposure
async def test_preview_exposes_nothing_private(ana: Session) -> None:
    await seed(ana)
    await ana.upload()
    r = await ana.h.get(f"{ME}/profile/preview", token=ana.token)
    assert r.status_code == 200, r.text
    keys, strings = walk(r.json())
    private = {
        "birthDate",
        "gender",
        "preferences",
        "roles",
        "email",
        "eligibility",
        "completeness",
        "version",
        "accountId",
        "storageKey",
        "location",
        "cityId",
        "consent",
        "declaredAge",
        "ageVerified",
        "anyGender",
        "ageMin",
        "ageMax",
        "maxDistanceKm",
    }
    assert not keys & private, keys & private
    blob = json.dumps(r.json())
    for secret in ("1990-05-17", "ana@example.com", "woman", "28079"):
        assert secret not in blob
    assert r.json()["age"] == 36  # computed, never the date
    assert [s for s in strings if "/media/photos/" in s]  # signed URLs only, no storage keys


async def test_my_profile_birth_date_is_the_accounts_and_not_writable(ana: Session) -> None:
    await seed(ana)
    me = (await ana.h.get(f"{ME}/profile", token=ana.token)).json()
    assert me["basics"]["birthDate"] == "1990-05-17"
    for body in (
        {"basics": {**BASICS, "birthDate": "2000-01-01"}},
        {"birthDate": "2000-01-01"},
    ):
        r = await ana.h.client.patch(f"{ME}/profile", json=body, headers=bearer(ana.token))
        assert r.status_code == 422
    rows = await sql("SELECT birth_date::text FROM accounts")
    assert rows == [("1990-05-17",)]


# ---------------------------------------------------------------------------- mass assignment
FORBIDDEN_PROFILE_FIELDS = (
    {"profileStatus": "complete"},
    {"completeness": {"percent": 100}},
    {"eligibility": {"eligible": True, "visible": True}},
    {"version": 99},
    {"accountId": "00000000-0000-0000-0000-000000000000"},
    {"photoCount": 6},
    {"updatedAt": "2030-01-01T00:00:00Z"},
    {"roles": {"cupid": True, "seeking": True}},
    {"declaredAge": 99},
    {"ageVerified": True},
)


@pytest.mark.parametrize("extra", FORBIDDEN_PROFILE_FIELDS, ids=lambda e: next(iter(e)))
async def test_profile_patch_rejects_unknown_fields(ana: Session, extra: dict[str, Any]) -> None:
    await seed(ana)
    before = (await ana.h.get(f"{ME}/profile", token=ana.token)).json()
    r = await ana.h.client.patch(
        f"{ME}/profile", json={"basics": BASICS, **extra}, headers=bearer(ana.token)
    )
    assert r.status_code == 422, r.text
    assert (await ana.h.get(f"{ME}/profile", token=ana.token)).json() == before


async def test_all_inputs_forbid_extra_fields(ana: Session) -> None:
    await seed(ana)
    h, t = ana.h, ana.token
    cases: list[tuple[str, str, Any]] = [
        ("PATCH", "/profile", {"basics": {**BASICS, "extra": 1}}),
        ("PATCH", "/profile", {"about": {**ABOUT, "extra": 1}}),
        ("PATCH", "/profile", {"prompts": [{"questionId": "x", "answer": "y", "extra": 1}]}),
        ("PUT", "/roles", {"cupid": True, "seeking": False, "extra": 1}),
        ("PUT", "/preferences", {**PREFS, "extra": 1}),
        ("PUT", "/onboarding-draft", {"step": "basics", "values": {}, "extra": 1}),
        ("POST", "/photos/uploads", {"clientUploadId": "x", "extra": 1}),
    ]
    for method, path, body in cases:
        r = await h.client.request(method, f"{ME}{path}", json=body, headers=bearer(t))
        assert r.status_code == 422, (path, r.text)
    meta = await ana.upload()
    for field in ("status", "position", "accountId", "storageKey", "moderationStatus"):
        r = await ana.reserve(**{field: "x"})  # type: ignore[arg-type]
        assert r.status_code == 422, field
        r = await h.client.patch(
            f"{ME}/photos/{meta['id']}",
            json={"crop": {"x": 0, "y": 0, "width": 1, "height": 1}, field: 1},
            headers=bearer(t),
        )
        assert r.status_code == 422, field
    r = await h.put(f"{ME}/photos/order", {"photoIds": [meta["id"]], "x": 1}, token=t)
    assert r.status_code == 422


async def test_identity_comes_only_from_the_token(h: Harness) -> None:
    a = (await h.ready_user("ana@example.com"))["tokens"]["accessToken"]
    b = (await h.ready_user("ben@example.com"))["tokens"]["accessToken"]
    ana_id = (await h.get("/api/v1/account", token=a)).json()["id"]
    await h.client.patch(f"{ME}/profile", json={"basics": {"firstName": "Ana"}}, headers=bearer(a))
    # Body ids are rejected; query/headers that look like identity are ignored.
    r = await h.client.patch(
        f"{ME}/profile", json={"accountId": ana_id, "basics": {"firstName": "X"}}, headers=bearer(b)
    )
    assert r.status_code == 422
    r = await h.client.get(
        f"{ME}/profile",
        params={"accountId": ana_id, "userId": ana_id},
        headers=bearer(b, **{"X-Dev-User-Id": ana_id, "X-Account-Id": ana_id}),
    )
    assert r.status_code == 200
    assert r.json()["profileStatus"] == "not_started"
    assert r.json()["basics"]["firstName"] is None
    for path in ("/profile", "/profile/preview", "/onboarding-draft", "/photos"):
        anon = await h.client.get(f"{ME}{path}", headers={"X-Dev-User-Id": ana_id})
        assert anon.status_code == 401, path


async def test_pending_requirements_block_every_me_route(h: Harness) -> None:
    token = (await h.signup("nodate@example.com"))["tokens"]["accessToken"]  # no age declared
    for method, path, body in (
        ("GET", "/profile", None),
        ("PATCH", "/profile", {"basics": {"firstName": "A"}}),
        ("PUT", "/roles", {"cupid": True, "seeking": False}),
        ("PUT", "/preferences", PREFS),
        ("GET", "/profile/preview", None),
        ("GET", "/onboarding-draft", None),
        ("PUT", "/onboarding-draft", {"step": "basics", "values": {}}),
        ("DELETE", "/onboarding-draft", None),
        ("GET", "/photos", None),
        ("POST", "/photos/uploads", {"clientUploadId": "6f8f5d2e-3b5b-4c56-9b4b-0a0a0a0a0a0a"}),
    ):
        r = await h.client.request(method, f"{ME}{path}", json=body, headers=bearer(token))
        assert r.status_code == 403, (method, path, r.status_code)


async def test_disabled_account_token_is_rejected(ana: Session) -> None:
    meta = await ana.upload()
    await sql("UPDATE accounts SET status = 'disabled'")
    assert (await ana.h.get(f"{ME}/profile", token=ana.token)).status_code in (401, 403)
    assert (await ana.h.get(f"{ME}/photos", token=ana.token)).status_code in (401, 403)
    assert (await ana.h.get(meta["urls"]["full"])).status_code == 404


# ---------------------------------------------------------------------------- consent
async def test_sensitive_fields_need_consent(ana: Session) -> None:
    h, t = ana.h, ana.token
    r = await h.client.patch(f"{ME}/profile", json={"basics": BASICS}, headers=bearer(t))
    assert r.status_code == 403 and r.json()["code"] == "consent_required"
    assert (
        await h.put(f"{ME}/roles", {"cupid": True, "seeking": True}, token=t)
    ).status_code == 403
    assert (await h.put(f"{ME}/preferences", PREFS, token=t)).status_code == 403
    assert (await h.get(f"{ME}/profile", token=t)).json()["profileStatus"] == "not_started"
    rows = await sql("SELECT count(*) FROM search_preferences")
    assert rows == [(0,)]


async def test_withdrawing_consent_erases_sensitive_data(ana: Session) -> None:
    await seed(ana)
    assert (
        await ana.h.put(
            f"{ME}/onboarding-draft",
            {
                "step": "basics",
                "values": {"gender": "woman", "preferences": PREFS, "firstName": "Zoe"},
            },
            token=ana.token,
        )
    ).status_code == 200
    assert (await consent(ana.h, ana.token, granted=False)).status_code == 200
    me = (await ana.h.get(f"{ME}/profile", token=ana.token)).json()
    assert me["basics"]["gender"] is None and me["preferences"] is None
    assert me["roles"] == {"cupid": True, "seeking": False}
    assert await sql("SELECT gender, is_seeking FROM profiles") == [(None, False)]
    assert await sql("SELECT count(*) FROM search_preferences") == [(0,)]
    draft = (await ana.h.get(f"{ME}/onboarding-draft", token=ana.token)).json()["draft"]
    assert draft["values"] == {"firstName": "Zoe"}


async def test_draft_cannot_hold_sensitive_keys_without_consent(ana: Session) -> None:
    await seed(ana)
    assert (await consent(ana.h, ana.token, granted=False)).status_code == 200
    r = await ana.h.put(
        f"{ME}/onboarding-draft",
        {"step": "basics", "values": {"gender": "woman", "preferences": PREFS, "firstName": "Zoe"}},
        token=ana.token,
    )
    assert r.status_code in (200, 403, 422)
    rows = await sql(
        "SELECT \"values\" ? 'gender' OR \"values\" ? 'preferences' FROM onboarding_drafts"
    )
    assert rows in ([], [(False,)]), rows


async def test_draft_before_any_consent_drops_gender(ana: Session) -> None:
    """Never-consented account: the draft is saved, but without the sensitive keys (F-01)."""
    r = await ana.h.put(
        f"{ME}/onboarding-draft",
        {"step": "basics", "values": {"gender": "woman", "firstName": "Zoe"}},
        token=ana.token,
    )
    assert r.status_code == 200
    assert r.json()["values"] == {"firstName": "Zoe"}


@pytest.mark.parametrize("op", ["patch", "roles", "prefs"])
async def test_consent_withdrawn_during_write_is_not_bypassed(
    ana: Session, monkeypatch: pytest.MonkeyPatch, op: str
) -> None:
    from cupid_api.modules.profiles.application.service import ProfileService

    await seed(ana)
    original = ProfileService._facts
    fired = False

    async def racing(self: ProfileService, account_id: Any) -> Any:
        nonlocal fired
        facts = await original(self, account_id)  # consent still granted here
        if not fired:
            fired = True
            await self.s.rollback()  # the request is between its check and its write
            w = await consent(ana.h, ana.token, granted=False)
            assert w.status_code == 200
        return facts

    monkeypatch.setattr(ProfileService, "_facts", racing)
    h, t = ana.h, ana.token
    if op == "patch":
        await h.client.patch(
            f"{ME}/profile", json={"basics": {**BASICS, "gender": "man"}}, headers=bearer(t)
        )
    elif op == "roles":
        await h.put(f"{ME}/roles", {"cupid": False, "seeking": True}, token=t)
    else:
        await h.put(f"{ME}/preferences", PREFS, token=t)
    monkeypatch.undo()
    rows = await sql(
        "SELECT p.gender IS NOT NULL OR p.is_seeking, (SELECT count(*) FROM search_preferences) "
        "FROM profiles p"
    )
    assert rows == [(False, 0)], rows


# ---------------------------------------------------------------------------- robustness / DoS
NUL = "a\u0000b"


@pytest.mark.parametrize(
    "vector",
    [
        "draft_nul",
        "draft_nan",
        "name_nul",
        "bio_nul",
        "prompt_nul",
        "occupation_nul",
        "draft_surrogate",
        "draft_deep",
        "draft_array",
        "draft_big_key_count",
    ],
)
async def test_hostile_text_never_causes_a_500(ana: Session, vector: str) -> None:
    h, t = ana.h, ana.token
    if vector == "draft_nul":
        r = await h.put(f"{ME}/onboarding-draft", {"step": "basics", "values": {"k": NUL}}, token=t)
    elif vector == "draft_nan":
        r = await h.client.put(
            f"{ME}/onboarding-draft",
            content=b'{"step":"basics","values":{"k":NaN}}',
            headers=bearer(t, **{"Content-Type": "application/json"}),
        )
    elif vector == "draft_surrogate":
        r = await h.client.put(
            f"{ME}/onboarding-draft",
            content=b'{"step":"basics","values":{"k":"\\ud800"}}',
            headers=bearer(t, **{"Content-Type": "application/json"}),
        )
    elif vector == "draft_deep":
        deep = "[" * 5000 + "]" * 5000
        r = await h.client.put(
            f"{ME}/onboarding-draft",
            content=('{"step":"basics","values":{"k":' + deep + "}}").encode(),
            headers=bearer(t, **{"Content-Type": "application/json"}),
        )
    elif vector == "draft_array":
        r = await h.put(
            f"{ME}/onboarding-draft", {"step": "basics", "values": {"k": [1] * 8000}}, token=t
        )
    elif vector == "draft_big_key_count":
        values = {f"k{i}": 1 for i in range(5000)}
        r = await h.put(f"{ME}/onboarding-draft", {"step": "basics", "values": values}, token=t)
    elif vector == "name_nul":
        r = await h.client.patch(
            f"{ME}/profile", json={"basics": {"firstName": NUL}}, headers=bearer(t)
        )
    elif vector == "bio_nul":
        r = await h.client.patch(f"{ME}/profile", json={"about": {"bio": NUL}}, headers=bearer(t))
    elif vector == "occupation_nul":
        r = await h.client.patch(
            f"{ME}/profile", json={"about": {"occupation": NUL}}, headers=bearer(t)
        )
    else:
        r = await h.client.patch(
            f"{ME}/profile",
            json={"prompts": [{"questionId": "sunday", "answer": NUL}]},
            headers=bearer(t),
        )
    assert r.status_code < 500, (vector, r.status_code, r.text[:200])


async def test_server_errors_do_not_log_user_text(
    ana: Session, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    r = await ana.h.client.patch(
        f"{ME}/profile",
        json={"about": {"bio": "LEAK-MARKER-8841\u0000"}},
        headers=bearer(ana.token),
    )
    assert r.status_code >= 400
    assert "LEAK-MARKER-8841" not in caplog.text


async def test_locality_query_with_nul_is_a_client_error(h: Harness) -> None:
    r = await h.client.get("/api/v1/catalog/localities", params={"q": "ma\u0000d"})
    assert r.status_code < 500


async def test_locality_search_is_bounded_and_escaped(h: Harness) -> None:
    ok = await h.client.get("/api/v1/catalog/localities", params={"q": "ma", "limit": 20})
    assert ok.status_code == 200 and 0 < len(ok.json()) <= 20
    assert set(ok.json()[0]) == {"id", "name", "province"}
    bad: list[dict[str, str | int]] = [
        {"q": "ma", "limit": 21},
        {"q": "ma", "limit": 0},
        {"q": "m"},
        {"q": "x" * 61},
    ]
    for params in bad:
        assert (await h.client.get("/api/v1/catalog/localities", params=params)).status_code == 422
    for q in ("%%", "__", "\\\\", "m%", "ma'; DROP TABLE accounts;--", "́́"):
        r = await h.client.get("/api/v1/catalog/localities", params={"q": q})
        assert r.status_code in (200, 422), q
        if r.status_code == 200:
            assert r.json() == [], q  # wildcards are literals, never matches
    assert (await sql("SELECT count(*) FROM accounts")) is not None


async def test_draft_size_limit_is_enforced(ana: Session) -> None:
    big = {"bio": "x" * 40000}
    r = await ana.h.put(
        f"{ME}/onboarding-draft", {"step": "basics", "values": big}, token=ana.token
    )
    assert r.status_code == 422
    assert (await ana.h.get(f"{ME}/onboarding-draft", token=ana.token)).json() == {"draft": None}
    r = await ana.h.put(f"{ME}/onboarding-draft", {"step": "../etc", "values": {}}, token=ana.token)
    assert r.status_code == 422
    r = await ana.h.put(
        f"{ME}/onboarding-draft", {"step": "basics", "values": [1]}, token=ana.token
    )
    assert r.status_code == 422


async def test_oversized_json_body_is_cut_off_early(ana: Session) -> None:
    payload = b'{"step":"basics","values":{"k":"' + b"x" * (3 * 1024 * 1024) + b'"}}'
    r = await ana.h.client.put(
        f"{ME}/onboarding-draft",
        content=payload,
        headers=bearer(ana.token, **{"Content-Type": "application/json"}),
    )
    assert r.status_code == 413


async def test_version_and_revision_are_server_controlled(ana: Session) -> None:
    await seed(ana)
    me = (await ana.h.get(f"{ME}/profile", token=ana.token)).json()
    for bad in (me["version"] + 1, 0, -1, 10**30):
        r = await ana.h.client.patch(
            f"{ME}/profile",
            json={"expectedVersion": bad, "basics": BASICS},
            headers=bearer(ana.token),
        )
        assert r.status_code in (409, 422), (bad, r.status_code)
    r = await ana.h.put(
        f"{ME}/onboarding-draft",
        {"step": "basics", "values": {}, "expectedRevision": 10**30},
        token=ana.token,
    )
    assert r.status_code in (409, 422)
    assert (await ana.h.get(f"{ME}/profile", token=ana.token)).json()["version"] == me["version"]


async def test_preview_cannot_be_used_to_read_others(ana: Session, ben: Session) -> None:
    await seed(ana)
    r = await ben.h.get(f"{ME}/profile/preview", token=ben.token)
    assert r.status_code == 422  # ben has no profile: never ana's
    assert "Zoe" not in r.text


# ---------------------------------------------------------------------------- CORS / Phase 3
async def test_cors_not_weakened(h: Harness) -> None:
    evil = {"Origin": "https://evil.example", "Access-Control-Request-Method": "PUT"}
    for path in (f"{ME}/photos/order", f"{ME}/profile", "/api/v1/media/photos/x/full"):
        r = await h.client.options(path, headers=evil)
        assert "access-control-allow-origin" not in r.headers, path
    pre = await h.client.options(
        f"{ME}/profile",
        headers={
            "Origin": "http://localhost:8081",
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "x-dev-user-id",
        },
    )
    assert "x-dev-user-id" not in pre.headers.get("access-control-allow-headers", "").lower()
    assert pre.headers.get("access-control-allow-origin") != "*"
    r = await h.client.get(f"{ME}/profile", headers={"Origin": "https://evil.example"})
    assert r.status_code == 401
    assert "access-control-allow-origin" not in r.headers


async def test_cookie_only_requests_do_not_authenticate_me_routes(h: Harness) -> None:
    result = await h.ready_user()
    cookie = {"Cookie": "cupii_refresh=" + result["tokens"].get("refreshToken", "x")}
    for path in ("/profile", "/photos", "/onboarding-draft"):
        r = await h.client.get(f"{ME}{path}", headers={**cookie, "X-Cupii-Client": "web"})
        assert r.status_code == 401, path


def _unused(_: httpx.Response) -> None:  # keep httpx import honest for type checkers
    return None
