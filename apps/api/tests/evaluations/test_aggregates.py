"""Aggregates: support states, counters, invalidation, reconciliation, daily activity."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from cupid_api.modules.evaluations.application.invalidation import invalidate
from cupid_api.modules.evaluations.application.reconcile import reconcile
from cupid_api.modules.evaluations.domain import support
from cupid_api.modules.evaluations.domain.model import Decision, SupportCounts
from tests.evaluations.helpers import (
    assigned,
    cupid,
    cupids,
    cycle_row,
    ev_ctx,
    one_pair,
    vote,
    vote_new,
    votes,
)
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _pair_flags(bed: Bed, pair_id: uuid.UUID) -> tuple[bool, int]:
    row = (
        await bed.sql(
            "SELECT evaluation_open, evaluation_priority FROM matchmaking_pairs WHERE id = :p",
            p=pair_id,
        )
    )[0]
    return row.evaluation_open, row.evaluation_priority


async def test_five_flechazos_support_the_pair_and_close_the_collection(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 5)
    states = []
    for person in people:
        await vote_new(bed, person, "fit")
        states.append((await cycle_row(bed, pair_id)).support_state)
    assert states == ["collecting"] * 4 + ["supported"]
    cycle = await cycle_row(bed, pair_id)
    assert cycle.supported_at is not None and cycle.decided_at == cycle.supported_at
    assert (
        cycle.confidence
        == support.decide(SupportCounts(5, 0), ev_ctx(bed).policy.support).confidence
    )
    assert await _pair_flags(bed, pair_id) == (False, 0)  # no more evaluations are requested
    late = await bed.assign(await cupid(bed, "Late"), 3)
    assert late.items == [] and late.exhausted  # a decided pair is not handed out any more


async def test_five_no_fits_stop_the_collection_as_not_supported(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    for person in await cupids(bed, 5):
        await vote_new(bed, person, "no_fit")
    cycle = await cycle_row(bed, pair_id)
    assert cycle.support_state == "not_supported" and cycle.supported_at is None
    assert cycle.decided_at is not None
    assert await _pair_flags(bed, pair_id) == (False, 0)


async def test_priority_grows_when_a_decision_is_close(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 3)
    await vote_new(bed, people[0], "fit")
    assert await _pair_flags(bed, pair_id) == (True, 1)  # in progress
    await vote_new(bed, people[1], "fit")
    await vote_new(bed, people[2], "fit")
    assert await _pair_flags(bed, pair_id) == (True, 2)  # two more votes can decide it


async def test_the_incremental_state_equals_a_replay_of_the_votes(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    decisions = ["fit", "no_fit", "fit", "fit", "no_fit", "fit", "fit"]
    for person, decision in zip(await cupids(bed, len(decisions)), decisions, strict=True):
        await vote_new(bed, person, decision)
        bed.h.clock.advance(seconds=3)
    rows = await votes(bed, pair_id=pair_id)
    from cupid_api.modules.evaluations.domain.model import VoteEvent

    rebuilt = support.replay(
        [VoteEvent(r.id, r.created_at, Decision(r.decision), r.status == "valid") for r in rows],
        ev_ctx(bed).policy.support,
    )
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits, cycle.support_state, cycle.confidence) == (
        rebuilt.counts.fits,
        rebuilt.counts.no_fits,
        rebuilt.state.value,
        rebuilt.confidence,
    )
    assert (cycle.first_vote_at, cycle.last_vote_at) == (
        rebuilt.first_vote_at,
        rebuilt.last_vote_at,
    )
    assert cycle.supported_at == rebuilt.supported_at and cycle.decided_at == rebuilt.decided_at


async def test_distinct_cupids_and_counters_survive_reopening_sessions(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    for person in await cupids(bed, 4):
        await vote_new(bed, person, "fit")
    # A brand new application instance over the same database sees the very same state.
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.valid_count, cycle.distinct_cupids) == (4, 4, 4)
    report = await reconcile(bed.sm, ev_ctx(bed), bed.now)
    assert report.clean and report.cycles_checked == 1


async def test_invalidating_a_vote_rebuilds_the_aggregate_and_is_audited(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 5)
    for person in people:
        await vote_new(bed, person, "fit")
    assert (await cycle_row(bed, pair_id)).support_state == "supported"
    target = (await votes(bed, cupid_account_id=people[0]))[0]
    dry = await invalidate(
        bed.sm,
        ev_ctx(bed),
        evaluation_id=target.id,
        reason="fraud_confirmed",
        actor="op",
        now=bed.now,
    )
    assert dry.dry_run and dry.votes == 1
    assert (await cycle_row(bed, pair_id)).support_state == "supported"  # dry-run changes nothing
    report = await invalidate(
        bed.sm,
        ev_ctx(bed),
        evaluation_id=target.id,
        reason="fraud_confirmed",
        actor="operator-1",
        now=bed.now,
        confirm=True,
    )
    assert not report.dry_run and report.votes == 1
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.valid_count, cycle.distinct_cupids) == (4, 4, 4)
    assert cycle.support_state == "collecting" and cycle.supported_at is None  # it left `supported`
    assert await _pair_flags(bed, pair_id) == (True, 2)  # asks for evaluations again
    row = (await votes(bed, id=target.id))[0]
    assert (row.status, row.invalid_reason, row.invalidated_by) == (
        "invalidated",
        "fraud_confirmed",
        "operator-1",
    )
    assert row.invalidated_at is not None and row.decision == "fit"  # the vote itself is kept
    [audit] = await bed.sql("SELECT * FROM evaluation_audit WHERE action = 'invalidate'")
    assert audit.actor == "operator-1" and audit.detail["votes"] == 1
    # The invalidated vote is not «free»: the same Cupid cannot evaluate this cycle again, and an
    # invalidation is idempotent.
    again = await invalidate(
        bed.sm,
        ev_ctx(bed),
        evaluation_id=target.id,
        reason="fraud_confirmed",
        actor="x",
        now=bed.now,
        confirm=True,
    )
    assert again.votes == 0
    assert (await bed.assign(people[0], 3)).items == []


async def test_invalidating_every_vote_of_a_cupid(bed: Bed) -> None:
    for i in range(2):
        await bed.person(f"W{i}", born=datetime(1992, 1, 1 + i, tzinfo=UTC).date())
        await bed.person(
            f"M{i}",
            gender="man",
            genders=("woman",),
            born=datetime(1991, 1, 1 + i, tzinfo=UTC).date(),
        )
    bed.config(on_demand_seeds=0)
    await bed.generate()
    c = (await cupids(bed, 1))[0]
    for item in (await bed.assign(c, 2)).items:
        await vote(bed, c, item.assignment.id, "no_fit")
    with pytest.raises(ValueError, match="exactly one"):
        await invalidate(bed.sm, ev_ctx(bed), reason="fraud_confirmed", actor="x", now=bed.now)
    with pytest.raises(ValueError, match="reason"):
        await invalidate(bed.sm, ev_ctx(bed), cupid_id=c, reason="because", actor="x", now=bed.now)
    report = await invalidate(
        bed.sm,
        ev_ctx(bed),
        cupid_id=c,
        reason="technical_error",
        actor="x",
        now=bed.now,
        confirm=True,
    )
    assert report.votes == 2 and len(report.cycles) == 2
    assert await bed.scalar("SELECT sum(valid_count) FROM evaluation_pair_cycles") == 0
    assert await bed.scalar("SELECT count(*) FROM evaluations WHERE status = 'valid'") == 0


async def test_reconcile_detects_and_fixes_manipulated_counters(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 4)
    for person in people:
        await vote_new(bed, person, "fit")
    assert (await reconcile(bed.sm, ev_ctx(bed), bed.now)).clean
    # Manipulate everything the aggregates keep: cycle counters/state, pair flags, daily activity.
    await bed.sql(
        "UPDATE evaluation_pair_cycles SET fits = 1, no_fits = 5, valid_count = 6,"
        " support_state = 'not_supported', distinct_cupids = 9"
    )
    await bed.sql("UPDATE matchmaking_pairs SET evaluation_open = false, evaluation_priority = 3")
    await bed.sql(
        "UPDATE evaluation_cupid_daily SET fits = 40 WHERE cupid_account_id = :c", c=people[0]
    )
    await bed.sql(
        "INSERT INTO evaluation_cupid_daily (cupid_account_id, day, fits) VALUES (:c, '2026-01-01', 7)",
        c=people[1],
    )
    report = await reconcile(bed.sm, ev_ctx(bed), bed.now)  # report only
    assert not report.clean and not report.fix
    assert report.cycles_mismatched == 1 and report.pair_states_mismatched >= 1
    assert report.daily_mismatched == 2
    assert {s["kind"] for s in report.samples} >= {"cycle", "daily"}
    assert (await cycle_row(bed, pair_id)).fits == 1  # nothing was fixed
    fixed = await reconcile(bed.sm, ev_ctx(bed), bed.now, fix=True)
    assert fixed.fix and not fixed.clean
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits, cycle.valid_count, cycle.distinct_cupids) == (4, 0, 4, 4)
    assert cycle.support_state == "collecting"
    assert await _pair_flags(bed, pair_id) == (True, 2)
    assert (
        await bed.scalar(
            "SELECT fits FROM evaluation_cupid_daily WHERE cupid_account_id = :c", c=people[0]
        )
        == 1
    )
    assert (
        await bed.scalar("SELECT count(*) FROM evaluation_cupid_daily WHERE day = '2026-01-01'")
        == 0
    )
    assert (
        await bed.scalar("SELECT count(*) FROM evaluation_audit WHERE action = 'reconcile_fix'")
        == 1
    )
    again = await reconcile(bed.sm, ev_ctx(bed), bed.now, fix=True)  # idempotent
    assert again.clean and again.samples == []


async def test_reconcile_applies_a_new_policy_version_to_open_cycles(bed: Bed) -> None:
    from dataclasses import replace

    _w, _m, pair_id = await one_pair(bed)
    for person in await cupids(bed, 5):
        await vote_new(bed, person, "fit")
    assert (await cycle_row(bed, pair_id)).support_state == "supported"
    strict = replace(
        ev_ctx(bed).policy.support, version="sup-2", min_evaluations=8, max_evaluations_per_cycle=15
    )
    ctx = ev_ctx(bed)
    ctx.policy = replace(ctx.policy, support=strict)
    report = await reconcile(bed.sm, ctx, bed.now, fix=True)
    assert report.cycles_mismatched == 1
    cycle = await cycle_row(bed, pair_id)
    assert cycle.support_state == "collecting" and cycle.policy_version == "sup-2"
    assert cycle.supported_at is None


async def test_a_vote_creates_the_missing_cycle_row_and_reconcile_recreates_a_lost_one(
    bed: Bed,
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    for person in await cupids(bed, 2):
        await vote_new(bed, person, "fit")
    await bed.sql("DELETE FROM evaluation_pair_cycles")
    report = await reconcile(bed.sm, ev_ctx(bed), bed.now, fix=True)
    assert report.cycles_mismatched == 1
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.valid_count) == (2, 2)


async def test_daily_activity_is_per_utc_day(bed: Bed) -> None:
    for i in range(2):
        await bed.person(f"W{i}", born=datetime(1992, 1, 1 + i, tzinfo=UTC).date())
        await bed.person(
            f"M{i}",
            gender="man",
            genders=("woman",),
            born=datetime(1991, 1, 1 + i, tzinfo=UTC).date(),
        )
    bed.config(on_demand_seeds=0)
    await bed.generate()
    c = await cupid(bed, "C0")
    first = (await bed.assign(c, 1)).items[0]
    await vote(bed, c, first.assignment.id, "fit")
    bed.h.clock.advance(days=1)
    second = (await bed.assign(c, 1)).items[0]
    await vote(bed, c, second.assignment.id, "no_fit")
    days = await bed.sql("SELECT day, fits, no_fits FROM evaluation_cupid_daily ORDER BY day")
    assert [(d.fits, d.no_fits) for d in days] == [(1, 0), (0, 1)]
    assert days[1].day - days[0].day == timedelta(days=1)


async def test_out_of_order_request_clocks_still_rebuild_exactly(bed: Bed) -> None:
    """Regression (6E benchmark): concurrent requests can reach the cycle lock with `now` values
    out of order. The decisive 5th vote arrives with an EARLIER `now` than the 4th; the stored
    instants must follow the order in which the votes were applied, so a replay rebuilds the same
    `decided_at`/`supported_at` and reconciliation finds nothing to fix."""
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 5)
    items = [await assigned(bed, person) for person in people]
    base = bed.now
    for i, (person, item) in enumerate(zip(people[:4], items[:4], strict=True)):
        await vote(bed, person, item.assignment.id, "fit", now=base + timedelta(seconds=10 + i))
    late = await vote(
        bed, people[4], items[4].assignment.id, "fit", now=base + timedelta(seconds=1)
    )
    cycle = await cycle_row(bed, pair_id)
    assert cycle.support_state == "supported"
    assert late.recorded_at > base + timedelta(seconds=13)  # never before the cycle's last vote
    assert cycle.decided_at == late.recorded_at == cycle.supported_at
    report = await reconcile(bed.sm, ev_ctx(bed), bed.now)
    assert report.clean, report
