"""Restrictions and suspensions applied through the central policy: effects in every module."""

import uuid

import pytest

from cupid_api.modules.safety.application.policy import safety_of
from cupid_api.modules.safety.domain.vocabulary import Capability, RestrictionKind
from tests.connections.factory import (
    api_pair,
    decide_as,
    matched_opp,
    matches,
    opp_row,
    part_state,
)
from tests.matchmaking.helpers import Bed
from tests.safety.helpers import lift, reconcile, restrict

pytestmark = pytest.mark.db


async def _in_index(bed: Bed, account: uuid.UUID) -> bool:
    return bool(
        await bed.scalar(
            "SELECT count(*) FROM matchmaking_candidates WHERE account_id = :a", a=account
        )
    )


async def test_discover_restriction_removes_the_person_from_the_engine_and_back(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    assert await _in_index(bed, ana.id)
    rid = await restrict(bed, ana.id, RestrictionKind.DISCOVER)
    assert not await _in_index(bed, ana.id)
    assert (await bed.pair_status(ana.id, ben.id)) is None or (
        await bed.pair_status(ana.id, ben.id)
    ).status == "invalidated"
    # Her open opportunity is PAUSED, not closed: neither person is served it.
    for user in (ana, ben):
        gone = await user.get(f"/recommendations/{opp.rec[user.id]}")
        assert gone.status_code == 410
    assert (await opp_row(bed, opp.id)).status == "open"
    assert (await ana.get("/recommendations")).json()["eligibility"] == "restricted"
    assert (await ben.get("/recommendations")).json()["items"] == []
    # Revoked: back in the index and the opportunity is served again.
    assert await lift(bed, rid)
    assert await _in_index(bed, ana.id)
    assert (await ana.get(f"/recommendations/{opp.rec[ana.id]}")).status_code == 200
    assert (await ben.get(f"/recommendations/{opp.rec[ben.id]}")).status_code == 200


async def test_decisions_need_contact_and_a_restricted_person_cannot_decide(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    await restrict(bed, ana.id, RestrictionKind.CONTACT)
    r = await ana.post(
        f"/recommendations/{opp.rec[ana.id]}/decision",
        {"decision": "interested", "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 403 and r.json()["code"] == "capability_restricted"
    # Ben cannot decide either: the recommendation is paused for him (generic 410).
    r = await ben.post(
        f"/recommendations/{opp.rec[ben.id]}/decision",
        {"decision": "interested", "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 410 and r.json()["code"] == "recommendation_unavailable"
    assert (await part_state(bed, opp.rec[ben.id])).state == "pending"


async def test_contact_restriction_makes_the_match_restricted_not_ended(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    await decide_as(bed, opp, ana.id)
    match_id = (await decide_as(bed, opp, ben.id)).match_id
    rid = await restrict(bed, ana.id, RestrictionKind.CONTACT)
    mine = (await ana.get(f"/matches/{match_id}")).json()
    theirs = (await ben.get(f"/matches/{match_id}")).json()
    assert mine["status"] == "restricted" and mine["person"] is None
    assert theirs["status"] == "unavailable" and theirs["person"] is None  # never says why
    (row,) = await matches(bed)
    assert row.status == "active" and row.end_reason is None  # NOT ended
    assert (await ana.get("/matches")).json()["items"] == []
    assert await lift(bed, rid)
    assert (await ana.get(f"/matches/{match_id}")).json()["status"] == "active"
    assert (await ben.get(f"/matches/{match_id}")).json()["status"] == "active"


async def test_a_restriction_never_reopens_what_a_block_closed(bed: Bed) -> None:
    from tests.safety.helpers import block_by_account

    opp, match_id = await matched_opp(bed)
    await block_by_account(bed, opp.low, opp.high)
    rid = await restrict(bed, opp.low, RestrictionKind.CONTACT)
    assert await lift(bed, rid)
    (row,) = await matches(bed)
    assert row.id == match_id and row.status == "ended" and row.end_reason == "safety"


async def test_expiry_needs_no_job_and_reconcile_only_does_the_bookkeeping(bed: Bed) -> None:
    ana = await bed.person("Ana")
    await restrict(bed, ana, RestrictionKind.EVALUATE, hours=2)
    async with bed.sm() as s:
        assert not (await safety_of(s, ana, bed.now)).allows(Capability.EVALUATE)
    bed.h.clock.advance(hours=3)
    async with bed.sm() as s:  # no job ran: the read already treats it as over
        assert (await safety_of(s, ana, bed.now)).allows(Capability.EVALUATE)
    assert await bed.scalar("SELECT status FROM account_restrictions") == "active"
    assert await reconcile(bed) == 1
    assert await bed.scalar("SELECT status FROM account_restrictions") == "expired"
    assert await reconcile(bed) == 0  # idempotent
    assert (
        await bed.scalar("SELECT count(*) FROM safety_events WHERE kind='restriction_expired'") == 1
    )


async def test_expiry_brings_a_person_back_to_the_index_through_reconcile(bed: Bed) -> None:
    ana = await bed.person("Ana")
    await restrict(bed, ana, RestrictionKind.DISCOVER, hours=1)
    assert not await _in_index(bed, ana)
    bed.h.clock.advance(hours=2)
    await reconcile(bed)
    assert await _in_index(bed, ana)


async def test_simultaneous_restrictions_are_a_union_and_lifting_one_keeps_the_other(
    bed: Bed,
) -> None:
    ana = await bed.person("Ana")
    publish = await restrict(bed, ana, RestrictionKind.PUBLISH)
    evaluate = await restrict(bed, ana, RestrictionKind.EVALUATE, hours=24)
    async with bed.sm() as s:
        state = await safety_of(s, ana, bed.now)
    assert state.denied == {Capability.PUBLISH, Capability.EVALUATE} and not state.suspended
    assert await lift(bed, publish)
    async with bed.sm() as s:
        state = await safety_of(s, ana, bed.now)
    assert state.denied == {Capability.EVALUATE}
    assert not await lift(bed, publish)  # already gone: no effect, no error
    bed.h.clock.advance(hours=25)
    async with bed.sm() as s:
        assert (await safety_of(s, ana, bed.now)).denied == frozenset()
    assert evaluate


async def test_contact_takes_discover_with_it_and_suspension_everything(bed: Bed) -> None:
    ana, other = await bed.person("Ana"), await bed.person("Ben", gender="man", genders=("woman",))
    await restrict(bed, ana, RestrictionKind.CONTACT)
    async with bed.sm() as s:
        assert (await safety_of(s, ana, bed.now)).denied == {
            Capability.CONTACT,
            Capability.DISCOVER,
        }
    await restrict(bed, other, RestrictionKind.SUSPENSION)
    async with bed.sm() as s:
        state = await safety_of(s, other, bed.now)
    assert state.suspended and state.denied == frozenset(Capability)
    assert not await _in_index(bed, other)


async def test_suspension_revokes_every_session(bed: Bed) -> None:
    ana, _ben, _opp = await api_pair(bed)
    assert (await ana.get("/me/profile")).status_code == 200
    await restrict(bed, ana.id, RestrictionKind.SUSPENSION)
    assert (await ana.get("/me/profile")).status_code == 401  # the session is gone
    bed.h.clock.advance(minutes=1)
    assert (
        await bed.scalar(
            "SELECT count(*) FROM auth_sessions WHERE account_id = :a AND revoked_at IS NULL",
            a=ana.id,
        )
        == 0
    )


async def test_a_suspended_person_is_gone_for_everyone_without_being_named(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    await restrict(bed, ana.id, RestrictionKind.SUSPENSION)
    gone = await ben.get(f"/recommendations/{opp.rec[ben.id]}")
    assert gone.status_code == 410 and gone.json()["code"] == "recommendation_unavailable"
    assert (await opp_row(bed, opp.id)).status == "open"  # paused: a lifted suspension restores it
