"""Live revalidation of open sockets: sessions, token expiry, blocks, measures, ended matches,
account deletion. Nothing is delivered to a socket whose session is gone."""

import uuid

import pytest

from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.chat.helpers import connected, message_count, send
from tests.chat.realtime.conftest import Live
from tests.chat.realtime.wsutil import closed_with, frame, ready, send_frame, send_json, silence
from tests.identity.conftest import PASSWORD
from tests.safety.helpers import lift, restrict

pytestmark = pytest.mark.db


async def test_logout_closes_the_open_socket_at_once(live: Live) -> None:
    ana, ben, _ = await connected(live.bed)
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    r = await live.bed.h.client.post("/api/v1/auth/logout", headers=ana.headers())
    assert r.status_code == 204, r.text
    assert await closed_with(ana_ws, 3) == 4401  # by the identity signal, not by a sweep
    await silence(ben_ws)
    await ben_ws.close()


async def test_revoking_one_session_closes_only_its_sockets(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    second = (await live.bed.h.login(ana.email)).json()["tokens"]["accessToken"]
    first_ws, second_ws = await ready(live, ana.token), await ready(live, second)
    sessions = (await live.bed.h.get("/api/v1/account/sessions", token=ana.token)).json()[
        "sessions"
    ]
    other = next(s for s in sessions if not s.get("current"))
    r = await live.bed.h.delete(f"/api/v1/account/sessions/{other['id']}", token=ana.token)
    assert r.status_code == 204, r.text
    assert await closed_with(second_ws, 3) == 4401
    await silence(first_ws)
    await first_ws.close()


async def test_password_change_closes_the_other_sockets(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    second = (await live.bed.h.login(ana.email)).json()["tokens"]["accessToken"]
    second_ws = await ready(live, second)
    r = await live.bed.h.put(
        "/api/v1/account/password",
        {"currentPassword": PASSWORD, "newPassword": "violet-anchor-meadow-77"},
        token=ana.token,
    )
    assert r.status_code in (200, 204), r.text
    assert await closed_with(second_ws, 3) == 4401


async def test_expired_access_token_is_closed_by_the_sweep(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    ws = await ready(live, ana.token)
    live.bed.h.clock.advance(seconds=601)  # access token lifetime is 600 s
    assert await live.hub.sweep() == 1
    assert await closed_with(ws, 3) == 4401


async def test_nothing_is_delivered_to_a_session_revoked_without_a_signal(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    # Revoked straight in SQL: no identity signal, only the per-delivery check can notice.
    await live.bed.sql(
        "UPDATE auth_sessions SET revoked_at = now(), revoked_reason = 'test' WHERE account_id = :a",
        a=ben.id,
    )
    assert (await send(ana, conv, "¿me oyes?")).status_code == 201
    assert (await frame(ana_ws))["type"] == "message.created"
    assert await closed_with(ben_ws, 3) == 4401  # closed BEFORE delivering


async def test_operations_recheck_the_session_every_time(live: Live) -> None:
    ana, _, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    await live.bed.sql(
        "UPDATE auth_sessions SET revoked_at = now(), revoked_reason = 'test' WHERE account_id = :a",
        a=ana.id,
    )
    await send_json(ws, send_frame(conv, str(uuid.uuid4()), "no debería salir"))
    assert await closed_with(ws, 3) == 4401
    assert await message_count(live.bed) == 0


async def test_block_with_open_sockets_only_says_conversation_changed(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    made = await ana.post(
        "/safety/blocks",
        {"target": {"kind": "conversation", "id": conv}, "operationId": str(uuid.uuid4())},
    )
    assert made.status_code == 201
    for ws in (ana_ws, ben_ws):
        assert await frame(ws) == {"type": "conversation.changed", "conversationId": conv}
        await silence(ws)
    # Nobody can talk any more, and nothing leaks to the other side.
    await send_json(ben_ws, send_frame(conv, str(uuid.uuid4()), "¿hola?"))
    assert (await frame(ben_ws))["code"] == "conversation_unavailable"
    await send_json(ana_ws, {"type": "read", "conversationId": conv, "upToSeq": 1})
    assert (await frame(ana_ws))["code"] == "conversation_unavailable"
    await silence(ana_ws)
    assert await message_count(live.bed) == 0
    for ws in (ana_ws, ben_ws):
        await ws.close()


async def test_suspension_closes_the_suspended_persons_sockets(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    await restrict(live.bed, ana.id, RestrictionKind.SUSPENSION)
    assert await closed_with(ana_ws, 3) in (4401, 4403)
    assert await frame(ben_ws) == {"type": "conversation.changed", "conversationId": conv}
    await ben_ws.close()


async def test_contact_restriction_closes_the_restricted_and_warns_the_other(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    restriction = await restrict(live.bed, ana.id, RestrictionKind.CONTACT)
    assert await closed_with(ana_ws, 3) == 4403
    assert await frame(ben_ws) == {"type": "conversation.changed", "conversationId": conv}
    await send_json(ben_ws, send_frame(conv, str(uuid.uuid4()), "hola"))
    assert (await frame(ben_ws))["code"] == "conversation_unavailable"
    # A restricted person cannot reconnect while it lasts, and can afterwards.
    from tests.chat.realtime.wsutil import open_socket

    again = await open_socket(live)
    await send_json(again, {"type": "auth", "token": ana.token})
    assert await closed_with(again, 3) == 4403
    await lift(live.bed, restriction)
    assert (await frame(ben_ws)) == {"type": "conversation.changed", "conversationId": conv}
    back = await ready(live, ana.token)
    await back.close()
    await ben_ws.close()


async def test_ending_the_match_is_announced_through_the_outbox(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    await live.outbox.poll()  # consume the events of the setup
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    r = await ana.post(f"/matches/{conv}/end", {"operationId": str(uuid.uuid4())})
    assert r.status_code in (200, 201), r.text
    await silence(ben_ws, 0.3)  # nothing until the reader runs (every 2 s in production)
    assert await live.outbox.poll() >= 1
    for ws in (ana_ws, ben_ws):
        assert await frame(ws) == {"type": "conversation.changed", "conversationId": conv}
    await send_json(ben_ws, send_frame(conv, str(uuid.uuid4()), "hola"))
    assert (await frame(ben_ws))["code"] == "conversation_unavailable"
    for ws in (ana_ws, ben_ws):
        await ws.close()


async def test_account_deletion_closes_the_owner_and_tells_the_other(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    await send(ana, conv, "adiós")
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    r = await live.bed.h.post(
        "/api/v1/account/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=ana.token
    )
    assert r.status_code == 202, r.text
    assert await closed_with(ana_ws, 3) == 4401
    assert await frame(ben_ws) == {"type": "conversation.changed", "conversationId": conv}
    assert await message_count(live.bed) == 0
    await send_json(ben_ws, send_frame(conv, str(uuid.uuid4()), "¿Ana?"))
    assert (await frame(ben_ws))["code"] in ("conversation_not_found", "conversation_unavailable")
    await ben_ws.close()


async def test_a_sweep_leaves_valid_sockets_alone(live: Live) -> None:
    ana, ben, _ = await connected(live.bed)
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    live.bed.h.clock.advance(seconds=30)
    assert await live.hub.sweep() == 0
    await silence(ana_ws)
    assert live.hub.total == 2
    for ws in (ana_ws, ben_ws):
        await ws.close()
