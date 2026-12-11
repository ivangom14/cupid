"""Refresh-token theft/reuse/races, revocation propagation, JWT forgery and web CSRF."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
import pytest

from cupid_api.core.config import DEV_AUTH_TOKEN_SECRET
from tests.security.conftest import ORIGIN, PASSWORD, WEB, Harness, HarnessFactory, sql

REFRESH = "/api/v1/auth/refresh"
ACCOUNT = "/api/v1/account"
EMAIL = "ana@example.com"


def _rt(result: dict[str, Any]) -> str:
    return str(result["tokens"]["refreshToken"])


def _at(result: dict[str, Any]) -> str:
    return str(result["tokens"]["accessToken"])


async def _refresh(h: Harness, token: str) -> Any:
    return await h.post(REFRESH, {"refreshToken": token})


# --------------------------------------------------------------------- rotation / reuse
async def test_rotation_grace_then_reuse_revokes_whole_session(h: Harness) -> None:
    first = await h.signup()
    r1 = await _refresh(h, _rt(first))
    assert r1.status_code == 200
    second = r1.json()
    # Inside the 15 s grace the old token only yields a retryable 409 and kills nothing.
    r_grace = await _refresh(h, _rt(first))
    assert r_grace.status_code == 409 and r_grace.json()["code"] == "refresh_conflict"
    assert (await h.get(ACCOUNT, token=_at(second))).status_code == 200
    # After the grace, presenting the stolen old token is reuse: whole session revoked.
    h.clock.advance(seconds=16)
    r_reuse = await _refresh(h, _rt(first))
    assert r_reuse.status_code == 401 and r_reuse.json()["code"] == "session_revoked"
    assert (await _refresh(h, _rt(second))).status_code == 401  # legit successor is dead too
    assert (await h.get(ACCOUNT, token=_at(second))).status_code == 401  # DB-enforced revocation
    events = await sql(
        "SELECT event_type FROM security_events WHERE event_type='refresh_reuse_detected'"
    )
    assert len(events) == 1


async def test_reuse_does_not_touch_other_sessions_of_the_account(h: Harness) -> None:
    a = await h.signup()
    b = (await h.login()).json()
    r1 = await _refresh(h, _rt(a))
    assert r1.status_code == 200
    h.clock.advance(seconds=20)
    assert (await _refresh(h, _rt(a))).status_code == 401
    assert (await h.get(ACCOUNT, token=_at(b))).status_code == 200


async def test_concurrent_refresh_exactly_one_wins(h: Harness) -> None:
    first = await h.signup()
    rs = await asyncio.gather(*[_refresh(h, _rt(first)) for _ in range(6)])
    codes = sorted(r.status_code for r in rs)
    assert codes == [200] + [409] * 5, codes
    winner = next(r for r in rs if r.status_code == 200).json()
    assert (await _refresh(h, _rt(winner))).status_code == 200
    assert len(await sql("SELECT 1 FROM auth_refresh_tokens WHERE used_at IS NULL")) == 1


async def test_refresh_token_unknown_garbage_and_oversized(h: Harness) -> None:
    for token in ("x", "A" * 43, "\x00", "%00" * 10, "' OR 1=1 --"):
        r = await _refresh(h, token)
        assert r.status_code == 401 and r.json()["code"] == "invalid_refresh_token", token
    assert (await _refresh(h, "A" * 600)).status_code == 422
    assert (await h.post(REFRESH)).status_code == 401  # no token at all


async def test_tokens_and_codes_are_stored_hashed(h: Harness) -> None:
    result = await h.signup()
    stored = await sql("SELECT token_hash FROM auth_refresh_tokens")
    assert all(_rt(result).encode() not in bytes(row[0]) for row in stored)
    code = h.code(EMAIL)
    digests = await sql("SELECT code_hash FROM email_challenges")
    assert all(code.encode() not in bytes(row[0]) for row in digests)


# --------------------------------------------------------------------- revocation propagation
async def test_logout_kills_refresh_and_access(h: Harness) -> None:
    r = await h.signup()
    out = await h.post("/api/v1/auth/logout", {"refreshToken": _rt(r)}, token=_at(r))
    assert out.status_code == 204
    assert (await _refresh(h, _rt(r))).status_code == 401
    assert (await h.get(ACCOUNT, token=_at(r))).json()["code"] == "session_revoked"
    again = await h.post("/api/v1/auth/logout", {"refreshToken": _rt(r)})
    assert again.status_code == 204  # idempotent, no oracle


async def test_logout_with_foreign_or_garbage_credentials_is_a_noop(h: Harness) -> None:
    a = await h.signup("a@example.com")
    b = await h.signup("b@example.com")
    out = await h.post("/api/v1/auth/logout", {"refreshToken": "junk" * 8}, token="not.a.jwt")
    assert out.status_code == 204
    assert (await h.get(ACCOUNT, token=_at(a))).status_code == 200
    assert (await h.get(ACCOUNT, token=_at(b))).status_code == 200


async def test_password_reset_revokes_every_session_and_refresh_tokens(h: Harness) -> None:
    a = await h.signup()
    b = (await h.login()).json()
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    code = h.code(EMAIL, kind="reset")
    r = await h.post(
        "/api/v1/auth/password/reset",
        {"email": EMAIL, "code": code, "newPassword": "violet-anchor-meadow-77"},
    )
    assert r.status_code == 204
    for res in (a, b):
        assert (await _refresh(h, _rt(res))).status_code == 401
        assert (await h.get(ACCOUNT, token=_at(res))).status_code == 401
    assert (await h.login(EMAIL, PASSWORD)).status_code == 401  # old password dead


async def test_reset_code_is_single_use(h: Harness) -> None:
    await h.signup()
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    code = h.code(EMAIL, kind="reset")
    body = {"email": EMAIL, "code": code, "newPassword": "violet-anchor-meadow-77"}
    assert (await h.post("/api/v1/auth/password/reset", body)).status_code == 204
    body["newPassword"] = "attacker-chosen-pass-99"
    again = await h.post("/api/v1/auth/password/reset", body)
    assert again.status_code == 400 and again.json()["code"] == "invalid_or_expired_code"


async def test_verification_code_cannot_reset_password_and_vice_versa(h: Harness) -> None:
    await h.signup()
    await h.post("/api/v1/auth/email/resend", {"email": EMAIL})  # no-op: verified
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    reset_code = h.code(EMAIL, kind="reset")
    r = await h.post("/api/v1/auth/email/verify", {"email": EMAIL, "code": reset_code})
    assert r.status_code == 400
    await h.register("c@example.com")
    verify_code = h.code("c@example.com")
    r = await h.post(
        "/api/v1/auth/password/reset",
        {"email": "c@example.com", "code": verify_code, "newPassword": "violet-anchor-meadow-77"},
    )
    assert r.status_code == 400


async def test_change_password_revokes_other_sessions_only(h: Harness) -> None:
    a = await h.signup()
    b = (await h.login()).json()
    r = await h.put(
        f"{ACCOUNT}/password",
        {"currentPassword": PASSWORD, "newPassword": "violet-anchor-meadow-77"},
        token=_at(a),
    )
    assert r.status_code == 204
    assert (await h.get(ACCOUNT, token=_at(a))).status_code == 200
    assert (await h.get(ACCOUNT, token=_at(b))).status_code == 401
    assert (await _refresh(h, _rt(b))).status_code == 401


async def test_stolen_access_token_cannot_change_password_without_current(h: Harness) -> None:
    a = await h.signup()
    r = await h.put(
        f"{ACCOUNT}/password",
        {"currentPassword": "guess-number-one-1", "newPassword": "violet-anchor-meadow-77"},
        token=_at(a),
    )
    assert r.status_code == 401 and r.json()["code"] == "invalid_credentials"


async def test_deleted_account_tokens_are_dead_and_email_is_reusable(h: Harness) -> None:
    a = await h.signup()
    r = await h.post(
        f"{ACCOUNT}/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=_at(a)
    )
    assert r.status_code == 202
    assert (await h.get(ACCOUNT, token=_at(a))).status_code == 401
    assert (await _refresh(h, _rt(a))).status_code == 401
    assert (await h.login()).status_code == 401
    # Re-register the same email: a brand new account; the old tokens must not alias to it.
    new = await h.signup()
    assert new["account"]["id"] != a["account"]["id"]
    assert (await h.get(ACCOUNT, token=_at(a))).status_code == 401
    rows = await sql("SELECT email, birth_date, status FROM accounts WHERE status='deleted'")
    assert rows == [(None, None, "deleted")]
    assert (
        await sql("SELECT 1 FROM password_credentials WHERE account_id=:i", i=a["account"]["id"])
        == []
    )


async def test_disabled_account_blocks_access_refresh_and_login(h: Harness) -> None:
    a = await h.signup()
    await sql("UPDATE accounts SET status='disabled', disabled_at=now()")
    assert (await h.get(ACCOUNT, token=_at(a))).status_code == 401
    r = await _refresh(h, _rt(a))
    assert r.status_code == 403 and r.json()["code"] == "account_disabled"
    assert (await _refresh(h, _rt(a))).status_code in (401, 403)  # sessions were revoked
    assert (await h.login(EMAIL, "wrong-password-value-1")).json()["code"] == "invalid_credentials"
    assert (await h.login()).json()["code"] == "account_disabled"


async def test_session_expiry_absolute_and_idle(h: Harness) -> None:
    a = await h.signup()
    h.clock.advance(days=31)
    r = await _refresh(h, _rt(a))
    assert r.status_code == 401 and r.json()["code"] == "session_expired"
    b = (await h.login()).json()
    for _ in range(4):  # keep it alive 4 x 29 days -> passes the 90 day absolute limit
        h.clock.advance(days=29)
        r = await _refresh(h, _rt(b))
        if r.status_code != 200:
            break
        b = r.json()
    assert r.status_code == 401 and r.json()["code"] == "session_expired"
    assert (await h.get(ACCOUNT, token=_at(b))).status_code == 401


async def test_access_token_expires(h: Harness) -> None:
    a = await h.signup()
    h.clock.advance(seconds=601)
    r = await h.get(ACCOUNT, token=_at(a))
    assert r.status_code == 401 and r.json()["code"] == "token_expired"


# --------------------------------------------------------------------- JWT forgery
def _claims(h: Harness, a: dict[str, Any], **over: Any) -> dict[str, Any]:
    now = int(h.clock.now().timestamp())
    sid = jwt.decode(_at(a), options={"verify_signature": False})["sid"]
    base: dict[str, Any] = {
        "iss": "cupii",
        "aud": "cupii-app",
        "sub": a["account"]["id"],
        "sid": sid,
        "iat": now,
        "exp": now + 600,
    }
    base.update(over)
    return base


def _secret(h: Harness) -> bytes:
    return bytes(h.container.settings.auth_token_secret.get_secret_value().encode())


async def test_control_valid_forged_with_real_secret_is_accepted(h: Harness) -> None:
    """Sanity: the helper really produces tokens the server accepts (so the negatives mean it)."""
    a = await h.signup()
    token = jwt.encode(_claims(h, a), _secret(h), algorithm="HS256")
    assert (await h.get(ACCOUNT, token=token)).status_code == 200


@pytest.mark.parametrize(
    "case",
    [
        "alg_none",
        "hs512",
        "wrong_secret",
        "aud_wrong",
        "iss_wrong",
        "aud_missing",
        "sid_missing",
        "expired",
        "sub_not_uuid",
        "sid_not_uuid",
        "sid_unknown",
        "dev_secret_unknown_sid",
        "rs256_header_with_hmac_body",
    ],
)
async def test_forged_access_tokens_are_rejected(h: Harness, case: str) -> None:
    a = await h.signup()
    claims = _claims(h, a)
    secret: Any = _secret(h)
    alg = "HS256"
    match case:
        case "alg_none":
            token = jwt.encode(claims, "", algorithm="none")
        case "rs256_header_with_hmac_body":
            token = jwt.encode(claims, secret, algorithm="HS256")
            _head, body, sig = token.split(".")
            import base64

            bad = base64.urlsafe_b64encode(b'{"alg":"RS256","typ":"JWT"}').rstrip(b"=").decode()
            token = f"{bad}.{body}.{sig}"
        case _:
            if case == "hs512":
                alg = "HS512"
            if case == "wrong_secret":
                secret = b"x" * 40
            if case == "aud_wrong":
                claims["aud"] = "other"
            if case == "iss_wrong":
                claims["iss"] = "evil"
            if case == "aud_missing":
                del claims["aud"]
            if case == "sid_missing":
                del claims["sid"]
            if case == "expired":
                claims["exp"] = claims["iat"] - 1
            if case == "sub_not_uuid":
                claims["sub"] = "1 OR 1=1"
            if case == "sid_not_uuid":
                claims["sid"] = "../../etc"
            if case == "sid_unknown":
                claims["sid"] = str(uuid4())
            if case == "dev_secret_unknown_sid":
                secret = DEV_AUTH_TOKEN_SECRET.encode()
                claims["sid"] = str(uuid4())
            token = jwt.encode(claims, secret, algorithm=alg)
    r = await h.get(ACCOUNT, token=token)
    assert r.status_code == 401, (case, r.text)


async def test_session_of_another_account_in_sid_is_rejected(h: Harness) -> None:
    a = await h.signup("a@example.com")
    b = await h.signup("b@example.com")
    sid_b = jwt.decode(_at(b), options={"verify_signature": False})["sid"]
    token = jwt.encode(_claims(h, a, sid=sid_b), _secret(h), algorithm="HS256")
    assert (await h.get(ACCOUNT, token=token)).status_code == 401
    token = jwt.encode(_claims(h, a, sub=b["account"]["id"]), _secret(h), algorithm="HS256")
    assert (await h.get(ACCOUNT, token=token)).status_code == 401


async def test_token_only_accepted_in_bearer_header(h: Harness) -> None:
    a = await h.signup()
    assert (await h.get(f"{ACCOUNT}?access_token={_at(a)}")).status_code == 401
    r = await h.client.get(ACCOUNT, headers={"Authorization": f"Basic {_at(a)}"})
    assert r.status_code == 401
    r = await h.client.get(ACCOUNT, headers={"Authorization": "Bearer "})
    assert r.status_code == 401
    r = await h.client.get(ACCOUNT, headers={"Cookie": f"cupii_rt={_rt(a)}; access={_at(a)}"})
    assert r.status_code == 401


async def test_tokens_are_not_interchangeable_between_secrets(make_harness: HarnessFactory) -> None:
    from pydantic import SecretStr

    h1 = make_harness(auth_token_secret=SecretStr("A" * 40))
    h2 = make_harness(auth_token_secret=SecretStr("B" * 40))
    a = await h1.signup()
    assert (await h2.get(ACCOUNT, token=_at(a))).status_code == 401


# --------------------------------------------------------------------- web CSRF / CORS
async def _web_session(h: Harness) -> str:
    await h.signup()
    h.client.cookies.clear()
    r = await h.login(headers=WEB)
    assert r.status_code == 200
    return str(r.cookies.get("cupii_rt") or r.headers["set-cookie"].split(";")[0].split("=", 1)[1])


@pytest.mark.parametrize(
    "headers",
    [
        {},  # cookie only: a plain cross-site form post
        {"X-Cupii-Client": "web"},  # header but no Origin
        {"Origin": ORIGIN},  # Origin but not marked web
        {"X-Cupii-Client": "web", "Origin": "https://evil.example"},
        {"X-Cupii-Client": "web", "Origin": "null"},
        {"X-Cupii-Client": "web", "Origin": ORIGIN + "/"},
        {"X-Cupii-Client": "web", "Origin": ORIGIN.replace("http", "https")},
        {"X-Cupii-Client": "web", "Origin": "http://localhost:8081.evil.example"},
        {"X-Cupii-Client": "native", "Origin": ORIGIN},
    ],
)
async def test_cookie_refresh_requires_custom_header_and_allowed_origin(
    h: Harness, headers: dict[str, str]
) -> None:
    cookie = await _web_session(h)
    for path in (REFRESH, "/api/v1/auth/logout"):
        r = await h.client.post(path, headers={**headers, "Cookie": f"cupii_rt={cookie}"})
        assert r.status_code == 403 and r.json()["code"] == "csrf_check_failed", (path, headers)
    # the rejected attempts must not have consumed or revoked anything
    ok = await h.client.post(REFRESH, headers={**WEB, "Cookie": f"cupii_rt={cookie}"})
    assert ok.status_code == 200


async def test_cookie_refresh_allowed_with_header_and_origin_and_rotates_cookie(h: Harness) -> None:
    cookie = await _web_session(h)
    r = await h.client.post(REFRESH, headers={**WEB, "Cookie": f"cupii_rt={cookie}"})
    assert r.status_code == 200 and r.json()["tokens"]["refreshToken"] is None
    new_cookie = r.headers["set-cookie"].split(";")[0].split("=", 1)[1]
    assert new_cookie != cookie and "httponly" in r.headers["set-cookie"].lower()


async def test_invalid_cookie_is_cleared_on_401(h: Harness) -> None:
    r = await h.client.post(REFRESH, headers={**WEB, "Cookie": "cupii_rt=bogus"})
    assert r.status_code == 401
    assert "cupii_rt=" in r.headers["set-cookie"] and "max-age=0" in r.headers["set-cookie"].lower()


async def test_cors_only_for_allowed_origins_with_credentials(h: Harness) -> None:
    ok = await h.client.options(
        REFRESH,
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-cupii-client,content-type",
        },
    )
    assert ok.headers["access-control-allow-origin"] == ORIGIN
    assert ok.headers["access-control-allow-credentials"] == "true"
    for evil in ("https://evil.example", "null", ORIGIN + ".evil.example"):
        bad = await h.client.options(
            REFRESH,
            headers={
                "Origin": evil,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "x-cupii-client",
            },
        )
        assert "access-control-allow-origin" not in bad.headers, evil
        r = await h.client.post(REFRESH, headers={"Origin": evil})
        assert "access-control-allow-origin" not in r.headers
    assert "x-dev-user-id" not in ok.headers["access-control-allow-headers"].lower()


async def test_cookie_attributes_strict_httponly_path(make_harness: HarnessFactory) -> None:
    h = make_harness(auth_cookie_secure=True)
    await h.signup()
    r = await h.login(headers=WEB)
    header = r.headers["set-cookie"].lower()
    for needle in ("httponly", "samesite=strict", "path=/api/v1/auth", "secure"):
        assert needle in header
    assert "domain=" not in header


async def test_auth_responses_are_not_cacheable(h: Harness) -> None:
    r = await h.signup()
    login = await h.login()
    assert login.headers["cache-control"] == "no-store"
    assert (await h.get(ACCOUNT, token=_at(r))).headers["cache-control"] == "no-store"


# --------------------------------------------------------------------- pre-hijacking
async def test_pre_hijack_login_without_verified_email_issues_no_session(h: Harness) -> None:
    victim = "victim@example.com"
    await h.register(victim, "attacker-chosen-pass-99")  # attacker pre-registers the victim's email
    r = await h.login(victim, "attacker-chosen-pass-99")
    assert r.status_code == 403
    assert r.json()["code"] == "email_not_verified"
    assert "tokens" not in r.json()
    # A wrong password stays the generic 401 (no oracle on the pending state).
    bad = await h.login(victim, "not-the-password-123")
    assert bad.status_code == 401 and bad.json()["code"] == "invalid_credentials"


async def test_pre_hijack_owner_code_with_wrong_password_does_not_hand_over_account(
    h: Harness,
) -> None:
    victim = "victim@example.com"
    await h.register(victim, "attacker-chosen-pass-99")
    code = h.code(victim)  # the owner receives it in their mailbox
    # The owner types the code but does not know the attacker's password: no session, attempt spent.
    v = await h.post(
        "/api/v1/auth/email/verify", {"email": victim, "code": code, "password": PASSWORD}
    )
    assert v.status_code == 400 and v.json()["code"] == "invalid_or_expired_code"
    # The owner re-registers with their own password: the attacker's password dies.
    await h.register(victim, PASSWORD)
    ok = await h.post(
        "/api/v1/auth/email/verify",
        {"email": victim, "code": h.code(victim), "password": PASSWORD},
    )
    assert ok.status_code == 200
    assert (await h.login(victim, "attacker-chosen-pass-99")).status_code == 401


async def test_attacker_cannot_use_owner_code_without_the_mailbox(h: Harness) -> None:
    victim = "victim@example.com"
    await h.register(victim, "attacker-chosen-pass-99")
    v = await h.post(
        "/api/v1/auth/email/verify",
        {"email": victim, "code": "000000", "password": "attacker-chosen-pass-99"},
    )
    assert v.status_code == 400


async def test_verification_revokes_every_earlier_session(h: Harness) -> None:
    victim = "victim@example.com"
    await h.register(victim, PASSWORD)
    # Defence in depth: even a session that somehow existed before verification is revoked.
    await sql(
        "INSERT INTO auth_sessions (id, account_id, client_type, absolute_expires_at) "
        "SELECT gen_random_uuid(), id, 'native', now() + interval '1 day' FROM accounts"
    )
    ok = await h.post(
        "/api/v1/auth/email/verify",
        {"email": victim, "code": h.code(victim), "password": PASSWORD},
    )
    assert ok.status_code == 200
    rows = await sql("SELECT revoked_at IS NOT NULL, revoked_reason FROM auth_sessions ORDER BY 1")
    assert rows == [(False, None), (True, "email_verified")]


async def test_owner_registering_after_pre_registration_takes_over(h: Harness) -> None:
    victim = "victim@example.com"
    await h.register(victim, "attacker-chosen-pass-99")
    await h.register(victim, PASSWORD)  # the owner signs up properly
    assert (await h.login(victim, "attacker-chosen-pass-99")).status_code == 401
    assert (await h.login(victim, PASSWORD)).status_code == 403  # until the code is entered
    ok = await h.post(
        "/api/v1/auth/email/verify",
        {"email": victim, "code": h.code(victim), "password": PASSWORD},
    )
    assert ok.status_code == 200
    assert (await h.login(victim, PASSWORD)).status_code == 200


async def test_clock_helper_import_sanity() -> None:
    assert datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=1)
