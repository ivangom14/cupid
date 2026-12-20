"""POST/GET/DELETE /safety/blocks and the effects of a block on opportunities and matches."""

import uuid
from typing import Any

import pytest
import sqlalchemy as sa

from tests.connections.factory import (
    api_pair,
    decide_as,
    matched_opp,
    matches,
    opp_row,
    pair_lock,
    part_state,
)
from tests.matchmaking.helpers import ApiUser, Bed
from tests.safety.helpers import block_body, block_by_account, unblock

pytestmark = pytest.mark.db


async def _delete(bed: Bed, user: ApiUser, path: str) -> Any:
    return await bed.h.client.delete(f"/api/v1{path}", headers=user.headers())


async def test_block_from_a_recommendation_closes_it_for_good(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    r = await ana.post("/safety/blocks", block_body("recommendation", opp.rec[ana.id]))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["person"] == {"firstName": "Ben"} and body["source"] == "recommendation"
    assert "accountId" not in str(body) and str(ben.id) not in r.text  # never the account id
    row = await opp_row(bed, opp.id)
    assert row.status == "closed" and row.close_reason == "invalidated"
    assert row.invalid_reason == "safety"
    # Nothing can bring it back: undo/recover/decide all answer 410 on the closed opportunity.
    for path in ("undo", "recover", "withdraw"):
        r = await ana.post(
            f"/recommendations/{opp.rec[ana.id]}/{path}", {"operationId": str(uuid.uuid4())}
        )
        assert r.status_code == 410, (path, r.text)
    r = await ana.post(
        f"/recommendations/{opp.rec[ana.id]}/decision",
        {"decision": "interested", "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 410
    assert (await matches(bed)) == []


async def test_blocking_twice_is_idempotent_and_replies_200(bed: Bed) -> None:
    ana, _ben, opp = await api_pair(bed)
    first = await ana.post("/safety/blocks", block_body("recommendation", opp.rec[ana.id]))
    again = await ana.post("/safety/blocks", block_body("recommendation", opp.rec[ana.id]))
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]
    assert await bed.scalar("SELECT count(*) FROM user_blocks") == 1
    page = (await ana.get("/safety/blocks")).json()
    assert [b["id"] for b in page["items"]] == [first.json()["id"]]


async def test_unknown_foreign_and_malformed_handles_are_the_same_404(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    unknown = await ana.post("/safety/blocks", block_body("recommendation", uuid.uuid4()))
    foreign = await ana.post("/safety/blocks", block_body("recommendation", opp.rec[ben.id]))
    reserved = await ana.post("/safety/blocks", block_body("message", opp.rec[ana.id]))
    assert unknown.status_code == foreign.status_code == reserved.status_code == 404
    shape = {k: v for k, v in unknown.json().items() if k not in ("instance", "requestId")}
    for other in (foreign, reserved):
        assert {
            k: v for k, v in other.json().items() if k not in ("instance", "requestId")
        } == shape
    assert unknown.json()["code"] == "target_not_found"
    assert await bed.scalar("SELECT count(*) FROM user_blocks") == 0


async def test_incoherent_target_bodies_are_422(bed: Bed) -> None:
    ana, _ben, opp = await api_pair(bed)
    handle = opp.rec[ana.id]
    for extra in ({"side": "a"}, {"position": 1}, {"via": "match"}):
        r = await ana.post("/safety/blocks", block_body("recommendation", handle, **extra))
        assert r.status_code == 422, extra
    r = await ana.post("/safety/blocks", {**block_body("recommendation", handle), "extra": 1})
    assert r.status_code == 422


async def test_unblock_is_idempotent_private_and_restores_nothing(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    made = (await ana.post("/safety/blocks", block_body("recommendation", opp.rec[ana.id]))).json()
    # Someone else's block id and an unknown one are the same 404.
    assert (await _delete(bed, ben, f"/safety/blocks/{made['id']}")).status_code == 404
    assert (await _delete(bed, ben, f"/safety/blocks/{uuid.uuid4()}")).status_code == 404
    assert (await _delete(bed, ana, f"/safety/blocks/{made['id']}")).status_code == 204
    assert (await _delete(bed, ana, f"/safety/blocks/{made['id']}")).status_code == 204
    assert (await ana.get("/safety/blocks")).json()["items"] == []
    # Nothing came back: the opportunity stays closed and nobody got a new decision.
    row = await opp_row(bed, opp.id)
    assert row.status == "closed"
    assert (await part_state(bed, opp.rec[ana.id])).state == "pending"
    assert await pair_lock(bed, opp.pair_id) is None


async def test_block_ends_an_active_match_for_ever(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    low, high = opp.low, opp.high
    await block_by_account(bed, low, high)
    (match,) = await matches(bed)
    assert match.id == match_id
    assert match.status == "ended" and match.end_reason == "safety"
    assert await bed.scalar("SELECT count(*) FROM connection_events WHERE kind='match_ended'") == 1
    # Unblocking restores nothing and a match is never recreated for the same two people.
    block_id = await bed.scalar("SELECT id FROM user_blocks LIMIT 1")
    await unblock(bed, low, block_id)
    (match,) = await matches(bed)
    assert match.status == "ended" and match.end_reason == "safety"
    assert await bed.scalar("SELECT count(*) FROM matches") == 1


async def test_ended_match_looks_the_same_to_both_people(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    await decide_as(bed, opp, ana.id)
    receipt = await decide_as(bed, opp, ben.id)
    match_id = receipt.match_id
    assert (await ana.post("/safety/blocks", block_body("match", match_id))).status_code == 201
    mine = (await ana.get(f"/matches/{match_id}")).json()
    theirs = (await ben.get(f"/matches/{match_id}")).json()
    assert mine["status"] == theirs["status"] == "ended"
    assert mine["person"] is None and theirs["person"] is None
    assert (await ana.get("/matches")).json()["items"] == []
    assert (await ben.get("/matches")).json()["items"] == []


async def test_mutual_blocks_are_independent_and_unblock_keeps_the_other(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    a = (await ana.post("/safety/blocks", block_body("recommendation", opp.rec[ana.id]))).json()
    # Ben still holds his handle for a short window: he can block too.
    b = await ben.post("/safety/blocks", block_body("recommendation", opp.rec[ben.id]))
    assert b.status_code == 201
    assert (await ana.get("/safety/blocks")).json()["items"][0]["id"] == a["id"]
    await unblock(bed, ana.id, uuid.UUID(a["id"]))
    assert len((await ben.get("/safety/blocks")).json()["items"]) == 1
    assert await bed.scalar("SELECT count(*) FROM user_blocks WHERE status = 'active'") == 1


async def test_cannot_block_oneself_through_any_handle(bed: Bed) -> None:
    # The handle always resolves to the OTHER person; the database also forbids self-blocks.
    ana, _ben, _opp = await api_pair(bed)
    with pytest.raises(Exception, match=r"not_self|violates check"):
        await bed.sql(
            "INSERT INTO user_blocks (id, blocker_id, blocked_id, source, policy_version)"
            " VALUES (gen_random_uuid(), :a, :a, 'profile', 'saf-1')",
            a=ana.id,
        )


async def test_the_blocked_person_never_sees_who_blocked_them(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    await ana.post("/safety/blocks", block_body("recommendation", opp.rec[ana.id]))
    assert (await ben.get("/safety/blocks")).json()["items"] == []
    gone = await ben.get(f"/recommendations/{opp.rec[ben.id]}")
    assert gone.status_code == 410 and gone.json()["code"] == "recommendation_unavailable"
    # The very same answer as any other invalidation (here: the consent of the other person).
    status = (await ben.get("/safety/status")).json()
    assert status == {"suspended": False, "restricted": [], "policyVersion": "saf-1"}
    feed = (await ben.get("/recommendations")).json()
    assert feed["items"] == [] and feed["reviewed"] == []


async def test_deleting_an_account_erases_the_blocks_it_made_and_received(bed: Bed) -> None:
    """Accounts are tombstoned, so CASCADE never fires: the safety listener erases its blocks."""
    ana, ben, opp = await api_pair(bed)
    r = await ana.post("/safety/blocks", block_body("recommendation", opp.rec[ana.id]))
    assert r.status_code == 201, r.text
    async with bed.sm() as s:
        for listener in bed.h.app.state.identity.listeners:
            await listener.on_account_deleted(s, ben.id, bed.now)
        await s.commit()
    async with bed.sm() as s:
        left = await s.scalar(
            sa.text("SELECT count(*) FROM user_blocks WHERE blocked_id = :b OR blocker_id = :b"),
            {"b": ben.id},
        )
    assert left == 0
