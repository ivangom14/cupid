import asyncio
from typing import Any

import jwt
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.core.config import DEV_AUTH_TOKEN_SECRET
from tests.identity.conftest import PASSWORD, TEST_DB, Harness, HarnessFactory

REFRESH = "/api/v1/auth/refresh"
ACCOUNT = "/api/v1/account"


async def _sql(query: str) -> list[tuple[Any, ...]]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(query))
        rows = [tuple(r) for r in result.all()] if result.returns_rows else []
    await engine.dispose()
    return rows


async def _refresh(h: Harness, token: str | None) -> Any:
    return await h.post(REFRESH, {"refreshToken": token})


# ---------------------------------------------------------------- access token
async def test_access_token_claims_and_ttl(h: Harness) -> None:
    result = await h.signup()
    token = result["tokens"]["accessToken"]
    claims = jwt.decode(
        token,
        DEV_AUTH_TOKEN_SECRET,
        algorithms=["HS256"],
        audience="cupii-app",
        options={"verify_exp": False, "verify_iat": False},
    )
    assert claims["iss"] == "cupii"
    assert claims["aud"] == "cupii-app"
    assert claims["sub"] == result["account"]["id"]
    assert claims["exp"] - claims["iat"] == 600
    assert "sid" in claims
    assert "email" not in claims  # no PII in the token


async def test_account_requires_a_valid_bearer(h: Harness) -> None:
    for headers in (
        {},
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer junk"},
    ):
        r = await h.get(ACCOUNT, headers=headers)
        assert r.status_code == 401
        assert r.json()["code"] == "not_authenticated"
        assert r.headers["www-authenticate"] == "Bearer"


async def test_access_token_expires_after_ten_minutes(h: Harness) -> None:
    token = (await h.signup())["tokens"]["accessToken"]
    h.clock.advance(minutes=9, seconds=59)
    assert (await h.get(ACCOUNT, token=token)).status_code == 200
    h.clock.advance(seconds=2)
    r = await h.get(ACCOUNT, token=token)
    assert r.status_code == 401
    assert r.json()["code"] == "token_expired"


async def test_tampered_foreign_and_alg_none_tokens_are_rejected(h: Harness) -> None:
    result = await h.signup()
    token = result["tokens"]["accessToken"]
    claims = jwt.decode(token, options={"verify_signature": False})
    forged = [
        jwt.encode(claims, "x" * 40, algorithm="HS256"),  # wrong secret
        jwt.encode({**claims, "aud": "other"}, DEV_AUTH_TOKEN_SECRET, algorithm="HS256"),
        jwt.encode({**claims, "iss": "evil"}, DEV_AUTH_TOKEN_SECRET, algorithm="HS256"),
        jwt.encode(
            {k: v for k, v in claims.items() if k != "sid"},
            DEV_AUTH_TOKEN_SECRET,
            algorithm="HS256",
        ),
        jwt.encode(claims, None, algorithm="none"),  # type: ignore[arg-type]
        token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB"),
        jwt.encode({**claims, "sid": "not-a-uuid"}, DEV_AUTH_TOKEN_SECRET, algorithm="HS256"),
        jwt.encode(
            {**claims, "sub": "00000000-0000-0000-0000-000000000000"},
            DEV_AUTH_TOKEN_SECRET,
            algorithm="HS256",
        ),
    ]
    for bad in forged:
        r = await h.get(ACCOUNT, token=bad)
        assert r.status_code == 401, bad
        assert r.json()["code"] in ("not_authenticated", "session_revoked")


async def test_token_for_deleted_session_is_rejected_immediately(h: Harness) -> None:
    token = (await h.signup())["tokens"]["accessToken"]
    await _sql("DELETE FROM auth_sessions")
    assert (await h.get(ACCOUNT, token=token)).status_code == 401


# ---------------------------------------------------------------- refresh
async def test_refresh_rotates_and_returns_new_tokens(h: Harness) -> None:
    first = (await h.signup())["tokens"]
    h.clock.advance(minutes=11)
    r = await _refresh(h, first["refreshToken"])
    assert r.status_code == 200
    second = r.json()["tokens"]
    assert second["refreshToken"] != first["refreshToken"]
    assert second["accessToken"] != first["accessToken"]
    assert (await h.get(ACCOUNT, token=second["accessToken"])).status_code == 200


async def test_refresh_token_is_256_bits_and_stored_only_as_sha256(h: Harness) -> None:
    first = (await h.signup())["tokens"]["refreshToken"]
    assert len(first) >= 43
    rows = await _sql("SELECT token_hash FROM auth_refresh_tokens")
    assert len(bytes(rows[0][0])) == 32
    assert first.encode() not in bytes(rows[0][0])
    assert (
        await _sql(
            f"SELECT count(*) FROM auth_refresh_tokens WHERE token_hash = '\\x{first.encode().hex()}'"
        )
    )[0][0] == 0


async def test_refresh_unknown_and_missing_token_401(h: Harness) -> None:
    for token in (None, "", "nonsense", "a" * 43):
        r = await _refresh(h, token)
        assert r.status_code == 401
        assert r.json()["code"] == "invalid_refresh_token"


async def test_reuse_after_grace_revokes_the_whole_session(h: Harness) -> None:
    t1 = (await h.signup())["tokens"]
    h.clock.advance(minutes=1)
    t2 = (await _refresh(h, t1["refreshToken"])).json()["tokens"]
    h.clock.advance(seconds=16)  # past the 15 s grace
    stolen = await _refresh(h, t1["refreshToken"])
    assert stolen.status_code == 401
    assert stolen.json()["code"] == "session_revoked"
    # The legitimate (newer) token and its access token die with the session.
    assert (await _refresh(h, t2["refreshToken"])).json()["code"] == "session_revoked"
    r = await h.get(ACCOUNT, token=t2["accessToken"])
    assert r.status_code == 401
    assert r.json()["code"] == "session_revoked"
    events = await _sql(
        "SELECT event_type FROM security_events WHERE event_type='refresh_reuse_detected'"
    )
    assert len(events) == 1


async def test_reuse_within_grace_is_409_and_does_not_revoke(h: Harness) -> None:
    t1 = (await h.signup())["tokens"]
    t2 = (await _refresh(h, t1["refreshToken"])).json()["tokens"]
    h.clock.advance(seconds=5)
    dup = await _refresh(h, t1["refreshToken"])
    assert dup.status_code == 409
    assert dup.json()["code"] == "refresh_conflict"
    # The newer token still works.
    assert (await _refresh(h, t2["refreshToken"])).status_code == 200


async def test_grace_boundary(h: Harness) -> None:
    t1 = (await h.signup())["tokens"]
    await _refresh(h, t1["refreshToken"])
    h.clock.advance(seconds=15)
    assert (await _refresh(h, t1["refreshToken"])).status_code == 409
    h.clock.advance(seconds=1)
    assert (await _refresh(h, t1["refreshToken"])).status_code == 401


async def test_concurrent_refresh_one_wins_others_conflict(make_harness: HarnessFactory) -> None:
    h = make_harness(rate_limit_enabled=False)
    t1 = (await h.signup())["tokens"]
    results = await asyncio.gather(*[_refresh(h, t1["refreshToken"]) for _ in range(6)])
    codes = sorted(r.status_code for r in results)
    assert codes == [200, 409, 409, 409, 409, 409]
    live = await _sql("SELECT count(*) FROM auth_refresh_tokens WHERE used_at IS NULL")
    assert live[0][0] == 1
    assert (await _sql("SELECT count(*) FROM auth_sessions WHERE revoked_at IS NOT NULL"))[0][
        0
    ] == 0


async def test_idle_expiry_after_30_days(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    h.clock.advance(days=30, seconds=1)
    r = await _refresh(h, t["refreshToken"])
    assert r.status_code == 401
    assert r.json()["code"] == "session_expired"


async def test_activity_extends_idle_but_not_beyond_90_days(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    token = t["refreshToken"]
    for _ in range(4):  # 4 x 25 days of activity = 100 days of wall time
        h.clock.advance(days=25)
        r = await _refresh(h, token)
        if r.status_code != 200:
            break
        token = r.json()["tokens"]["refreshToken"]
    else:
        raise AssertionError("absolute expiry not enforced")
    assert r.status_code == 401
    assert r.json()["code"] == "session_expired"


async def test_absolute_expiry_caps_the_refresh_token_lifetime(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    token = t["refreshToken"]
    for _ in range(3):  # reach day 75
        h.clock.advance(days=25)
        token = (await _refresh(h, token)).json()["tokens"]["refreshToken"]
    h.clock.advance(days=14)  # day 89
    r = await _refresh(h, token)
    assert r.status_code == 200
    # expires_at is capped at day 90, not day 89 + 30.
    expires = r.json()["tokens"]["refreshTokenExpiresAt"]
    assert expires == "2027-03-09T12:00:00Z"


async def test_refresh_of_disabled_account_403_and_revokes(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    await _sql("UPDATE accounts SET status='disabled', disabled_at=now()")
    r = await _refresh(h, t["refreshToken"])
    assert r.status_code == 403
    assert r.json()["code"] == "account_disabled"
    assert (await h.get(ACCOUNT, token=t["accessToken"])).status_code == 401


async def test_old_access_token_dies_when_account_disabled_while_session_alive(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    await _sql("UPDATE accounts SET status='disabled', disabled_at=now()")
    r = await h.get(ACCOUNT, token=t["accessToken"])
    assert r.status_code == 401


# ---------------------------------------------------------------- logout
async def test_logout_with_refresh_token_revokes_and_is_idempotent(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    r = await h.post("/api/v1/auth/logout", {"refreshToken": t["refreshToken"]})
    assert r.status_code == 204
    again = await h.post("/api/v1/auth/logout", {"refreshToken": t["refreshToken"]})
    assert again.status_code == 204
    assert (await h.get(ACCOUNT, token=t["accessToken"])).json()["code"] == "session_revoked"
    assert (await _refresh(h, t["refreshToken"])).json()["code"] == "session_revoked"


async def test_logout_with_bearer_only_and_with_nothing(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    assert (await h.post("/api/v1/auth/logout", None, token=t["accessToken"])).status_code == 204
    assert (await h.get(ACCOUNT, token=t["accessToken"])).status_code == 401
    assert (await h.post("/api/v1/auth/logout", None)).status_code == 204
    assert (await h.post("/api/v1/auth/logout", None, token="garbage")).status_code == 204
    assert (await h.post("/api/v1/auth/logout", {"refreshToken": "zzz"})).status_code == 204


async def test_logout_cannot_revoke_someone_elses_session_without_their_token(h: Harness) -> None:
    a = (await h.signup("a@example.com"))["tokens"]
    b = (await h.signup("b@example.com"))["tokens"]
    await h.post("/api/v1/auth/logout", None, token=b["accessToken"])
    assert (await h.get(ACCOUNT, token=a["accessToken"])).status_code == 200


# ---------------------------------------------------------------- session management
async def test_list_sessions_marks_current(h: Harness) -> None:
    first = (await h.signup())["tokens"]
    second = (await h.login()).json()["tokens"]
    r = await h.get(f"{ACCOUNT}/sessions", token=second["accessToken"])
    sessions = r.json()["sessions"]
    assert len(sessions) == 2
    assert sum(1 for s in sessions if s["current"]) == 1
    assert {s["clientType"] for s in sessions} == {"native"}
    assert all(s["deviceLabel"] for s in sessions)
    assert first["accessToken"]


async def test_revoke_one_session(h: Harness) -> None:
    a = (await h.signup())["tokens"]
    b = (await h.login()).json()["tokens"]
    sessions = (await h.get(f"{ACCOUNT}/sessions", token=a["accessToken"])).json()["sessions"]
    other = next(s for s in sessions if not s["current"])
    r = await h.delete(f"{ACCOUNT}/sessions/{other['id']}", token=a["accessToken"])
    assert r.status_code == 204
    assert (await h.get(ACCOUNT, token=b["accessToken"])).status_code == 401
    assert (await h.get(ACCOUNT, token=a["accessToken"])).status_code == 200
    again = await h.delete(f"{ACCOUNT}/sessions/{other['id']}", token=a["accessToken"])
    assert again.status_code == 404


async def test_cannot_revoke_or_list_another_accounts_sessions(h: Harness) -> None:
    a = (await h.signup("a@example.com"))["tokens"]
    b = (await h.signup("b@example.com"))["tokens"]
    victim_sessions = (await h.get(f"{ACCOUNT}/sessions", token=b["accessToken"])).json()[
        "sessions"
    ]
    victim_id = victim_sessions[0]["id"]
    r = await h.delete(f"{ACCOUNT}/sessions/{victim_id}", token=a["accessToken"])
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"
    missing = await h.delete(
        f"{ACCOUNT}/sessions/00000000-0000-4000-8000-000000000000", token=a["accessToken"]
    )
    assert missing.status_code == 404
    assert (await h.get(ACCOUNT, token=b["accessToken"])).status_code == 200
    mine = (await h.get(f"{ACCOUNT}/sessions", token=a["accessToken"])).json()["sessions"]
    assert victim_id not in {s["id"] for s in mine}


async def test_invalid_session_id_422(h: Harness) -> None:
    a = (await h.signup())["tokens"]
    r = await h.delete(f"{ACCOUNT}/sessions/not-a-uuid", token=a["accessToken"])
    assert r.status_code == 422


async def test_revoke_others_keeps_current(h: Harness) -> None:
    a = (await h.signup())["tokens"]
    b = (await h.login()).json()["tokens"]
    c = (await h.login()).json()["tokens"]
    r = await h.post(f"{ACCOUNT}/sessions/revoke-others", None, token=b["accessToken"])
    assert r.status_code == 204
    assert (await h.get(ACCOUNT, token=a["accessToken"])).status_code == 401
    assert (await h.get(ACCOUNT, token=c["accessToken"])).status_code == 401
    assert (await h.get(ACCOUNT, token=b["accessToken"])).status_code == 200


async def test_expired_sessions_are_not_listed(h: Harness) -> None:
    await h.signup()
    h.clock.advance(days=31)
    # A fresh login after the idle window: only the new session is listed.
    token = (await h.login()).json()["tokens"]["accessToken"]
    sessions = (await h.get(f"{ACCOUNT}/sessions", token=token)).json()["sessions"]
    assert len(sessions) == 1


async def test_password_still_works_after_session_revocation(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    await h.post(f"{ACCOUNT}/sessions/revoke-others", None, token=t["accessToken"])
    assert (await h.login(password=PASSWORD)).status_code == 200
