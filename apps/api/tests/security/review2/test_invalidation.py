"""Every access-ending operation kills the access token (still unexpired) AND the refresh token."""

from typing import Any

from cupid_api.modules.identity import maintenance
from tests.security.conftest import OTHER_PASSWORD, PASSWORD, WEB, Harness

A = "/api/v1/auth"
ACC = "/api/v1/account"


async def _two_sessions(h: Harness) -> tuple[dict[str, Any], dict[str, Any]]:
    first = await h.ready_user()
    second = (await h.login()).json()
    return first["tokens"], second["tokens"]


async def _dead(h: Harness, tokens: dict[str, Any]) -> None:
    r = await h.get(ACC, token=tokens["accessToken"])
    assert r.status_code == 401 and r.json()["code"] == "session_revoked"
    r = await h.post(A + "/refresh", {"refreshToken": tokens["refreshToken"]})
    assert r.status_code in (401, 403), r.text


async def _alive(h: Harness, tokens: dict[str, Any]) -> None:
    assert (await h.get(ACC, token=tokens["accessToken"])).status_code == 200


async def test_access_token_is_still_unexpired_in_these_scenarios(h: Harness) -> None:
    tokens, _ = await _two_sessions(h)
    h.clock.advance(minutes=5)  # < 10 min TTL
    await _alive(h, tokens)


async def test_logout_kills_access_and_refresh_of_that_session_only(h: Harness) -> None:
    a, b = await _two_sessions(h)
    r = await h.post(A + "/logout", {"refreshToken": a["refreshToken"]}, token=a["accessToken"])
    assert r.status_code == 204
    await _dead(h, a)
    await _alive(h, b)


async def test_logout_with_only_the_access_token_still_revokes_the_session(h: Harness) -> None:
    a, _ = await _two_sessions(h)
    assert (await h.post(A + "/logout", token=a["accessToken"])).status_code == 204
    await _dead(h, a)


async def test_logout_with_only_the_refresh_token_revokes_the_session(h: Harness) -> None:
    a, _ = await _two_sessions(h)
    assert (await h.post(A + "/logout", {"refreshToken": a["refreshToken"]})).status_code == 204
    await _dead(h, a)


async def test_logout_of_someone_elses_token_pair_cannot_touch_my_session(h: Harness) -> None:
    mine = (await h.ready_user("me@example.com"))["tokens"]
    other = (await h.ready_user("other@example.com"))["tokens"]
    # An access token alone logs out its own session, never another one.
    await h.post(A + "/logout", token=other["accessToken"])
    await _alive(h, mine)


async def test_reset_kills_all_sessions(h: Harness) -> None:
    a, b = await _two_sessions(h)
    await h.post(A + "/password/forgot", {"email": "ana@example.com"})
    code = h.code("ana@example.com", kind="reset")
    r = await h.post(
        A + "/password/reset",
        {"email": "ana@example.com", "code": code, "newPassword": OTHER_PASSWORD},
    )
    assert r.status_code == 204
    await _dead(h, a)
    await _dead(h, b)
    assert (await h.login(password=PASSWORD)).status_code == 401
    assert (await h.login(password=OTHER_PASSWORD)).status_code == 200


async def test_change_password_kills_the_other_sessions_and_keeps_the_current_one(
    h: Harness,
) -> None:
    a, b = await _two_sessions(h)
    r = await h.put(
        ACC + "/password",
        {"currentPassword": PASSWORD, "newPassword": OTHER_PASSWORD},
        token=a["accessToken"],
    )
    assert r.status_code == 204
    await _dead(h, b)
    await _alive(h, a)
    assert (await h.post(A + "/refresh", {"refreshToken": a["refreshToken"]})).status_code == 200


async def test_deletion_kills_everything(h: Harness) -> None:
    a, b = await _two_sessions(h)
    r = await h.post(
        ACC + "/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=a["accessToken"]
    )
    assert r.status_code == 202
    await _dead(h, a)
    await _dead(h, b)
    assert (await h.login()).status_code == 401


async def test_disabling_kills_everything_and_enabling_does_not_resurrect(h: Harness) -> None:
    a, b = await _two_sessions(h)
    account_id = (await h.get(ACC, token=a["accessToken"])).json()["id"]
    import uuid

    async with h.app.state.sessionmaker() as session:
        assert await maintenance.disable_account(session, uuid.UUID(account_id), h.clock.now())
    for tokens in (a, b):
        r = await h.get(ACC, token=tokens["accessToken"])
        assert r.status_code == 401
        r = await h.post(A + "/refresh", {"refreshToken": tokens["refreshToken"]})
        assert r.status_code in (401, 403)
    assert (await h.login()).status_code == 403
    async with h.app.state.sessionmaker() as session:
        assert await maintenance.enable_account(session, uuid.UUID(account_id), h.clock.now())
    for tokens in (a, b):  # revoked sessions stay revoked
        assert (await h.get(ACC, token=tokens["accessToken"])).status_code == 401
    assert (await h.login()).status_code == 200


async def test_web_logout_clears_the_cookie_with_matching_attributes(h: Harness) -> None:
    await h.signup(headers=WEB)
    cookie = h.client.cookies.get("cupii_rt")
    assert cookie
    h.client.cookies.clear()
    r = await h.post(A + "/logout", headers=WEB, cookies={"cupii_rt": cookie})
    assert r.status_code == 204
    header = r.headers["set-cookie"].lower()
    assert "cupii_rt=" in header and "max-age=0" in header
    assert "path=/api/v1/auth" in header and "httponly" in header and "samesite=strict" in header
    again = await h.post(A + "/refresh", headers=WEB, cookies={"cupii_rt": cookie})
    assert again.status_code == 401


async def test_expired_access_token_is_rejected_even_if_session_is_alive(h: Harness) -> None:
    a, _ = await _two_sessions(h)
    h.clock.advance(minutes=11)
    r = await h.get(ACC, token=a["accessToken"])
    assert r.status_code == 401 and r.json()["code"] == "token_expired"
