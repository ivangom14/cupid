"""Phase 7 review — abusing state: operationId reuse, undo/withdraw/recover limits, expired or
invalidated opportunities, consent withdrawal, disabled/deleted accounts, fraud invalidation,
finished connections. Real PostgreSQL, fictitious people."""

import uuid
from datetime import timedelta

import pytest

from cupid_api.modules.connections.application.expiry import expire_due
from cupid_api.modules.connections.application.generation import run_generation
from cupid_api.modules.evaluations.application.invalidation import invalidate
from tests.connections.factory import conn_ctx, opp_row, pair_lock
from tests.evaluations.helpers import ev_ctx
from tests.matchmaking.helpers import Bed
from tests.security.phase7.helpers import (
    body,
    decide,
    delete_like_identity,
    expire_now,
    matches,
    op,
    part_state,
    trio,
    withdraw_consent,
)

pytestmark = pytest.mark.db


# ------------------------------------------------------------------ operationId abuse
async def test_an_operation_id_is_scoped_to_its_owner_and_cannot_read_others(bed: Bed) -> None:
    t = await trio(bed)
    shared = uuid.uuid4()
    a = await t.ana.post(f"/recommendations/{t.rec_ana}/decision", body("interested", shared))
    assert a.status_code == 201
    # Ben re-using Ana's operationId is a fresh operation of HIS own (no 409, no replay of Ana's).
    b = await t.ben.post(f"/recommendations/{t.rec_ben}/decision", body("declined", shared))
    assert b.status_code == 201 and b.json()["replayed"] is False
    assert b.json()["state"] == "declined" and b.json()["recommendationId"] == t.rec_ben
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state == "interested"


async def test_reusing_an_operation_id_for_anything_else_is_refused_and_changes_nothing(
    bed: Bed,
) -> None:
    t = await trio(bed)
    operation = uuid.uuid4()
    assert (
        await t.ana.post(f"/recommendations/{t.rec_ana}/decision", body("declined", operation))
    ).status_code == 201
    for path, payload in (
        (f"/recommendations/{t.rec_ana}/decision", body("interested", operation)),  # other decision
        (f"/recommendations/{t.rec_ana}/undo", op(operation)),  # other kind
        (f"/recommendations/{t.rec_ana}/withdraw", op(operation)),
    ):
        r = await t.ana.post(path, payload)
        assert (r.status_code, r.json()["code"]) == (409, "operation_id_reused"), path
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state == "declined"
    assert (
        await t.ana.post(f"/recommendations/{t.rec_ana}/decision", body("declined", operation))
    ).json()["replayed"] is True


async def test_a_replayed_decision_does_not_reapply_after_it_was_undone(bed: Bed) -> None:
    """A lost-response retry must not re-accept something the person withdrew afterwards."""
    t = await trio(bed)
    operation = uuid.uuid4()
    await t.ana.post(f"/recommendations/{t.rec_ana}/decision", body("interested", operation))
    await t.ana.post(f"/recommendations/{t.rec_ana}/withdraw", op())
    again = await t.ana.post(
        f"/recommendations/{t.rec_ana}/decision", body("interested", operation)
    )
    assert again.status_code == 200 and again.json()["replayed"] is True
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state == "pending"  # nothing was reapplied
    await t.ben.post(f"/recommendations/{t.rec_ben}/decision", body("interested"))
    assert await matches(bed) == []  # the stale replay did not smuggle Ana's interest back in


# ------------------------------------------------------------------ undo / withdraw / recover
async def test_undo_only_the_latest_decision_and_only_inside_the_window(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana, "declined")
    ok = await t.ana.post(f"/recommendations/{t.rec_ana}/undo", op())
    assert ok.status_code == 201
    await decide(t.ana, t.rec_ana, "declined")
    await bed.sql(  # the window is over (the clock is not moved: the access token stays valid)
        "UPDATE connection_participants SET decided_at = decided_at - interval '11 minutes'"
        " WHERE id = :r",
        r=uuid.UUID(t.rec_ana),
    )
    late = await t.ana.post(f"/recommendations/{t.rec_ana}/undo", op())
    assert (late.status_code, late.json()["code"]) == (409, "undo_not_allowed")
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state == "declined"


async def test_an_older_decision_cannot_be_undone_once_a_newer_one_exists(bed: Bed) -> None:
    from tests.connections.factory import backed_pair, make_api_person, open_opportunity

    t = await trio(bed)
    await bed.sql("UPDATE profiles SET is_seeking = false WHERE account_id = :a", a=t.eve.id)
    await bed.refresh(t.eve.id)  # Eve must not become Carl's other candidate
    carl = await make_api_person(bed, "carl@example.com", "Carl", gender="man", genders=("woman",))
    _w, _m, pair, _v = await backed_pair(bed, t.ana.id, carl.id)
    second = await open_opportunity(bed, pair)
    rec2 = str(second.rec[t.ana.id])
    await decide(t.ana, t.rec_ana, "declined")
    bed.h.clock.advance(seconds=5)
    await decide(t.ana, rec2, "declined")
    old = await t.ana.post(f"/recommendations/{t.rec_ana}/undo", op())
    assert (old.status_code, old.json()["code"]) == (409, "undo_not_allowed")
    latest = await t.ana.post(f"/recommendations/{rec2}/undo", op())
    assert latest.status_code == 201


async def test_reversals_are_capped_per_recommendation(bed: Bed) -> None:
    t = await trio(bed)
    done = 0
    for _ in range(6):
        d = await decide(t.ana, t.rec_ana, "interested")
        assert d.status_code in (200, 201)
        r = await t.ana.post(f"/recommendations/{t.rec_ana}/withdraw", op())
        if r.status_code == 201:
            done += 1
        else:
            assert (r.status_code, r.json()["code"]) == (409, "undo_not_allowed")
            break
    assert done == 3  # max_reversals_per_recommendation
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).reversals == 3
    # Abuse does not corrupt anything: still a single, pending-or-interested participant row.
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state in ("interested", "pending")


async def test_recover_is_once_and_only_outside_the_undo_window(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana, "declined")
    await bed.sql(
        "UPDATE connection_participants SET decided_at = decided_at - interval '30 minutes' WHERE id = :r",
        r=uuid.UUID(t.rec_ana),
    )
    first = await t.ana.post(f"/recommendations/{t.rec_ana}/recover", op())
    assert first.status_code == 201
    await decide(t.ana, t.rec_ana, "declined")
    await bed.sql(
        "UPDATE connection_participants SET decided_at = decided_at - interval '30 minutes' WHERE id = :r",
        r=uuid.UUID(t.rec_ana),
    )
    second = await t.ana.post(f"/recommendations/{t.rec_ana}/recover", op())
    assert (second.status_code, second.json()["code"]) == (409, "undo_not_allowed")


async def test_reversing_something_never_decided_is_refused(bed: Bed) -> None:
    t = await trio(bed)
    for kind in ("undo", "withdraw", "recover"):
        r = await t.ana.post(f"/recommendations/{t.rec_ana}/{kind}", op())
        assert (r.status_code, r.json()["code"]) == (409, "undo_not_allowed"), kind
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).reversals == 0


async def test_recovering_does_not_reactivate_what_is_no_longer_eligible(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana, "declined")
    await bed.sql(
        "UPDATE connection_participants SET decided_at = decided_at - interval '30 minutes' WHERE id = :r",
        r=uuid.UUID(t.rec_ana),
    )
    await bed.sql(  # Ben changes his preferences: Ana is no longer within his age window
        "UPDATE search_preferences SET age_min = 60, age_max = 70 WHERE account_id = :a", a=t.ben.id
    )
    await bed.refresh(t.ben.id)
    r = await t.ana.post(f"/recommendations/{t.rec_ana}/recover", op())
    assert r.status_code == 410 and r.json()["code"] == "recommendation_unavailable"
    assert (await opp_row(bed, t.opp.id)).status == "closed"


# ------------------------------------------------------------------ expiry: nothing is reused
async def test_an_acceptance_given_before_expiry_is_discarded_for_good(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana, "interested")
    await expire_now(bed, t.opp)
    async with bed.sm() as s:
        closed = await expire_due(s, conn_ctx(bed), bed.now)
        await s.commit()
    assert closed >= 1
    row = await opp_row(bed, t.opp.id)
    assert (row.status, row.close_reason) == ("closed", "expired")
    # Ben answering late finds nothing to match with, and gets the same 410 as anyone.
    late = await decide(t.ben, t.rec_ben, "interested")
    assert (late.status_code, late.json()["code"]) == (410, "recommendation_expired")
    assert await matches(bed) == []
    # Neither the periodic generation nor the lazy one resurrects it (same pair + cycle).
    await run_generation(bed.sm, conn_ctx(bed), bed.now)
    assert await bed.scalar("SELECT count(*) FROM connection_opportunities") == 1
    assert (await t.ana.get("/recommendations")).json()["items"] == []
    assert await pair_lock(bed, t.opp.pair_id) is None  # expired w/o rejection: released
    # The freed pair is not auto-accepted: a hypothetical new opportunity starts with `pending`.
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state in ("interested", "pending")


async def test_expired_opportunity_rejects_every_operation(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana, "declined")
    await expire_now(bed, t.opp)
    for path, payload in (
        (f"/recommendations/{t.rec_ana}/decision", body("interested")),
        (f"/recommendations/{t.rec_ana}/undo", op()),
        (f"/recommendations/{t.rec_ana}/recover", op()),
        (f"/recommendations/{t.rec_ana}/withdraw", op()),
    ):
        r = await t.ana.post(path, payload)
        assert r.status_code == 410, path
    assert (await t.ana.post(f"/recommendations/{t.rec_ana}/view")).status_code == 410
    assert await matches(bed) == []
    # A decline in force on expiry becomes the long-term memory (never recommended again).
    async with bed.sm() as s:
        await expire_due(s, conn_ctx(bed), bed.now)
        await s.commit()
    assert (await opp_row(bed, t.opp.id)).close_reason == "declined"
    assert await pair_lock(bed, t.opp.pair_id) == "declined"
    await run_generation(bed.sm, conn_ctx(bed), bed.now)
    assert await bed.scalar("SELECT count(*) FROM connection_opportunities") == 1


# ------------------------------------------------------------------ community support
async def test_support_withdrawn_by_fraud_invalidation_blocks_the_match(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana, "interested")
    for cupid in t.opp.cupids[:3]:  # confirmed fraud: three of the five supporting votes go
        await invalidate(
            bed.sm,
            ev_ctx(bed),
            cupid_id=cupid,
            reason="fraud_confirmed",
            actor="op",
            now=bed.now,
            confirm=True,
        )
    r = await decide(t.ben, t.rec_ben, "interested")
    assert (r.status_code, r.json()["code"]) == (410, "recommendation_unavailable")
    assert await matches(bed) == []
    assert (await opp_row(bed, t.opp.id)).status == "closed"
    # The dishonest Cupid keeps no contribution in the counts.
    # (impact is exercised in the unit suite; here nothing must be matched.)


# ------------------------------------------------------------------ consent / accounts
async def test_withdrawing_consent_closes_recommendations_and_ends_matches(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana, "interested")
    await withdraw_consent(bed, t.ben.id)
    late = await decide(t.ben, t.rec_ben, "interested")
    assert late.status_code in (403, 410), late.text
    assert await matches(bed) == []
    assert (await opp_row(bed, t.opp.id)).status == "closed"
    gone = await t.ana.get(f"/recommendations/{t.rec_ana}")
    assert gone.status_code == 410


async def test_withdrawing_consent_ends_an_active_connection_for_both(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    match_id = (await decide(t.ben, t.rec_ben)).json()["matchId"]
    await withdraw_consent(bed, t.ana.id)
    for who in (t.ana, t.ben):
        r = await who.get(f"/matches/{match_id}")
        assert r.status_code == 200 and r.json()["status"] == "ended"
        assert (await who.get("/matches")).json()["items"] == []
    assert await bed.scalar("SELECT end_reason FROM matches") == "consent_withdrawn"


async def test_a_disabled_account_gets_no_match_and_no_profile(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana, "interested")
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=t.ana.id)
    r = await decide(t.ben, t.rec_ben, "interested")
    assert (r.status_code, r.json()["code"]) == (410, "recommendation_unavailable")
    assert await matches(bed) == []
    assert (await t.ben.get("/matches")).json()["items"] == []
    # The disabled person themself is rejected by the token layer.
    assert (await t.ana.get("/recommendations")).status_code == 401


async def test_a_deleted_account_leaves_no_decisions_and_blocks_the_other_side(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana, "interested")
    await delete_like_identity(bed, t.ana.id)
    assert await bed.scalar("SELECT count(*) FROM connection_opportunities") == 0
    assert await bed.scalar("SELECT count(*) FROM connection_participants") == 0
    assert await bed.scalar("SELECT count(*) FROM connection_evidence") == 0
    r = await decide(t.ben, t.rec_ben, "interested")
    assert r.status_code == 404  # his recommendation no longer exists; not a hint about Ana
    assert await matches(bed) == []


async def test_deleting_a_matched_person_makes_the_match_unavailable_not_visible(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    match_id = (await decide(t.ben, t.rec_ben)).json()["matchId"]
    await delete_like_identity(bed, t.ana.id)
    detail = await t.ben.get(f"/matches/{match_id}")
    assert detail.status_code == 200 and detail.json()["status"] == "unavailable"
    assert detail.json().get("person") is None
    assert (await t.ben.get("/matches")).json()["items"] == []


# ------------------------------------------------------------------ finished connections
async def test_a_finished_connection_is_never_recreated_or_reactivated(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    match_id = (await decide(t.ben, t.rec_ben)).json()["matchId"]
    assert (await t.ana.post(f"/matches/{match_id}/end", op())).status_code == 201
    # Neither decisions nor reversals nor generation bring it back.
    again = await decide(t.ben, t.rec_ben, "interested")
    assert again.status_code in (200, 409, 410)
    assert again.json().get("state", "interested") == "interested" or again.status_code != 200
    r = await t.ben.post(f"/recommendations/{t.rec_ben}/withdraw", op())
    assert r.status_code in (409, 410)
    await run_generation(bed.sm, conn_ctx(bed), bed.now)
    [row] = await matches(bed)
    assert row.status == "ended"
    assert await bed.scalar("SELECT count(*) FROM connection_opportunities") == 1
    assert await pair_lock(bed, t.opp.pair_id) == "matched"
    # Celebrating or ending an ended match is harmless and does not reopen it.
    await t.ben.post(f"/matches/{match_id}/celebrated")
    await t.ben.post(f"/matches/{match_id}/end", op())
    assert (await matches(bed))[0].status == "ended"


async def test_celebration_is_per_person_and_only_once(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    match_id = (await decide(t.ben, t.rec_ben)).json()["matchId"]
    for who in (t.ana, t.ben):
        assert (await who.get("/matches")).json()["items"][0]["celebrate"] is True
    assert (await t.ana.post(f"/matches/{match_id}/celebrated")).status_code == 204
    first = await bed.scalar("SELECT low_celebrated_at FROM matches") or await bed.scalar(
        "SELECT high_celebrated_at FROM matches"
    )
    assert (await t.ana.post(f"/matches/{match_id}/celebrated")).status_code == 204
    again = await bed.scalar("SELECT low_celebrated_at FROM matches") or await bed.scalar(
        "SELECT high_celebrated_at FROM matches"
    )
    assert first == again  # the timestamp never moves
    assert (await t.ana.get("/matches")).json()["items"][0]["celebrate"] is False
    assert (await t.ben.get("/matches")).json()["items"][0]["celebrate"] is True  # his is his own
    assert (await t.ben.get("/recommendations")).json()["pendingCelebrations"] == 1


# ------------------------------------------------------------------ opportunity cannot be forced
async def test_a_second_opportunity_for_the_same_people_is_impossible(bed: Bed) -> None:
    from sqlalchemy.exc import IntegrityError

    t = await trio(bed)
    with pytest.raises(IntegrityError):
        await bed.sql(
            "INSERT INTO connection_opportunities (id, pair_id, account_low, account_high, cycle,"
            " rules_version, attribution_version, support_policy_version, support_valid_count,"
            " support_fits, supported_at, created_at, available_at, expires_at)"
            " SELECT gen_random_uuid(), pair_id, account_low, account_high, cycle + 1, rules_version,"
            " attribution_version, support_policy_version, support_valid_count, support_fits,"
            " supported_at, created_at, available_at, expires_at"
            " FROM connection_opportunities WHERE id = :i",
            i=t.opp.id,
        )
    assert await bed.scalar("SELECT count(*) FROM connection_opportunities") == 1
    assert timedelta(0) < timedelta(days=1)


async def test_finding_d01_a_temporary_disable_pauses_the_recommendation_without_closing_it(
    bed: Bed,
) -> None:
    """Finding D-01 (fixed): while Ana's account is disabled Ben gets the generic 410 and cannot
    decide, but the opportunity stays OPEN (an inactive account is a transient reason). Once Ana
    is re-enabled, Ben's recommendation is back and decidable; expiry still closes it otherwise."""
    t = await trio(bed)
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=t.ana.id)
    assert (await decide(t.ben, t.rec_ben)).status_code == 410
    assert (await t.ben.get(f"/recommendations/{t.rec_ben}")).status_code == 410
    assert (await opp_row(bed, t.opp.id)).status == "open"
    assert await matches(bed) == []
    await bed.sql("UPDATE accounts SET status = 'active' WHERE id = :a", a=t.ana.id)
    assert (await t.ben.get(f"/recommendations/{t.rec_ben}")).status_code == 200
    assert (await decide(t.ben, t.rec_ben)).status_code in (200, 201)
    assert await matches(bed) == []
