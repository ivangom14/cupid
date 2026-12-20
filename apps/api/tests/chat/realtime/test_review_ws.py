"""Independent review (subagent D, Phase 9): adversarial tests. The defects they demonstrated
(D-02, D-03) were fixed by the orchestrator; every test must pass."""

import json
import uuid

import pytest
from websockets.exceptions import InvalidStatus

from tests.chat.helpers import connected, message_count
from tests.chat.realtime.conftest import Live
from tests.chat.realtime.wsutil import (
    closed_with,
    frame,
    open_socket,
    ready,
    send_frame,
    send_json,
    silence,
)

pytestmark = pytest.mark.db


async def test_a_lone_surrogate_over_the_socket_is_an_invalid_frame_not_an_internal_error(
    live: Live,
) -> None:
    ana, _ben, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    cid = uuid.uuid4()
    raw = (
        f'{{"type":"message.send","conversationId":"{conv}",'
        f'"clientMessageId":"{cid}","body":"a\\ud800b"}}'
    )
    await ws.send(raw)
    got = await frame(ws)
    assert got["type"] == "error" and got["code"] != "internal_error", got
    assert await message_count(live.bed) == 0
    # The socket is still usable afterwards.
    await send_json(ws, send_frame(conv, str(uuid.uuid4()), "sigue vivo"))
    assert (await frame(ws))["type"] in ("ack", "message.created")
    await ws.close()


async def test_origin_null_and_lookalike_origins_are_refused(live: Live) -> None:
    for origin in ("null", "http://localhost:8081.evil.example", "http://localhost:8081/"):
        with pytest.raises(InvalidStatus) as err:
            await open_socket(live, origin=origin)
        assert err.value.response.status_code == 403, origin


async def test_error_frames_never_echo_the_message_or_unknown_fields(live: Live) -> None:
    ana, _ben, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    marker = "MARCADOR-SECRETO"
    bad = {
        "type": "message.send",
        "conversationId": conv,
        "clientMessageId": str(uuid.uuid4()),
        "body": marker,
        marker: marker,
    }
    await send_json(ws, bad)
    got = await frame(ws)
    assert got["type"] == "error" and marker not in json.dumps(got)
    await send_json(
        ws, send_frame(conv, str(uuid.uuid4()), marker + "x" * 9000)
    )  # over the raw limit
    got = await frame(ws)
    assert got["type"] == "error" and marker not in json.dumps(got)
    await ws.close()


async def test_a_blocked_conversation_receives_no_message_frame_after_the_block(
    live: Live,
) -> None:
    ana, ben, conv = await connected(live.bed)
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    r = await ana.post(
        "/safety/blocks",
        {"target": {"kind": "conversation", "id": conv}, "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 201
    await live.outbox.poll()
    for ws in (ana_ws, ben_ws):
        assert (await frame(ws))["type"] == "conversation.changed"
    await send_json(ben_ws, send_frame(conv, str(uuid.uuid4()), "¿sigues ahí?"))
    assert (await frame(ben_ws))["code"] == "conversation_unavailable"
    await send_json(ana_ws, {"type": "read", "conversationId": conv, "upToSeq": 1})
    assert (await frame(ana_ws))["code"] == "conversation_unavailable"
    await silence(ana_ws)
    await silence(ben_ws)
    assert await message_count(live.bed) == 0
    await ana_ws.close()
    await ben_ws.close()


async def test_rate_limited_frames_do_not_cost_a_database_admission_each(
    make_live: object,
) -> None:
    live: Live = await make_live(rate_limit_enabled=True)  # type: ignore[operator]
    ana, _ben, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    rechecks = 0
    original = live.hub.recheck

    async def counting(conn):  # type: ignore[no-untyped-def]
        nonlocal rechecks
        rechecks += 1
        return await original(conn)

    live.hub.recheck = counting  # type: ignore[method-assign]
    for _ in range(150):  # the limit is 120 reads per minute
        await send_json(ws, {"type": "read", "conversationId": conv, "upToSeq": 0})
    limited = 0
    while limited < 30:  # 150 frames - 120 allowed = 30 `rate_limited` answers
        got = await frame(ws, 20)
        limited += got.get("code") == "rate_limited"
    assert rechecks <= 121, f"rechecks={rechecks}"
    await ws.close()


async def test_unauthenticated_ping_or_send_before_auth_never_reaches_a_service(
    live: Live,
) -> None:
    ana, _ben, conv = await connected(live.bed)
    for first in (
        {"type": "ping"},
        send_frame(conv, str(uuid.uuid4()), "sin auth"),
        {"type": "read", "conversationId": conv, "upToSeq": 1},
    ):
        ws = await open_socket(live)
        await send_json(ws, first)
        assert await closed_with(ws) == 4401
    assert await message_count(live.bed) == 0
    del ana
