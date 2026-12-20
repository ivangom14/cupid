"""Sending, receiving and reading over the socket: same services and limits as HTTP."""

import asyncio
import logging
import uuid

import pytest

from tests.chat.helpers import connected, message_count, send
from tests.chat.realtime.conftest import Live
from tests.chat.realtime.wsutil import frame, ready, send_frame, send_json, silence
from tests.connections.factory import make_api_person

pytestmark = pytest.mark.db


async def test_authorised_send_acks_and_reaches_the_other_and_my_other_session(
    live: Live,
) -> None:
    ana, ben, conv = await connected(live.bed)
    ana1, ana2, ben1 = (
        await ready(live, ana.token),
        await ready(live, ana.token),
        await ready(live, ben.token),
    )
    cid = str(uuid.uuid4())
    await send_json(ana1, send_frame(conv, cid, "  hola Ben  "))
    created_on_sender = await frame(ana1)
    ack = await frame(ana1)
    assert ack["type"] == "ack" and ack["ref"] == cid and ack["replayed"] is False
    assert ack["message"]["body"] == "hola Ben" and ack["message"]["seq"] == 1
    assert ack["message"]["sentByMe"] is True and ack["message"]["clientMessageId"] == cid
    assert created_on_sender["type"] == "message.created"
    mine = await frame(ana2)  # my other session
    assert mine["type"] == "message.created" and mine["message"]["sentByMe"] is True
    assert mine["message"]["clientMessageId"] == cid
    theirs = await frame(ben1)
    assert theirs["type"] == "message.created" and theirs["conversationId"] == conv
    assert theirs["message"]["sentByMe"] is False and theirs["message"]["clientMessageId"] is None
    assert theirs["message"]["body"] == "hola Ben"
    assert "accountId" not in str(theirs) and "senderId" not in str(theirs)
    assert await message_count(live.bed, conv) == 1
    for ws in (ana1, ana2, ben1):
        await ws.close()


async def test_a_third_person_gets_the_same_error_as_an_unknown_conversation(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    eve = await make_api_person(
        live.bed, "eve@example.com", "Eve", gender="woman", genders=("man",)
    )
    ana_ws, ben_ws, eve_ws = (
        await ready(live, ana.token),
        await ready(live, ben.token),
        await ready(live, eve.token),
    )
    cid1, cid2 = str(uuid.uuid4()), str(uuid.uuid4())
    await send_json(eve_ws, send_frame(conv, cid1, "intruso"))
    await send_json(eve_ws, send_frame(str(uuid.uuid4()), cid2, "intruso"))
    a, b = await frame(eve_ws), await frame(eve_ws)
    assert (a["type"], a["code"], a["ref"]) == ("error", "conversation_not_found", cid1)
    assert (b["type"], b["code"], b["ref"]) == ("error", "conversation_not_found", cid2)
    await send_json(eve_ws, {"type": "read", "conversationId": conv, "upToSeq": 1})
    assert (await frame(eve_ws))["code"] == "conversation_not_found"
    await silence(ana_ws)
    await silence(ben_ws)
    assert await message_count(live.bed) == 0
    for ws in (ana_ws, ben_ws, eve_ws):
        await ws.close()


async def test_body_validation_errors(live: Live) -> None:
    ana, _, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    for body, code in (
        ("   ", "message_empty"),
        ("\u200b\u200b", "message_empty"),
        ("x" * 2001, "message_too_long"),
    ):
        cid = str(uuid.uuid4())
        await send_json(ws, send_frame(conv, cid, body))
        got = await frame(ws)
        assert (got["code"], got["ref"]) == (code, cid)
    await send_json(
        ws, send_frame(conv, str(uuid.uuid4()), "x" * 9000)
    )  # over the raw schema limit
    assert (await frame(ws))["code"] == "invalid_frame"
    assert await message_count(live.bed) == 0
    await ws.close()


async def test_send_rate_limit_is_shared_with_http(make_live: object) -> None:
    live: Live = await make_live(rate_limit_enabled=True)  # type: ignore[operator]
    ana, ben, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    for _ in range(4):  # 4 over HTTP ...
        assert (await send(ana, conv)).status_code == 201
    codes = []
    for _ in range(5):  # ... and 5 over the socket: the 9th inside 10 s is limited
        await send_json(ws, send_frame(conv, str(uuid.uuid4())))
        got = await frame(ws)
        while got["type"] == "message.created":
            got = await frame(ws)
        codes.append(got["type"] if got["type"] == "ack" else got["code"])
    assert codes == ["ack"] * 4 + ["rate_limited"]
    limited = got
    assert limited["retryAfterSeconds"] >= 1
    assert await message_count(live.bed, conv) == 8
    await ws.close()
    del ben


async def test_retries_never_duplicate_over_the_socket_or_http(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    cid = uuid.uuid4()
    await send_json(ws, send_frame(conv, str(cid), "una vez"))
    first = [await frame(ws), await frame(ws)]
    assert {f["type"] for f in first} == {"message.created", "ack"}
    await send_json(ws, send_frame(conv, str(cid), "una vez"))
    again = await frame(ws)
    assert again["type"] == "ack" and again["replayed"] is True  # no new message.created
    await silence(ws)
    http = await send(ana, conv, "una vez", cid)
    assert http.status_code == 200 and http.json()["replayed"] is True
    await send_json(ws, send_frame(conv, str(cid), "otro texto"))
    assert (await frame(ws))["code"] == "client_message_id_reused"
    assert await message_count(live.bed, conv) == 1
    # And the other way round: HTTP first, then the socket.
    cid2 = uuid.uuid4()
    assert (await send(ana, conv, "http", cid2)).status_code == 201
    await frame(ws)  # its message.created
    await send_json(ws, send_frame(conv, str(cid2), "http"))
    assert (await frame(ws))["replayed"] is True
    assert await message_count(live.bed, conv) == 2
    await ws.close()
    del ben


async def test_read_notifies_both_sides_with_the_right_counters(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    for text in ("uno", "dos"):
        await send_json(ana_ws, send_frame(conv, str(uuid.uuid4()), text))
    for _ in range(4):
        await frame(ana_ws)  # 2 created + 2 acks
    for _ in range(2):
        await frame(ben_ws)
    await send_json(ben_ws, {"type": "read", "conversationId": conv, "upToSeq": 1})
    mine = await frame(ben_ws)
    assert mine == {
        "type": "conversation.read",
        "conversationId": conv,
        "reader": "me",
        "upToSeq": 1,
        "unreadCount": 1,
    }
    other = await frame(ana_ws)
    assert other == {
        "type": "conversation.read",
        "conversationId": conv,
        "reader": "other",
        "upToSeq": 1,
    }
    await send_json(ben_ws, {"type": "read", "conversationId": conv, "upToSeq": 1})  # no change
    await silence(ben_ws)
    await silence(ana_ws)
    assert (await ben.get(f"/conversations/{conv}")).json()["unreadCount"] == 1
    for ws in (ana_ws, ben_ws):
        await ws.close()


async def test_reconnect_recovers_what_was_missed_over_http(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    ben_ws = await ready(live, ben.token)
    await send(ana, conv, "uno")
    assert (await frame(ben_ws))["message"]["seq"] == 1
    await ben_ws.close()
    await ben_ws.wait_closed()
    for text in ("dos", "tres"):  # Ben is offline
        await send(ana, conv, text)
    again = await ready(live, ben.token)
    await silence(again)  # the socket does not replay: the truth is in PostgreSQL
    page = (await ben.get(f"/conversations/{conv}/messages?after=1")).json()
    assert [m["body"] for m in page["items"]] == ["dos", "tres"] and page["hasMore"] is False
    await again.close()


async def test_simultaneous_sessions_of_one_person_all_receive(live: Live) -> None:
    ana, ben, conv = await connected(live.bed)
    sockets = [await ready(live, ben.token) for _ in range(3)]
    await send(ana, conv, "para todos")
    got = await asyncio.gather(*(frame(ws) for ws in sockets))
    assert {g["message"]["body"] for g in got} == {"para todos"}
    for ws in sockets:
        await ws.close()


async def test_logs_never_contain_message_text(
    live: Live, caplog: pytest.LogCaptureFixture
) -> None:
    ana, ben, conv = await connected(live.bed)
    caplog.set_level(logging.DEBUG)
    marker = "MARCADOR-SECRETO-9f3a"
    ana_ws, ben_ws = await ready(live, ana.token), await ready(live, ben.token)
    await send_json(ana_ws, send_frame(conv, str(uuid.uuid4()), marker))
    await send_json(ana_ws, send_frame(conv, "not-a-uuid", marker))
    await ana_ws.send('{"type":"message.send","body":"' + marker + '"')  # broken JSON
    for _ in range(4):
        await frame(ana_ws)
    await frame(ben_ws)
    # The `websockets` library logs frames at DEBUG on its own loggers (the client's included);
    # the application's loggers (and uvicorn's) are what this test is about.
    own = [r for r in caplog.records if not r.name.startswith("websockets")]
    assert own  # the capture works
    text = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in own)
    assert marker not in text
    for ws in (ana_ws, ben_ws):
        await ws.close()
