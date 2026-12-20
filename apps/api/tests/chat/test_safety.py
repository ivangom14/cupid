"""Safety and lifecycle effects on a conversation: blocks, measures, ended matches, deletion,
consent, reports (Phase 8 integration). The other person is never told why: 410 without reason."""

import uuid
from datetime import timedelta
from typing import Any

import pytest

from cupid_api.modules.chat.application.safety_hooks import ChatTargetResolver
from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.safety.application.ports import TargetRef
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind, TargetKind
from tests.chat.helpers import connected, message_count, send, send_direct
from tests.connections.factory import make_api_person
from tests.matchmaking.helpers import ApiUser, Bed
from tests.safety.helpers import lift, restrict

pytestmark = pytest.mark.db


async def _all_routes(who: ApiUser, conv: str) -> dict[str, int]:
    return {
        "detail": (await who.get(f"/conversations/{conv}")).status_code,
        "history": (await who.get(f"/conversations/{conv}/messages")).status_code,
        "send": (await send(who, conv, "hola")).status_code,
        "read": (await who.post(f"/conversations/{conv}/read", {"upToSeq": 1})).status_code,
    }


async def _assert_gone(who: ApiUser, conv: str) -> None:
    for name, code in (await _all_routes(who, conv)).items():
        assert code == 410, (name, code)
    r = await who.get(f"/conversations/{conv}")
    assert r.json()["code"] == "conversation_unavailable"
    assert r.json()["detail"] == "This conversation is no longer available."
    assert (await who.get("/conversations")).json()["items"] == []
    assert (await who.get("/conversations/summary")).json() == {
        "unreadConversations": 0,
        "unreadMessages": 0,
    }
    assert (await who.get(f"/matches/{conv}")).json()["chat"] == {"available": False}


@pytest.mark.parametrize("kind", ["conversation", "match", "message"])
async def test_blocking_from_the_chat_closes_it_for_both_for_ever(bed: Bed, kind: str) -> None:
    ana, ben, conv = await connected(bed)
    sent = await send_direct(bed, ben.id, conv, "mensaje de Ben")
    target_id = str(sent.message.id) if kind == "message" else conv
    made = await ana.post(
        "/safety/blocks",
        {"target": {"kind": kind, "id": target_id}, "operationId": str(uuid.uuid4())},
    )
    assert made.status_code == 201, made.text
    await _assert_gone(ana, conv)
    await _assert_gone(ben, conv)
    assert await message_count(bed, conv) == 1  # history conserved, never served
    row = (await bed.sql("SELECT status, end_reason FROM matches"))[0]
    assert (row.status, row.end_reason) == ("ended", "safety")


async def test_unblocking_does_not_reopen_the_conversation(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    made = await ana.post(
        "/safety/blocks",
        {"target": {"kind": "conversation", "id": conv}, "operationId": str(uuid.uuid4())},
    )
    r = await bed.h.client.delete(
        f"/api/v1/safety/blocks/{made.json()['id']}", headers=ana.headers()
    )
    assert r.status_code == 204
    await _assert_gone(ana, conv)
    await _assert_gone(ben, conv)


async def test_a_contact_restriction_stops_the_restricted_person_and_hides_it_from_the_other(
    bed: Bed,
) -> None:
    ana, ben, conv = await connected(bed)
    await send_direct(bed, ben.id, conv, "antes")
    restriction = await restrict(bed, ana.id, RestrictionKind.CONTACT)
    assert set((await _all_routes(ana, conv)).values()) == {403}
    assert (await send(ana, conv, "no")).json()["code"] == "capability_restricted"
    assert (await ana.get("/conversations")).status_code == 403
    assert (await ana.get("/conversations/summary")).status_code == 403
    await _assert_gone(ben, conv)
    assert await message_count(bed) == 1
    await lift(bed, restriction)
    assert (await send(ana, conv, "ya")).status_code == 201
    assert (await send(ben, conv, "vuelvo")).status_code == 201


async def test_other_restrictions_do_not_touch_the_chat(bed: Bed) -> None:
    ana, _ben, conv = await connected(bed)
    for kind in (RestrictionKind.PUBLISH, RestrictionKind.EVALUATE, RestrictionKind.DISCOVER):
        await restrict(bed, ana.id, kind)
    assert (await send(ana, conv, "sigo aquí")).status_code == 201


async def test_a_suspended_account_gets_403_and_the_other_person_410(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    await restrict(bed, ben.id, RestrictionKind.SUSPENSION)
    # Suspending revokes the sessions (Phase 8): the token is refused (401) before any chat check.
    for name, code in (await _all_routes(ben, conv)).items():
        assert code in (401, 403), (name, code)
    await _assert_gone(ana, conv)


async def test_ending_the_match_makes_the_conversation_unavailable_for_both(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    await send_direct(bed, ana.id, conv, "adiós")
    ended = await ana.post(f"/matches/{conv}/end", {"operationId": str(uuid.uuid4())})
    assert ended.status_code == 201
    await _assert_gone(ana, conv)
    await _assert_gone(ben, conv)
    assert await message_count(bed, conv) == 1


async def test_a_disabled_account_makes_it_unavailable_until_it_returns(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=ben.id)
    assert (await send(ana, conv, "hola")).status_code == 410
    await bed.sql("UPDATE accounts SET status = 'active' WHERE id = :a", a=ben.id)
    assert (await send(ana, conv, "hola")).status_code == 201


async def test_withdrawing_the_sensitive_consent_makes_it_unavailable(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    async with bed.sm() as s:
        for listener in bed.h.app.state.identity.listeners:
            await listener.on_consent_changed(
                s, ana.id, ConsentKind.SENSITIVE_PROFILE_DATA, False, bed.now
            )
        await s.commit()
    assert set((await _all_routes(ben, conv)).values()) == {410}


async def test_deleting_an_account_erases_the_whole_conversation_for_both(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    await send_direct(bed, ana.id, conv, "uno")
    await send_direct(bed, ben.id, conv, "dos")
    listeners = bed.h.app.state.identity.listeners
    for _ in range(2):  # idempotent
        async with bed.sm() as s:
            for listener in listeners:
                await listener.on_account_deleted(s, ana.id, bed.now)
            await s.commit()
    assert await bed.scalar("SELECT count(*) FROM chat_conversations") == 0
    assert await message_count(bed) == 0
    assert (await ben.get(f"/conversations/{conv}")).status_code in (404, 410)
    assert (await ben.get("/conversations")).json()["items"] == []


async def _report(who: ApiUser, kind: str, target_id: Any, category: str = "harassment") -> Any:
    return await who.post(
        "/reports",
        {
            "target": {"kind": kind, "id": str(target_id)},
            "category": category,
            "operationId": str(uuid.uuid4()),
        },
    )


async def test_reporting_a_conversation_stores_only_the_interaction_reference(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    marker = "CONTENIDO-NO-DEBE-COPIARSE"
    await send_direct(bed, ben.id, conv, marker)
    r = await _report(ana, "conversation", conv)
    assert r.status_code == 201, r.text
    kinds = [e.kind for e in await bed.sql("SELECT kind FROM moderation_evidence")]
    assert "message_snapshot" not in kinds and "interaction_reference" in kinds
    assert marker not in str(await bed.sql("SELECT content FROM moderation_evidence"))
    report = (await bed.sql("SELECT target_kind, reported_account_id FROM moderation_reports"))[0]
    assert report.target_kind == "conversation" and report.reported_account_id == ben.id
    assert (await send(ben, conv, "sigo")).status_code == 201  # a report changes nothing


async def test_reporting_a_message_captures_only_that_message_as_sensitive_evidence(
    bed: Bed,
) -> None:
    ana, ben, conv = await connected(bed)
    await send_direct(bed, ben.id, conv, "BEFORE-MARKER")
    bad = await send_direct(bed, ben.id, conv, "mensaje denunciado")
    await send_direct(bed, ben.id, conv, "AFTER-MARKER")
    await send_direct(bed, ana.id, conv, "OWN-MARKER")
    r = await _report(ana, "message", bad.message.id, "abusive_behaviour")
    assert r.status_code == 201, r.text
    rows = await bed.sql("SELECT kind, content, sensitive FROM moderation_evidence ORDER BY kind")
    snap = [e for e in rows if e.kind == "message_snapshot"]
    assert len(snap) == 1 and snap[0].sensitive is True
    assert snap[0].content["body"] == "mensaje denunciado" and snap[0].content["seq"] == 2
    assert set(snap[0].content) == {"messageId", "seq", "sentAt", "body"}
    assert snap[0].content["messageId"] == str(bad.message.id)
    for other in ("BEFORE-MARKER", "AFTER-MARKER", "OWN-MARKER"):
        assert other not in str(rows)
    ref = next(e for e in rows if e.kind == "interaction_reference")
    assert ref.content["interaction"] == "message"
    assert (await _report(ana, "message", bad.message.id, "abusive_behaviour")).status_code in (
        200,
        201,
    )
    assert (
        await bed.scalar("SELECT count(*) FROM moderation_evidence WHERE kind = 'message_snapshot'")
        == 1
    )


async def test_only_a_message_the_other_person_sent_me_can_be_reported(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    zoe = await make_api_person(
        bed, "zoe@example.com", "Zoe", gender="woman", genders=("man",), cupid=True, seeking=False
    )
    mine = await send_direct(bed, ana.id, conv, "mío")
    theirs = await send_direct(bed, ben.id, conv, "suyo")
    answers = []
    for who, target in (
        (ana, mine.message.id),
        (zoe, theirs.message.id),
        (ana, uuid.uuid4()),
        (ben, theirs.message.id),
    ):
        r = await _report(who, "message", target)
        assert r.status_code == 404, (r.status_code, r.text)
        answers.append((r.json()["code"], r.json()["detail"]))
    assert len(set(answers)) == 1
    assert (await _report(zoe, "conversation", conv)).status_code == 404
    assert await bed.scalar("SELECT count(*) FROM moderation_evidence") == 0
    assert (await _report(ana, "message", theirs.message.id)).status_code == 201


async def test_the_categories_offer_conversation_and_message_for_people_not_for_photos(
    bed: Bed,
) -> None:
    ana, _ben, _conv = await connected(bed)
    items = {c["id"]: c for c in (await ana.get("/reports/categories")).json()}
    for category in ("harassment", "threats", "scam", "spam", "underage", "other"):
        assert {"conversation", "message"} <= set(items[category]["targets"]), category
    assert items["inappropriate_photos"]["targets"] == ["photo"]


async def test_a_finished_chat_can_still_be_reported_for_a_while_then_not(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    sent = await send_direct(bed, ben.id, conv, "último")
    await ana.post(f"/matches/{conv}/end", {"operationId": str(uuid.uuid4())})
    assert (await _report(ana, "message", sent.message.id)).status_code == 201
    resolver = ChatTargetResolver()
    ref = TargetRef(kind=TargetKind.CONVERSATION, id=uuid.UUID(conv))
    async with bed.sm() as s:
        soon = await resolver.resolve(s, ana.id, ref, bed.now + timedelta(days=29))
        late = await resolver.resolve(s, ana.id, ref, bed.now + timedelta(days=31))
        stranger = await resolver.resolve(s, uuid.uuid4(), ref, bed.now)
    assert soon is not None and soon.live is False and soon.account_id == ben.id
    assert late is None and stranger is None
