"""Recalculation from source facts: outcomes, levels, badges, hysteresis, idempotency."""

import asyncio
import re
import uuid
from datetime import timedelta

import pytest
import sqlalchemy as sa

from cupid_api.modules.evaluations.application.invalidation import invalidate
from cupid_api.modules.reputation.application import operator
from tests.connections.factory import decide_as, make_opp
from tests.evaluations.helpers import ev_ctx
from tests.matchmaking.helpers import Bed
from tests.reputation.db.helpers import (
    account,
    badge_ids,
    cupid,
    easy_policy,
    ledger,
    outcome,
    recompute,
    rep_ctx,
    row,
)

pytestmark = pytest.mark.db


async def test_a_new_cupid_is_building_and_writes_no_history(bed: Bed) -> None:
    who = await cupid(bed)
    await recompute(bed, who)
    got = await row(bed, who)
    assert (got.level, got.tier, float(got.score), got.resolved) == (1, "building", 0.0, 0)
    assert await ledger(bed, who) == []


async def test_each_outcome_counts_as_the_policy_says(bed: Bed) -> None:
    who = await cupid(bed)
    await outcome(bed, who, "match", messages="both")
    await outcome(bed, who, "match", messages="low")  # no reciprocity: still a success
    await outcome(bed, who, "declined")
    await outcome(bed, who, "expired_unseen")  # nobody decided: neutral
    await outcome(bed, who, "invalidated")  # neutral
    await outcome(bed, who, "open")  # pending
    await recompute(bed, who)
    got = await row(bed, who)
    assert (got.recommendations, got.resolved, got.connections, got.reciprocal) == (6, 3, 2, 1)
    assert 0 < float(got.score) < float(got.mean) < 1


async def test_one_lucky_result_does_not_look_extraordinary(bed: Bed) -> None:
    who = await cupid(bed)
    await outcome(bed, who, "match", messages="both")
    await recompute(bed, who)
    got = await row(bed, who)
    assert got.tier == "building" and got.level == 1
    assert await badge_ids(bed, who) == {"first_connection"}


async def test_feedback_only_adds(bed: Bed) -> None:
    who = await cupid(bed)
    made = await outcome(bed, who, "match", messages="both")
    await recompute(bed, who)
    base = float((await row(bed, who)).score)
    await _feedback(bed, made["match"], "low", "negative")
    await recompute(bed, who)
    assert float((await row(bed, who)).score) == base  # «No mucho» never subtracts
    await _feedback(bed, made["match"], "high", "positive")
    await recompute(bed, who)
    assert float((await row(bed, who)).score) > base
    assert (await row(bed, who)).mutual_feedback == 0


async def _feedback(bed: Bed, match_id: uuid.UUID, side: str, value: str) -> None:
    await bed.sql(
        "INSERT INTO reputation_feedback (match_id, side, value, created_at, updated_at)"
        " VALUES (:m, :s, :v, now(), now()) ON CONFLICT (match_id, side)"
        " DO UPDATE SET value = EXCLUDED.value",
        m=match_id,
        s=side,
        v=value,
    )


async def test_the_body_of_messages_is_never_read(bed: Bed) -> None:
    who = await cupid(bed)
    await outcome(bed, who, "match", messages="both")
    seen: list[str] = []
    engine = bed.h.app.state.engine.sync_engine

    def spy(conn, cursor, statement, *args) -> None:  # type: ignore[no-untyped-def]
        seen.append(statement.lower())

    sa.event.listen(engine, "before_cursor_execute", spy)
    try:
        await recompute(bed, who)
    finally:
        sa.event.remove(engine, "before_cursor_execute", spy)
    assert any("chat_messages" in s for s in seen)
    assert not [s for s in seen if re.search(r"\bbody\b", s)]


async def test_reprocessing_is_idempotent(bed: Bed) -> None:
    who = await cupid(bed)
    for _ in range(3):
        await outcome(bed, who, "match", messages="both")
    await recompute(bed, who)
    first = await row(bed, who)
    entries = await ledger(bed, who)
    badges_before = await badge_ids(bed, who)
    for _ in range(3):
        await recompute(bed, who)
    again = await row(bed, who)
    assert (again.level, again.score, again.band_since) == (
        first.level,
        first.score,
        first.band_since,
    )
    assert await ledger(bed, who) == entries
    assert await badge_ids(bed, who) == badges_before
    detail = str([e.detail for e in entries])
    assert str(float(first.score)) not in detail


async def test_two_concurrent_recomputes_grant_a_badge_once(bed: Bed) -> None:
    who = await cupid(bed)
    await outcome(bed, who, "match")
    await asyncio.gather(*(recompute(bed, who) for _ in range(4)))
    assert await badge_ids(bed, who) == {"first_connection"}
    assert len(await ledger(bed, who, "badge_granted")) == 1


async def test_promotion_is_immediate_and_demotion_waits_the_grace_period(bed: Bed) -> None:
    easy_policy(bed, demotion_margin=0.0)
    who = await cupid(bed)
    made = [await outcome(bed, who, "match") for _ in range(2)]
    await recompute(bed, who)
    assert (await row(bed, who)).level == 3
    assert [e.detail["to"] for e in await ledger(bed, who, "level_changed")] == [3]
    # The votes are invalidated: the level stops holding.
    for item in made:
        await bed.sql(
            "UPDATE evaluations SET status = 'invalidated', invalid_reason = 'technical_error',"
            " invalidated_at = now() WHERE id = :i",
            i=item["votes"][0],
        )
    await recompute(bed, who)
    got = await row(bed, who)
    assert got.level == 3 and got.below_since == bed.now
    bed.h.clock.advance(days=13)
    await recompute(bed, who)
    assert (await row(bed, who)).level == 3
    bed.h.clock.advance(days=2)
    await recompute(bed, who)
    assert (await row(bed, who)).level == 1
    assert [e.detail for e in await ledger(bed, who, "level_changed")][-1] == {"from": 3, "to": 1}


async def test_inactivity_never_lowers_anybody(bed: Bed) -> None:
    easy_policy(bed)
    who = await cupid(bed)
    for _ in range(2):
        await outcome(bed, who, "match")
    await recompute(bed, who)
    bed.h.clock.advance(days=900)
    await recompute(bed, who)
    got = await row(bed, who)
    assert got.level == 3 and got.below_since is None


async def test_badges_are_historical_when_thresholds_change(bed: Bed) -> None:
    who = await cupid(bed)
    await outcome(bed, who, "match")
    await recompute(bed, who)
    easy_policy(bed, early_window=1)
    from cupid_api.modules.reputation.domain import badges

    original = badges.earned_now
    badges.earned_now = lambda metrics: []  # a stricter catalog: nothing qualifies any more
    try:
        await recompute(bed, who)
    finally:
        badges.earned_now = original
    assert await badge_ids(bed, who) == {"first_connection"}


async def test_fraud_invalidation_revokes_and_never_grants_again(bed: Bed) -> None:
    who = await cupid(bed)
    made = await outcome(bed, who, "match")
    await recompute(bed, who)
    assert await badge_ids(bed, who) == {"first_connection"}
    bed.h.clock.advance(hours=1)
    await invalidate(
        bed.sm,
        ev_ctx(bed),
        evaluation_id=made["votes"][0],
        reason="fraud_confirmed",
        actor="ops",
        now=bed.now,
        confirm=True,
    )
    await recompute(bed, who)
    assert await badge_ids(bed, who) == set()
    revoked = await bed.sql("SELECT revoke_reason, revoked_by FROM reputation_badges")
    assert [tuple(r) for r in revoked] == [("fraud_recalculation", "system")]
    await outcome(bed, who, "match")  # earns the condition again
    await recompute(bed, who)
    assert await badge_ids(bed, who) == set()
    assert await badge_ids(bed, who, revoked=True) == {"first_connection"}
    assert len(await ledger(bed, who, "badge_granted")) == 1


async def test_a_technical_invalidation_keeps_the_badge(bed: Bed) -> None:
    who = await cupid(bed)
    made = await outcome(bed, who, "match")
    await recompute(bed, who)
    await invalidate(
        bed.sm,
        ev_ctx(bed),
        evaluation_id=made["votes"][0],
        reason="technical_error",
        actor="ops",
        now=bed.now,
        confirm=True,
    )
    await recompute(bed, who)
    got = await row(bed, who)
    assert got.connections == 0  # the vote no longer counts...
    assert await badge_ids(bed, who) == {"first_connection"}  # ...the badge stays


async def test_operator_revocation_is_traceable_and_needs_confirmation(bed: Bed) -> None:
    who = await cupid(bed)
    await outcome(bed, who, "match")
    await recompute(bed, who)
    args = (bed.sm, rep_ctx(bed), who, "first_connection", "technical_error", "ana", bed.now)
    assert await operator.revoke_badge(*args) is True  # dry run
    assert await badge_ids(bed, who) == {"first_connection"}
    assert await operator.revoke_badge(*args, confirm=True) is True
    assert await operator.revoke_badge(*args, confirm=True) is False
    await recompute(bed, who)
    assert await badge_ids(bed, who) == set()
    entry = (await ledger(bed, who, "badge_revoked"))[0]
    assert entry.actor == "cli:ana" and entry.detail["reason"] == "technical_error"
    with pytest.raises(ValueError, match="reason"):
        await operator.revoke_badge(
            bed.sm, rep_ctx(bed), who, "first_connection", "fraud_recalculation", "a", bed.now
        )


async def test_real_flow_match_and_reprocess(bed: Bed) -> None:
    """Real votes, real opportunity and real decisions (the connections factory)."""
    opp = await make_opp(bed)
    who = opp.cupids[0]
    await recompute(bed, who)
    got = await row(bed, who)
    assert (got.recommendations, got.resolved) == (1, 0)
    await decide_as(bed, opp, opp.low)
    await decide_as(bed, opp, opp.high)
    assert await operator.reprocess(bed.sm, rep_ctx(bed), bed.now, everyone=True) >= 5
    got = await row(bed, who)
    assert (got.resolved, got.connections) == (1, 1)
    assert len(await ledger(bed, who, "reprocessed")) == 1


async def test_snapshots_keep_one_per_day(bed: Bed) -> None:
    who = await cupid(bed)
    await recompute(bed, who)
    await outcome(bed, who, "match")
    await recompute(bed, who)
    bed.h.clock.advance(days=1)
    await recompute(bed, who)
    days = await bed.sql("SELECT day FROM reputation_snapshots ORDER BY day")
    assert [r.day for r in days] == [(bed.now - timedelta(days=1)).date(), bed.now.date()]


async def test_a_deleted_account_is_never_recreated(bed: Bed) -> None:
    who = await account(bed)
    await bed.sql(
        "UPDATE accounts SET status = 'deleted', email = NULL, birth_date = NULL,"
        " email_verified_at = NULL, deleted_at = now() WHERE id = :a",
        a=who,
    )
    await recompute(bed, who)
    assert await row(bed, who) is None


async def test_unrelated_fraud_does_not_revoke_a_badge_lost_for_other_reasons(bed: Bed) -> None:
    """C-05: a fraud invalidation only revokes a badge when it is the cause of the loss."""
    who = await cupid(bed)
    made = await outcome(bed, who, "match")
    await outcome(bed, who, "match")
    await recompute(bed, who)
    assert "first_connection" in await badge_ids(bed, who)
    bed.h.clock.advance(hours=1)
    await invalidate(
        bed.sm,
        ev_ctx(bed),
        evaluation_id=made["votes"][0],
        reason="fraud_confirmed",
        actor="ops",
        now=bed.now,
        confirm=True,
    )
    from cupid_api.modules.reputation.domain import badges

    original = badges.earned_now
    badges.earned_now = lambda metrics: []  # a stricter catalog: the loss is not the fraud's
    try:
        await recompute(bed, who)
    finally:
        badges.earned_now = original
    assert "first_connection" in await badge_ids(bed, who)
