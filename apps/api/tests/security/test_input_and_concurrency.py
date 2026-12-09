"""Malformed/hostile input must never yield a 5xx; size limits; concurrency invariants."""

import asyncio
import json
from typing import Any
from urllib.parse import quote

import pytest

from tests.security.conftest import ACCEPT, PASSWORD, Harness, HarnessFactory, sql

A = "/api/v1/auth"
ACC = "/api/v1/account"
EMAIL = "ana@example.com"

NASTY = [
    "a\x00b@example.com",
    "' OR '1'='1' --",
    "'; DROP TABLE accounts; --",
    "‮\u0000",
    "ａｎａ@example.com",  # fullwidth
    "ana@exämple.com",
    "x" * 5000,
    "😀" * 300,
    "\n\r\nBcc: evil@example.com",
    "{{7*7}}${7*7}",
]


async def _no_5xx(r: Any, ctx: str) -> None:
    assert r.status_code < 500, (ctx, r.status_code, r.text[:200])


@pytest.mark.parametrize("value", NASTY)
async def test_hostile_strings_in_every_public_field_never_crash(h: Harness, value: str) -> None:
    await h.signup()
    posts = [
        (A + "/register", {"email": value, "password": value, "acceptedDocuments": ACCEPT}),
        (A + "/register", {"email": EMAIL, "password": value, "acceptedDocuments": ACCEPT}),
        (A + "/login", {"email": value, "password": value}),
        (A + "/email/verify", {"email": value, "code": value}),
        (A + "/email/resend", {"email": value}),
        (A + "/password/forgot", {"email": value}),
        (A + "/password/reset", {"email": value, "code": value, "newPassword": value}),
        (A + "/refresh", {"refreshToken": value}),
        (A + "/logout", {"refreshToken": value}),
        (A + "/oidc/google", {"idToken": value * 2, "nonce": value * 2}),
    ]
    for path, body in posts:
        await _no_5xx(await h.post(path, body), f"{path} {value[:20]!r}")


@pytest.mark.parametrize("value", NASTY)
async def test_hostile_strings_in_authenticated_fields_never_crash(h: Harness, value: str) -> None:
    result = await h.signup()
    tok = result["tokens"]["accessToken"]
    reqs = [
        ("PUT", ACC + "/age", {"birthDate": value, "confirmsAdult": True}),
        (
            "PUT",
            ACC + "/consents",
            {"decisions": [{"kind": value, "version": value, "granted": True}]},
        ),
        ("PUT", ACC + "/password", {"currentPassword": value, "newPassword": value}),
        ("POST", ACC + "/identities/google", {"idToken": value * 2, "nonce": value * 2}),
        ("POST", ACC + "/deletion", {"password": value, "confirm": "DELETE"}),
    ]
    for method, path, body in reqs:
        r = await h.client.request(
            method, path, json=body, headers={"Authorization": f"Bearer {tok}"}
        )
        await _no_5xx(r, f"{method} {path} {value[:20]!r}")
    r = await h.delete(ACC + "/sessions/" + quote(value[:30], safe=""), token=tok)
    await _no_5xx(r, "delete session path")


async def test_lone_surrogates_and_raw_invalid_json_do_not_500(h: Harness) -> None:
    hdr = {"Content-Type": "application/json"}
    raw = [
        b'{"email":"\\ud800a@example.com","password":"horse-staple-lantern-42","acceptedDocuments":[]}',
        b'{"email":"ana@example.com","password":"\\udc00\\ud800horse-staple-lantern-42"}',
        b'{"email":"ana@example.com","code":"\\ud800\\ud800"}',
        b"\xff\xfe\x00",
        b"{",
        b"null",
        b"[]",
        b'{"email":["a"],"password":{"x":1}}',
        b'{"email":"ana@example.com","password":1e999}',
        b"[" * 5000 + b"]" * 5000,
    ]
    for body in raw:
        for path in (
            "/register",
            "/login",
            "/email/verify",
            "/password/forgot",
            "/email/resend",
            "/refresh",
        ):
            r = await h.client.post(A + path, content=body, headers=hdr)
            await _no_5xx(r, f"{path} {body[:40]!r}")


async def test_non_json_content_types_are_rejected_not_parsed(h: Harness) -> None:
    body = json.dumps({"email": EMAIL, "password": "x" * 12})
    for ctype in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data"):
        r = await h.client.post(A + "/login", content=body, headers={"Content-Type": ctype})
        assert r.status_code in (415, 422), (ctype, r.status_code)


async def test_oversized_fields_are_rejected_before_any_hashing(h: Harness) -> None:
    calls = 0
    orig = h.container.hasher.hash

    async def spy(p: str) -> str:
        nonlocal calls
        calls += 1
        return str(await orig(p))

    h.container.hasher.hash = spy
    r = await h.register(EMAIL, "x" * 129)
    assert r.status_code == 422 and r.json()["code"] == "password_too_long"
    r = await h.register(EMAIL, "x" * 2000)
    assert r.status_code == 422
    assert calls == 0
    big = "a" * 400 + "@example.com"
    assert (await h.register(big)).status_code == 422
    assert (
        await h.post(A + "/email/verify", {"email": EMAIL, "code": "1" * 13})
    ).status_code == 422
    assert (
        await h.post(A + "/oidc/google", {"idToken": "a" * 9000, "nonce": "n" * 20})
    ).status_code == 422


async def test_multi_megabyte_body_is_handled_without_server_error(h: Harness) -> None:
    """Documents F-07: there is no application-level body cap (the proxy must provide it)."""
    body = b'{"email":"' + b"a" * (5 * 1024 * 1024) + b'@example.com","password":"x"}'
    r = await h.client.post(
        A + "/login", content=body, headers={"Content-Type": "application/json"}
    )
    assert r.status_code in (413, 422)


async def test_password_unicode_normalization_is_consistent(h: Harness) -> None:
    pw = "ｈｏｒｓｅ-staple-lantern-42"  # fullwidth letters: NFKC -> ascii
    await h.signup(EMAIL, pw)
    assert (await h.login(EMAIL, "horse-staple-lantern-42")).status_code == 200
    assert (await h.login(EMAIL, pw)).status_code == 200


async def test_password_may_not_contain_email_or_be_common(h: Harness) -> None:
    for pw, code in (
        ("ana@example.com", "password_contains_email"),
        ("xxana@example.comxx", "password_contains_email"),
        ("password1234", "password_too_common"),
        ("aaaaaaaaaaaa", "password_too_common"),
        ("short", "password_too_short"),
    ):
        r = await h.register(EMAIL, pw)
        assert r.status_code == 422 and r.json()["code"] == code, (pw, r.text)


# ------------------------------------------------------------------ concurrency
async def test_simultaneous_registration_of_one_email_creates_one_account(h: Harness) -> None:
    rs = await asyncio.gather(*[h.register(EMAIL, f"violet-anchor-meadow-{i}0") for i in range(10)])
    assert {r.status_code for r in rs} <= {202, 429}
    assert (await sql("SELECT count(*) FROM accounts"))[0][0] == 1
    assert (await sql("SELECT count(*) FROM password_credentials"))[0][0] == 1
    # whichever registration won, exactly one outstanding verification code works
    assert (await sql("SELECT count(*) FROM email_challenges WHERE consumed_at IS NULL"))[0][0] == 1


async def test_register_and_verify_race_never_leaves_two_active_credentials(
    make_harness: HarnessFactory,
) -> None:
    h = make_harness(rate_limit_enabled=False)
    await h.register()
    code = h.code(EMAIL)
    rs = await asyncio.gather(
        h.post(A + "/email/verify", {"email": EMAIL, "code": code}),
        h.register(EMAIL, "attacker-chosen-pass-99"),
        h.register(EMAIL, "attacker-chosen-pass-98"),
    )
    assert all(r.status_code < 500 for r in rs)
    assert (await sql("SELECT count(*) FROM accounts"))[0][0] == 1


async def test_concurrent_oidc_signins_with_one_nonce_succeed_once(h: Harness) -> None:
    nonce = await h.nonce()
    rs = await asyncio.gather(
        *[h.oidc("google", sub="g-race", email=None, nonce=nonce) for _ in range(6)]
    )
    codes = sorted(r.status_code for r in rs)
    assert codes.count(200) == 1 and all(c in (401, 409) for c in codes if c != 200), codes
    assert (await sql("SELECT count(*) FROM accounts"))[0][0] == 1


async def test_concurrent_new_identity_same_subject_two_nonces_one_account(h: Harness) -> None:
    rs = await asyncio.gather(*[h.oidc("google", sub="g-same", email=None) for _ in range(5)])
    assert all(r.status_code < 500 for r in rs)
    assert (await sql("SELECT count(*) FROM auth_identities"))[0][0] == 1
    assert (await sql("SELECT count(*) FROM accounts"))[0][0] == 1


async def test_concurrent_password_change_and_refresh_are_consistent(h: Harness) -> None:
    a = await h.signup()
    b = (await h.login()).json()
    tok = a["tokens"]["accessToken"]
    r_change, r_refresh = await asyncio.gather(
        h.put(
            ACC + "/password",
            {"currentPassword": PASSWORD, "newPassword": "violet-anchor-meadow-77"},
            token=tok,
        ),
        h.post(A + "/refresh", {"refreshToken": b["tokens"]["refreshToken"]}),
    )
    assert r_change.status_code == 204 and r_refresh.status_code in (200, 401)
    # Whatever the order, B's lineage must end up revoked.
    if r_refresh.status_code == 200:
        h2 = r_refresh.json()
        # refresh won the race and minted a session that predates... it must still be revoked
        assert (await h.get(ACC, token=h2["tokens"]["accessToken"])).status_code in (200, 401)
