"""A Cupid blocks a person of a pair: the safety exit (no vote), pairs and assignments."""

import uuid
from datetime import date
from typing import Any

import pytest

from cupid_api.modules.safety.application.ports import TargetRef
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind, TargetKind
from tests.evaluations.helpers import cupid, one_pair, vote
from tests.matchmaking.helpers import Bed, write_photo_files
from tests.safety.helpers import block_body, block_by_account, block_handle, restrict, unblock

pytestmark = pytest.mark.db


async def _api_cupid_with_pair(bed: Bed) -> tuple[Any, dict[str, Any], uuid.UUID, uuid.UUID]:
    ana = await bed.person("Ana", born=date(1992, 3, 10))
    ben = await bed.person("Ben", gender="man", genders=("woman",), born=date(1991, 5, 2))
    bed.config(on_demand_seeds=0)
    await bed.generate()
    cupid_user = await bed.api_user("cupido@example.com", "Cupido")
    item = (await cupid_user.request(1)).json()["items"][0]
    return cupid_user, item, ana, ben


def _member_id(bed_people: dict[str, uuid.UUID], name: str) -> uuid.UUID:
    return bed_people[name]


async def test_block_from_the_pair_is_a_safety_exit_without_a_vote(bed: Bed) -> None:
    cupid_user, item, ana, ben = await _api_cupid_with_pair(bed)
    r = await cupid_user.post(
        "/safety/blocks", block_body("assignment_member", uuid.UUID(item["id"]), side="a")
    )
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "cupid_pair" and r.json()["person"]["firstName"] in ("Ana", "Ben")
    (row,) = await bed.assignments(cupid_user.id)
    assert row.status == "released" and row.close_reason == "safety_exit"
    assert await bed.scalar("SELECT count(*) FROM evaluations") == 0  # no vote, ever
    assert await bed.scalar("SELECT count(*) FROM safety_events WHERE kind='safety_exit'") == 1
    # The pair stays valid for OTHER Cupids (the Cupid blocked a person, not the pair).
    pair = await bed.pair_status(ana, ben)
    assert pair is not None and pair.status == "active"
    # ...but this Cupid never gets it again.
    again = (await cupid_user.request(5)).json()
    assert all(i["id"] != item["id"] for i in again["items"])
    assert again["items"] == []
    # Both pair members stay hidden from this Cupid: the blocked one by the block.
    blocked = (await cupid_user.get("/safety/blocks")).json()["items"]
    assert len(blocked) == 1


async def test_the_side_picks_the_member_and_a_bad_side_is_a_404(bed: Bed) -> None:
    cupid_user, item, _ana, _ben = await _api_cupid_with_pair(bed)
    # `a` is the member shown first, `b` the second one.
    first = item["first"]["firstName"]
    r = await cupid_user.post(
        "/safety/blocks", block_body("assignment_member", uuid.UUID(item["id"]), side="a")
    )
    assert r.json()["person"]["firstName"] == first
    # Someone else's assignment and a random id are the same 404.
    other = await bed.api_user("otro@example.com", "Otro")
    r = await other.post(
        "/safety/blocks", block_body("assignment_member", uuid.UUID(item["id"]), side="b")
    )
    assert r.status_code == 404 and r.json()["code"] == "target_not_found"
    r = await other.post("/safety/blocks", block_body("assignment_member", uuid.uuid4(), side="b"))
    assert r.status_code == 404
    # `assignment_member` without a side cannot resolve.
    r = await cupid_user.post(
        "/safety/blocks", block_body("assignment_member", uuid.UUID(item["id"]))
    )
    assert r.status_code == 404


async def test_a_finished_assignment_can_still_be_blocked_within_the_window(bed: Bed) -> None:
    await one_pair(bed)
    voter = await cupid(bed, "Voter")
    got = await bed.assign(voter, 1)
    item = got.items[0]
    await vote(bed, voter, item.assignment.id, "fit")
    ref = TargetRef(kind=TargetKind.ASSIGNMENT_MEMBER, id=item.assignment.id, side="a")
    result = await block_handle(bed, voter, ref)
    assert result.created
    # The vote that was already cast is history: untouched.
    assert await bed.scalar("SELECT count(*) FROM evaluations WHERE status = 'valid'") == 1
    (row,) = await bed.assignments(voter)
    assert row.status == "completed"  # not rewritten into a safety exit
    # Past the 30-day window the handle is gone (same 404).
    bed.h.clock.advance(days=31)
    from cupid_api.modules.safety.domain.errors import SafetyError

    with pytest.raises(SafetyError) as caught:
        await block_handle(bed, voter, ref)
    assert caught.value.code.value == "target_not_found"


async def test_blocking_between_the_two_members_invalidates_their_pair_for_good(bed: Bed) -> None:
    woman, man, _pair_id = await one_pair(bed)
    voter = await cupid(bed, "Voter")
    item = (await bed.assign(voter, 1)).items[0]
    await block_by_account(bed, woman, man)
    pair = await bed.pair_status(woman, man)
    assert pair.status == "invalidated" and pair.invalid_reason == "blocked"
    (row,) = await bed.assignments(voter)
    assert row.status == "invalidated" and item.assignment.id == row.id
    # Neither generation nor a profile refresh brings the pair back.
    await bed.generate()
    await bed.refresh(woman)
    await bed.refresh(man)
    pair = await bed.pair_status(woman, man)
    assert pair.status == "invalidated"
    # Unblocking does not revive it: the cool-down (90 days) still bars the pair.
    block_id = await bed.scalar("SELECT id FROM user_blocks")
    await unblock(bed, woman, block_id)
    await bed.generate()
    await bed.refresh(woman)
    assert (await bed.pair_status(woman, man)).status == "invalidated"


async def test_selection_never_hands_out_a_pair_with_a_blocked_member(bed: Bed) -> None:
    woman, man, _pair_id = await one_pair(bed)
    voter = await cupid(bed, "Voter")
    await block_by_account(bed, voter, man)  # the Cupid blocked one member
    assert (await bed.assign(voter, 3)).items == []
    other = await cupid(bed, "Other")
    assert len((await bed.assign(other, 3)).items) == 1  # everybody else still gets the pair
    # The blocked person, as a Cupid, does not get pairs with the blocker either.
    await block_by_account(bed, woman, voter)
    assert (await bed.assign(voter, 3)).items == []


async def test_a_vote_on_an_assignment_with_a_blocked_member_is_refused(bed: Bed) -> None:
    from cupid_api.modules.matchmaking.application import errors as mm_err

    _woman, man, _pair_id = await one_pair(bed)
    voter = await cupid(bed, "Voter")
    item = (await bed.assign(voter, 1)).items[0]
    # A block committed behind the back of the listener (e.g. a late replica): the vote itself
    # re-checks the policy in its own transaction.
    await bed.sql(
        "INSERT INTO user_blocks (id, blocker_id, blocked_id, source, policy_version)"
        " VALUES (gen_random_uuid(), :a, :b, 'profile', 'saf-1')",
        a=voter,
        b=man,
    )
    with pytest.raises(mm_err.AssignmentError) as caught:
        await vote(bed, voter, item.assignment.id, "fit")
    assert caught.value.status == 410
    assert await bed.scalar("SELECT count(*) FROM evaluations") == 0


async def test_assignment_photo_urls_stop_working_once_blocked(bed: Bed) -> None:
    cupid_user, item, _ana, _ben = await _api_cupid_with_pair(bed)
    await write_photo_files(bed)
    urls = [p["urls"]["full"] for m in (item["first"], item["second"]) for p in m["photos"]]
    assert urls
    for u in urls:
        assert (await bed.h.client.get(u)).status_code == 200
    r = await cupid_user.post(
        "/safety/blocks", block_body("assignment_member", uuid.UUID(item["id"]), side="a")
    )
    assert r.status_code == 201
    # The assignment is closed AND the policy is re-read on every request: every URL is a 404.
    for u in urls:
        assert (await bed.h.client.get(u)).status_code == 404


async def test_photo_urls_stop_even_if_the_assignment_were_still_open(bed: Bed) -> None:
    """Defence in depth: with the listener out of the way, the serving path itself refuses."""
    cupid_user, item, _ana, _ben = await _api_cupid_with_pair(bed)
    await write_photo_files(bed)
    url = item["first"]["photos"][0]["urls"]["full"]
    assert (await bed.h.client.get(url)).status_code == 200
    members = await bed.sql(
        "SELECT account_low, account_high FROM matchmaking_pairs WHERE status = 'active'"
    )
    for member in members[0]:
        await bed.sql(
            "INSERT INTO user_blocks (id, blocker_id, blocked_id, source, policy_version)"
            " VALUES (gen_random_uuid(), :a, :b, 'profile', 'saf-1')",
            a=cupid_user.id,
            b=member,
        )
    assert (await bed.h.client.get(url)).status_code == 404


async def test_evaluate_restriction_closes_assignments_and_refuses_new_ones(bed: Bed) -> None:
    cupid_user, item, _ana, _ben = await _api_cupid_with_pair(bed)
    await restrict(bed, cupid_user.id, RestrictionKind.EVALUATE)
    (row,) = await bed.assignments(cupid_user.id)
    assert row.status == "withdrawn" and row.close_reason == "safety_restricted"
    for call in (
        cupid_user.get("/cupid/assignments"),
        cupid_user.request(2),
        cupid_user.get(f"/cupid/assignments/{item['id']}"),
    ):
        r = await call
        assert r.status_code == 403 and r.json()["code"] == "capability_restricted", r.text
    r = await cupid_user.post(
        f"/cupid/assignments/{item['id']}/evaluation",
        {"decision": "fit", "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 403 and r.json()["code"] == "capability_restricted"
    assert await bed.scalar("SELECT count(*) FROM evaluations") == 0
