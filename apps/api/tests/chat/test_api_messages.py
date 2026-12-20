"""Sending and history over HTTP: validation, idempotency, ordering, concurrency, privacy."""

import asyncio
import uuid

import pytest

from tests.chat.helpers import (
    JSON_FORBIDDEN,
    connected,
    conversation_row,
    message_count,
    send,
    send_direct,
)
from tests.connections.factory import make_api_person
from tests.matchmaking.helpers import Bed, json_keys

pytestmark = pytest.mark.db


async def test_a_valid_message_is_stored_and_each_person_sees_it_from_their_side(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    cid = uuid.uuid4()
    sent = await send(ana, conv, "  Hola,\r\n¿qué tal?  ", cid)
    assert sent.status_code == 201, sent.text
    doc = sent.json()
    assert doc["replayed"] is False
    msg = doc["message"]
    assert msg["body"] == "Hola,\n¿qué tal?" and msg["seq"] == 1 and msg["sentByMe"] is True
    assert msg["clientMessageId"] == str(cid) and msg["conversationId"] == conv
    assert not (json_keys(doc) & JSON_FORBIDDEN)
    mine = (await ana.get(f"/conversations/{conv}/messages")).json()["items"]
    theirs = (await ben.get(f"/conversations/{conv}/messages")).json()["items"]
    assert [m["body"] for m in mine] == [m["body"] for m in theirs] == ["Hola,\n¿qué tal?"]
    assert mine[0]["sentByMe"] is True and mine[0]["clientMessageId"] == str(cid)
    assert theirs[0]["sentByMe"] is False and theirs[0]["clientMessageId"] is None
    assert theirs[0]["id"] == mine[0]["id"]
    # Persisted in PostgreSQL with the structural sender, never an account id.
    row = (await bed.sql("SELECT * FROM chat_messages"))[0]
    assert row.body == "Hola,\n¿qué tal?" and row.sender_side in ("low", "high")
    assert "sender_id" not in row._mapping and "account_id" not in row._mapping
    assert (await ben.get(f"/conversations/{conv}/messages")).json()["hasMore"] is False


@pytest.mark.parametrize("body", ["", "   ", " \n\t\r\n ", "\u200b", "\u200b\u200d \ufeff"])
async def test_empty_whitespace_only_and_zero_width_only_messages_are_refused(
    bed: Bed, body: str
) -> None:
    ana, _ben, conv = await connected(bed)
    r = await send(ana, conv, body)
    assert r.status_code == 422 and r.json()["code"] == "message_empty", r.text
    assert await message_count(bed) == 0


async def test_too_long_messages_are_refused_without_echoing_them(bed: Bed) -> None:
    ana, _ben, conv = await connected(bed)
    assert (await send(ana, conv, "a" * 2000)).status_code == 201
    r = await send(ana, conv, "b" * 2001)
    assert r.status_code == 422 and r.json()["code"] == "message_too_long"
    assert "bbbb" not in r.text
    # Raw bodies above 8000 characters are refused by the schema before normalising.
    huge = await send(ana, conv, "c" * 8001)
    assert huge.status_code == 422 and huge.json()["code"] == "invalid_request"
    assert "cccc" not in huge.text
    assert await message_count(bed) == 1


async def test_unsupported_types_and_extra_fields_are_refused(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    path = f"/conversations/{conv}/messages"
    cid = str(uuid.uuid4())
    bad_bodies = [
        {"clientMessageId": cid, "body": 123},
        {"clientMessageId": cid, "body": ["hola"]},
        {"clientMessageId": cid, "body": None},
        {"clientMessageId": cid},
        {"body": "hola"},
        {"clientMessageId": "no-uuid", "body": "hola"},
        {"clientMessageId": cid, "body": "hola", "senderId": str(ben.id)},
        {"clientMessageId": cid, "body": "hola", "recipientId": str(ben.id)},
        {"clientMessageId": cid, "body": "hola", "attachments": [{"url": "x"}]},
        {"clientMessageId": cid, "body": "hola", "type": "image"},
        [],
        "hola",
    ]
    for body in bad_bodies:
        r = await ana.post(path, body)
        assert r.status_code == 422, (body, r.status_code)
    r = await bed.h.client.post(
        f"/api/v1{path}",
        content=b"not json",
        headers={**ana.headers(), "Content-Type": "text/plain"},
    )
    assert r.status_code == 422
    assert await message_count(bed) == 0


async def test_retries_do_not_duplicate_and_the_other_person_may_reuse_the_id(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    cid = uuid.uuid4()
    first = await send(ana, conv, "hola", cid)
    again = await send(ana, conv, "  hola ", cid)  # same normalised body
    assert (first.status_code, again.status_code) == (201, 200)
    assert (
        again.json()["replayed"] is True
        and again.json()["message"]["id"] == first.json()["message"]["id"]
    )
    assert await message_count(bed) == 1
    # The id is scoped to the sender: Ben may use the same uuid for his own message.
    other = await send(ben, conv, "otro", cid)
    assert other.status_code == 201 and other.json()["message"]["seq"] == 2
    assert await message_count(bed) == 2
    row = await conversation_row(bed, conv)
    assert row.last_seq == 2  # the retry left no hole in `seq`


async def test_client_message_id_reused_with_another_body_is_a_conflict(bed: Bed) -> None:
    ana, _ben, conv = await connected(bed)
    cid = uuid.uuid4()
    assert (await send(ana, conv, "uno", cid)).status_code == 201
    r = await send(ana, conv, "dos", cid)
    assert r.status_code == 409 and r.json()["code"] == "client_message_id_reused"
    assert await message_count(bed) == 1
    assert (await conversation_row(bed, conv)).last_seq == 1


async def test_simultaneous_retries_with_the_same_client_message_id_store_one_message(
    bed: Bed,
) -> None:
    ana, _ben, conv = await connected(bed)
    cid = uuid.uuid4()
    answers = await asyncio.gather(*[send(ana, conv, "una sola vez", cid) for _ in range(6)])
    codes = sorted(r.status_code for r in answers)
    assert codes == [200] * 5 + [201], codes
    assert len({r.json()["message"]["id"] for r in answers}) == 1
    assert await message_count(bed) == 1
    assert (await conversation_row(bed, conv)).last_seq == 1


async def test_concurrent_sends_get_consecutive_sequence_numbers_without_holes(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    total = 24
    results = await asyncio.gather(
        *[send_direct(bed, ana.id if i % 2 else ben.id, conv, f"m{i}") for i in range(total)]
    )
    assert sorted(r.message.seq for r in results) == list(range(1, total + 1))
    assert not any(r.replayed for r in results)
    rows = await bed.sql("SELECT seq FROM chat_messages ORDER BY seq")
    assert [r.seq for r in rows] == list(range(1, total + 1))
    row = await conversation_row(bed, conv)
    assert row.last_seq == total
    assert (row.low_unread + row.high_unread) == total  # each message counts for the OTHER side


async def test_history_is_paginated_by_seq_in_a_stable_order(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    for i in range(1, 71):
        await send_direct(bed, ben.id if i % 2 else ana.id, conv, f"mensaje {i}")
    path = f"/conversations/{conv}/messages"

    async def seqs(query: str = "") -> tuple[list[int], bool]:
        doc = (await ana.get(f"{path}{query}")).json()
        return [m["seq"] for m in doc["items"]], doc["hasMore"]

    assert await seqs() == (list(range(41, 71)), True)  # latest 30, ascending
    assert await seqs("?before=41") == (list(range(11, 41)), True)
    assert await seqs("?before=11") == (list(range(1, 11)), False)
    assert await seqs("?after=60") == (list(range(61, 71)), False)
    assert await seqs("?after=0&limit=50") == (list(range(1, 51)), True)
    assert await seqs("?after=50&limit=50") == (list(range(51, 71)), False)
    assert await seqs("?after=70") == ([], False)
    assert await seqs("?limit=100") == (list(range(1, 71)), False)
    assert await seqs("?before=1") == ([], False)
    # Walking back page by page covers everything exactly once, in order.
    seen: list[int] = []
    cursor = ""
    while True:
        page, more = await seqs(cursor)
        seen = page + seen
        if not more:
            break
        cursor = f"?before={page[0]}"
    assert seen == list(range(1, 71))
    assert (await ana.get(f"{path}?before=5&after=1")).status_code == 422
    assert (await ana.get(f"{path}?limit=101")).status_code == 422
    assert (await ana.get(f"{path}?limit=0")).status_code == 422
    assert (await ana.get(f"{path}?before=-1")).status_code == 422
    assert (await ana.get(f"{path}?before=abc")).status_code == 422
    # `sentByMe` follows who sent it, for each side.
    mine = (await ana.get(f"{path}?after=0&limit=4")).json()["items"]
    assert [m["sentByMe"] for m in mine] == [False, True, False, True]


async def test_a_third_person_cannot_read_or_write_and_a_changed_id_is_not_found(bed: Bed) -> None:
    ana, _ben, conv = await connected(bed)
    zoe = await make_api_person(
        bed, "zoe@example.com", "Zoe", gender="woman", genders=("man",), cupid=True, seeking=False
    )
    await send(ana, conv, "privado")
    assert (await zoe.get(f"/conversations/{conv}/messages")).status_code == 404
    assert (await send(zoe, conv, "intruso")).status_code == 404
    other_id = str(uuid.uuid4())  # «id cambiado»: a well-formed id that is nobody's
    assert (await send(ana, other_id, "hola")).status_code == 404
    assert (await ana.get(f"/conversations/{other_id}/messages")).status_code == 404
    assert (await ana.get("/conversations/not-a-uuid/messages")).status_code == 422
    assert await message_count(bed) == 1


async def test_http_sends_are_limited_per_account_with_retry_after(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    bed.h.app.state.identity.limiter._enabled = True  # the test bed switches limits off
    codes = [(await send(ana, conv, f"m{i}")).status_code for i in range(9)]
    assert codes == [201] * 8 + [429]
    r = await send(ana, conv, "otro")
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"
    assert int(r.headers["retry-after"]) >= 1 and r.json()["retryAfterSeconds"] >= 1
    assert (await send(ben, conv, "yo sí puedo")).status_code == 201  # per account
    bed.h.clock.advance(seconds=11)
    assert (await send(ana, conv, "ya")).status_code == 201
