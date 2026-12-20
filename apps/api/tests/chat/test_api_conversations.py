"""Conversations: only from a valid mutual match, one per match, only mine, live authorisation."""

import asyncio
import uuid

import pytest

from tests.chat.helpers import (
    JSON_FORBIDDEN,
    add_match,
    connected,
    conversation_row,
    decision,
    send_direct,
)
from tests.connections.factory import api_pair, make_api_person
from tests.matchmaking.helpers import Bed, json_keys

pytestmark = pytest.mark.db


async def test_a_conversation_is_created_from_a_valid_match_with_the_match_id(bed: Bed) -> None:
    ana, ben, match_id = await connected(bed)
    assert await bed.scalar("SELECT count(*) FROM chat_conversations") == 0  # lazily created
    listed = (await ana.get("/conversations")).json()
    [item] = listed["items"]
    assert item["id"] == match_id and item["lastMessage"] is None and item["unreadCount"] == 0
    assert item["person"]["firstName"] == "Ben" and "lastName" not in item["person"]
    assert item["person"]["photo"]["urls"]["thumb"].startswith("/api/v1/media/connections/")
    assert not (json_keys(listed) & JSON_FORBIDDEN)
    assert (await conversation_row(bed, match_id)) is not None
    [other] = (await ben.get("/conversations")).json()["items"]
    assert other["person"]["firstName"] == "Ana" and other["id"] == match_id
    assert await bed.scalar("SELECT count(*) FROM chat_conversations") == 1  # ONE per match


async def test_materialisation_is_idempotent_under_concurrency(bed: Bed) -> None:
    ana, ben, match_id = await connected(bed)
    calls = [ana.get("/conversations"), ben.get("/conversations")] * 4
    calls += [ana.get(f"/conversations/{match_id}"), ben.get(f"/conversations/{match_id}")] * 3
    answers = await asyncio.gather(*calls)
    assert {r.status_code for r in answers} == {200}
    assert await bed.scalar("SELECT count(*) FROM chat_conversations") == 1
    row = await conversation_row(bed, match_id)
    assert (row.last_seq, row.low_unread, row.high_unread) == (0, 0, 0)


async def test_a_recommendation_or_a_single_interest_never_opens_a_chat(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    assert (await ana.get("/conversations")).json()["items"] == []
    # One-sided «Me interesa»: still not a match.
    await ana.post(f"/recommendations/{opp.rec[ana.id]}/decision", decision())
    for who in (ana, ben):
        assert (await who.get("/conversations")).json()["items"] == []
    for handle in (opp.rec[ana.id], opp.rec[ben.id], opp.id, uuid.uuid4()):
        for method, path, body in (
            ("get", f"/conversations/{handle}", None),
            ("get", f"/conversations/{handle}/messages", None),
            (
                "post",
                f"/conversations/{handle}/messages",
                {"clientMessageId": str(uuid.uuid4()), "body": "hola"},
            ),
            ("post", f"/conversations/{handle}/read", {"upToSeq": 1}),
        ):
            r = await (ana.get(path) if method == "get" else ana.post(path, body))
            assert r.status_code == 404 and r.json()["code"] == "conversation_not_found", path
    assert await bed.scalar("SELECT count(*) FROM chat_conversations") == 0
    assert await bed.scalar("SELECT count(*) FROM chat_messages") == 0
    assert await bed.scalar("SELECT count(*) FROM matches") == 0


async def test_a_stranger_sees_nothing_and_gets_the_unknown_id_answer(bed: Bed) -> None:
    ana, _ben, match_id = await connected(bed)
    await send_direct(bed, ana.id, match_id, "hola")
    zoe = await make_api_person(
        bed, "zoe@example.com", "Zoe", gender="woman", genders=("man",), cupid=True, seeking=False
    )
    unknown = str(uuid.uuid4())
    for suffix, method, body in (
        ("", "get", None),
        ("/messages", "get", None),
        ("/messages", "post", {"clientMessageId": str(uuid.uuid4()), "body": "intruso"}),
        ("/read", "post", {"upToSeq": 1}),
    ):
        answers = []
        for target in (match_id, unknown):
            path = f"/conversations/{target}{suffix}"
            r = await (zoe.get(path) if method == "get" else zoe.post(path, body))
            assert r.status_code == 404, (path, r.text)
            answers.append((r.json()["code"], r.json()["detail"], r.json()["title"]))
        assert answers[0] == answers[1] == ("conversation_not_found", "Not found.", "Not Found")
    assert (await zoe.get("/conversations")).json()["items"] == []
    assert (await zoe.get("/conversations/summary")).json() == {
        "unreadConversations": 0,
        "unreadMessages": 0,
    }
    assert await bed.scalar("SELECT count(*) FROM chat_messages") == 1  # the intruder wrote nothing


async def test_the_list_shows_only_my_accessible_conversations_by_recent_activity(
    bed: Bed,
) -> None:
    ana, ben, first = await connected(bed)
    others = [await bed.person(f"Pers{i}", gender="man", genders=("woman",)) for i in range(3)]
    extra = [str(await add_match(bed, ana.id, o)) for o in others]
    # A match of two OTHER people must never appear for Ana.
    await add_match(bed, others[0], others[1])
    bed.h.clock.advance(seconds=10)
    await send_direct(bed, others[1], extra[1], "mensaje ajeno al resto")
    bed.h.clock.advance(seconds=10)
    await send_direct(bed, ben.id, first, "el último")
    listed = (await ana.get("/conversations")).json()
    ids = [i["id"] for i in listed["items"]]
    assert ids[:2] == [first, extra[1]] and set(ids) == {first, *extra}
    # Keyset pagination: pages of 2, no repeats, complete.
    page1 = (await ana.get("/conversations?limit=2")).json()
    assert len(page1["items"]) == 2 and page1["nextCursor"]
    page2 = (await ana.get(f"/conversations?limit=2&cursor={page1['nextCursor']}")).json()
    assert page2["nextCursor"] is None
    paged = [i["id"] for i in page1["items"] + page2["items"]]
    assert paged == ids and len(set(paged)) == 4
    bad = await ana.get("/conversations?cursor=%00garbage")
    assert bad.status_code == 200  # an unreadable cursor restarts from the top, like matches
    assert (await ana.get("/conversations?limit=51")).status_code == 422
    assert (await ben.get("/conversations")).json()["items"][0]["id"] == first


async def test_detail_and_summary_have_the_contract_shape(bed: Bed) -> None:
    ana, ben, match_id = await connected(bed)
    await send_direct(bed, ben.id, match_id, "uno")
    await send_direct(bed, ben.id, match_id, "dos")
    detail = (await ana.get(f"/conversations/{match_id}")).json()
    assert set(detail) == {
        "id",
        "status",
        "person",
        "createdAt",
        "lastSeq",
        "myReadSeq",
        "otherReadSeq",
        "unreadCount",
        "mediaExpiresAt",
    }
    assert detail["status"] == "active" and detail["lastSeq"] == 2 and detail["unreadCount"] == 2
    assert (detail["myReadSeq"], detail["otherReadSeq"]) == (0, 0)
    assert set(detail["person"]) == {"firstName", "age", "photo"}
    assert not (json_keys(detail) & JSON_FORBIDDEN)
    summary = (await ana.get("/conversations/summary")).json()
    assert summary == {"unreadConversations": 1, "unreadMessages": 2}
    assert (await ben.get("/conversations/summary")).json() == {
        "unreadConversations": 0,
        "unreadMessages": 0,
    }
    last = (await ana.get("/conversations")).json()["items"][0]["lastMessage"]
    assert last["preview"] == "dos" and last["sentByMe"] is False and last["seq"] == 2


async def test_match_detail_reports_chat_available_only_while_accessible(bed: Bed) -> None:
    ana, ben, match_id = await connected(bed)
    for who in (ana, ben):
        assert (await who.get(f"/matches/{match_id}")).json()["chat"] == {"available": True}
    await ana.post(f"/matches/{match_id}/end", {"operationId": str(uuid.uuid4())})
    for who in (ana, ben):
        assert (await who.get(f"/matches/{match_id}")).json()["chat"] == {"available": False}


async def test_every_route_requires_authentication(bed: Bed) -> None:
    conv = uuid.uuid4()
    for method, path in (
        ("GET", "/conversations"),
        ("GET", "/conversations/summary"),
        ("GET", f"/conversations/{conv}"),
        ("GET", f"/conversations/{conv}/messages"),
        ("POST", f"/conversations/{conv}/messages"),
        ("POST", f"/conversations/{conv}/read"),
    ):
        r = await bed.h.client.request(method, f"/api/v1{path}", json={})
        assert r.status_code == 401, (method, path)
