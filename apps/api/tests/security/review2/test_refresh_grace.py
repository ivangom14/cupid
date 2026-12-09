"""Refresh rotation under attack: stolen consumed tokens, the 15 s grace, lost responses."""

import asyncio
from typing import Any

from tests.security.conftest import PASSWORD, WEB, Harness, sql

A = "/api/v1/auth"
ACC = "/api/v1/account"


async def _state() -> tuple[Any, ...]:
    """Everything a refresh could change: tokens, sessions, events."""
    return (
        await sql("SELECT count(*) FROM auth_refresh_tokens"),
        await sql("SELECT id, revoked_at, last_seen_at FROM auth_sessions ORDER BY id"),
        await sql("SELECT count(*) FROM security_events"),
        await sql("SELECT id, used_at FROM auth_refresh_tokens ORDER BY id"),
    )


async def _rotated(h: Harness) -> tuple[str, str, str]:
    """(stolen_old_refresh, legit_new_refresh, legit_access) after one legitimate rotation."""
    first = await h.signup()
    old = first["tokens"]["refreshToken"]
    r = await h.post(A + "/refresh", {"refreshToken": old})
    assert r.status_code == 200
    t = r.json()["tokens"]
    return old, t["refreshToken"], t["accessToken"]


async def test_stolen_consumed_token_inside_grace_gets_nothing_and_changes_nothing(
    h: Harness,
) -> None:
    old, new, access = await _rotated(h)
    before = await _state()
    h.clock.advance(seconds=5)
    r = await h.post(A + "/refresh", {"refreshToken": old}, headers={"X-Forwarded-For": "6.6.6.6"})
    assert r.status_code == 409 and r.json()["code"] == "refresh_conflict"
    text = r.text
    assert new not in text and access not in text
    assert "accessToken" not in text and "refreshToken" not in text
    assert "set-cookie" not in r.headers
    assert await _state() == before  # no new token, no session touch, no event
    # The legitimate holder is unaffected and can keep rotating.
    ok = await h.post(A + "/refresh", {"refreshToken": new})
    assert ok.status_code == 200
    assert (await h.get(ACC, token=access)).status_code == 200


async def test_stolen_consumed_cookie_inside_grace_gets_no_cookie_either(h: Harness) -> None:
    first = await h.signup(headers=WEB)
    cookie = h.client.cookies.get("cupii_rt") or ""
    assert cookie
    # httpx keeps the jar: drive the cookie explicitly for the attacker and the victim.
    h.client.cookies.clear()
    ok = await h.post(A + "/refresh", headers=WEB, cookies={"cupii_rt": cookie})
    assert ok.status_code == 200 and "set-cookie" in ok.headers
    h.client.cookies.clear()
    before = await _state()
    r = await h.post(A + "/refresh", headers=WEB, cookies={"cupii_rt": cookie})
    assert r.status_code == 409
    assert "set-cookie" not in r.headers and "accessToken" not in r.text
    assert await _state() == before
    assert first["tokens"]["refreshToken"] is None


async def test_stolen_consumed_token_after_grace_revokes_everyone_including_the_new_token(
    h: Harness,
) -> None:
    old, new, access = await _rotated(h)
    h.clock.advance(seconds=16)
    r = await h.post(A + "/refresh", {"refreshToken": old}, headers=WEB)
    assert r.status_code == 401 and r.json()["code"] == "session_revoked"
    assert "accessToken" not in r.text
    # Compromise response: the legitimate new token and the live access token are dead too.
    legit = await h.post(A + "/refresh", {"refreshToken": new})
    assert legit.status_code == 401 and legit.json()["code"] == "session_revoked"
    assert (await h.get(ACC, token=access)).status_code == 401
    assert await sql("SELECT revoked_reason FROM auth_sessions") == [("reuse_detected",)]
    assert await sql(
        "SELECT count(*) FROM security_events WHERE event_type='refresh_reuse_detected'"
    ) == [(1,)]
    # Only that session: a different login of the same account is untouched.
    assert (await h.login()).status_code == 200


async def test_reuse_detection_is_scoped_to_one_session(h: Harness) -> None:
    a1 = await h.signup()
    a2 = (await h.login()).json()["tokens"]
    old = a1["tokens"]["refreshToken"]
    assert (await h.post(A + "/refresh", {"refreshToken": old})).status_code == 200
    h.clock.advance(seconds=20)
    assert (await h.post(A + "/refresh", {"refreshToken": old})).status_code == 401
    assert (await h.post(A + "/refresh", {"refreshToken": a2["refreshToken"]})).status_code == 200


async def test_grace_is_measured_from_the_consumption_not_from_issue(h: Harness) -> None:
    first = await h.signup()
    old = first["tokens"]["refreshToken"]
    h.clock.advance(days=3)  # an old token consumed just now still has a grace of 15 s only
    assert (await h.post(A + "/refresh", {"refreshToken": old})).status_code == 200
    h.clock.advance(seconds=14)
    assert (await h.post(A + "/refresh", {"refreshToken": old})).status_code == 409
    h.clock.advance(seconds=2)
    assert (await h.post(A + "/refresh", {"refreshToken": old})).status_code == 401


async def test_grace_cannot_be_chained_to_keep_a_stolen_token_alive(h: Harness) -> None:
    """Hammering 409s inside the window never extends it nor yields credentials."""
    old, _new, _access = await _rotated(h)
    for _ in range(10):
        h.clock.advance(seconds=1.4)
        r = await h.post(A + "/refresh", {"refreshToken": old})
        assert r.status_code == 409
    h.clock.advance(seconds=2)
    assert (await h.post(A + "/refresh", {"refreshToken": old})).status_code == 401


async def test_older_generation_token_inside_its_own_grace_is_also_inert(h: Harness) -> None:
    first = await h.signup()
    t0 = first["tokens"]["refreshToken"]
    t1 = (await h.post(A + "/refresh", {"refreshToken": t0})).json()["tokens"]["refreshToken"]
    h.clock.advance(seconds=10)
    t2 = (await h.post(A + "/refresh", {"refreshToken": t1})).json()["tokens"]["refreshToken"]
    h.clock.advance(seconds=3)  # t0 consumed 13 s ago: inert; t1 3 s ago: inert
    for stale in (t0, t1):
        r = await h.post(A + "/refresh", {"refreshToken": stale})
        assert r.status_code == 409 and "refreshToken" not in r.text
    assert (await h.post(A + "/refresh", {"refreshToken": t2})).status_code == 200


async def test_concurrent_thief_and_owner_yield_one_winner_and_no_double_credentials(
    h: Harness,
) -> None:
    first = await h.signup()
    token = first["tokens"]["refreshToken"]
    results = await asyncio.gather(
        *(h.post(A + "/refresh", {"refreshToken": token}) for _ in range(8))
    )
    codes = sorted(r.status_code for r in results)
    assert codes == [200] + [409] * 7
    assert await sql("SELECT count(*) FROM auth_refresh_tokens") == [(2,)]


async def test_lost_response_is_recoverable_only_by_signing_in_again(h: Harness) -> None:
    """Documented trade-off (report E-04): the server rotated but the client never saw the answer.

    The old token is inert inside the grace (409, indistinguishable from a thief) and, after it,
    presenting it revokes the session. The user must sign in again; nothing is exposed.
    """
    first = await h.signup()
    old = first["tokens"]["refreshToken"]
    lost = await h.post(A + "/refresh", {"refreshToken": old})  # response "lost": discarded
    assert lost.status_code == 200
    for _ in range(3):  # the client retries inside the window: 409, never credentials
        h.clock.advance(seconds=1)
        r = await h.post(A + "/refresh", {"refreshToken": old})
        assert r.status_code == 409
    h.clock.advance(seconds=20)
    r = await h.post(A + "/refresh", {"refreshToken": old})
    assert r.status_code == 401 and r.json()["code"] == "session_revoked"
    assert (await h.login(password=PASSWORD)).status_code == 200  # recovery path
