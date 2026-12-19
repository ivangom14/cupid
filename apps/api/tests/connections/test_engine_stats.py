"""Operator tools: funnel stats, reconciliation (report and --fix) and purge."""

from datetime import timedelta
from typing import Any

import pytest

from cupid_api.modules.connections.application.reconcile import purge, reconcile
from cupid_api.modules.connections.application.stats import collect_stats
from tests.connections.test_engine_helpers import (
    cctx,
    generate,
    make_supported,
    opportunities,
    participants,
    people,
    supported_cupids,
)
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _stats(bed: Bed) -> dict[str, Any]:
    async with bed.sm() as s:
        out = await collect_stats(s, bed.now)
        await s.rollback()
    return out


async def _reconcile(bed: Bed, fix: bool = False) -> Any:
    return await reconcile(bed.sm, cctx(bed), bed.now, fix=fix)


async def test_stats_of_an_empty_database_are_zeroes(bed: Bed) -> None:
    stats = await _stats(bed)
    assert stats["opportunities"]["total"] == 0 and stats["participations"]["total"] == 0
    assert stats["pairs"]["withOpportunityEver"] == 0 and stats["people"]["withMatch"] == 0


async def test_stats_keep_the_denominators_apart(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    before = await _stats(bed)
    assert before["pairs"]["supportedCurrentCycle"] == 1
    assert before["pairs"]["withOpportunityEver"] == 0
    await generate(bed)
    await bed.sql(
        "UPDATE connection_participants SET delivered_at = now(), viewed_at = now() WHERE account_id = :a",
        a=w,
    )
    await bed.sql(
        "UPDATE connection_participants SET state = 'interested', decided_at = now()"
        " WHERE account_id = :a",
        a=m,
    )
    stats = await _stats(bed)
    assert stats["pairs"]["generated"] == 1 and stats["pairs"]["withOpportunityEver"] == 1
    assert stats["opportunities"]["byStatus"] == {"open": 1}
    p = stats["participations"]
    assert (p["total"], p["delivered"], p["viewed"]) == (2, 1, 1)
    assert p["byState"] == {"interested": 1, "pending": 1}
    assert stats["people"]["withRecommendationEver"] == 2
    assert stats["people"]["openRecommendationsPerPerson"]["max"] == 1
    assert stats["events"] == {"recommendation_created": 1, "contribution_recorded": 1}
    assert sum(stats["perDayUtc"]["opportunitiesCreated"].values()) == 1
    # Unanswered at close: the expiry turns the pending participation into a counted non-response.
    bed.h.clock.advance(days=15)
    from cupid_api.modules.connections.application.expiry import expire_due

    async with bed.sm() as s:
        await expire_due(s, cctx(bed), bed.now)
        await s.commit()
    closed = await _stats(bed)
    assert closed["opportunities"]["closedByReason"] == {"expired": 1}
    assert closed["participations"]["unansweredAtClose"] == 1


async def test_reconcile_finds_and_fixes_a_supported_pair_without_opportunity(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    report = await _reconcile(bed)
    assert report.missing_opportunities == 1 and report.clean is False and report.created == 0
    assert await opportunities(bed) == []  # report only
    fixed = await _reconcile(bed, fix=True)
    assert fixed.created == 1 and len(await opportunities(bed)) == 1
    assert (await _reconcile(bed)).clean is True


async def test_reconcile_clears_orphan_locks_only_with_fix(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await bed.make_pair(w, m)
    await bed.sql("UPDATE matchmaking_pairs SET recommendation_lock = 'recommended'")
    report = await _reconcile(bed)
    assert report.orphan_locks == 1 and not report.clean
    assert await bed.scalar("SELECT recommendation_lock FROM matchmaking_pairs") == "recommended"
    fixed = await _reconcile(bed, fix=True)
    assert fixed.locks_cleared == 1
    assert await bed.scalar("SELECT recommendation_lock FROM matchmaking_pairs") is None


async def test_a_lock_backed_by_its_opportunity_is_not_an_orphan(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await generate(bed)
    report = await _reconcile(bed)
    assert report.orphan_locks == 0 and report.clean


async def test_reconcile_reports_inconsistencies_it_will_not_touch(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await generate(bed)
    [opp] = await opportunities(bed)
    await bed.sql(
        "UPDATE connection_opportunities SET status = 'matched', matched_at = now() WHERE id = :o",
        o=opp.id,
    )
    await bed.sql("DELETE FROM connection_participants WHERE account_id = :a", a=w)
    report = await _reconcile(bed, fix=True)
    assert report.matched_without_match == 1 and report.wrong_participant_count == 1
    assert not report.clean
    assert {s["kind"] for s in report.samples} >= {
        "matched_without_match",
        "wrong_participant_count",
    }
    assert len(await participants(bed)) == 1  # nothing was "repaired" by guessing


async def test_reconcile_fix_closes_overdue_opportunities(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await generate(bed)
    bed.h.clock.advance(days=20)
    assert (await _reconcile(bed)).overdue_open == 1
    fixed = await _reconcile(bed, fix=True)
    assert fixed.expired_now == 1 and fixed.overdue_open == 0
    assert (await opportunities(bed))[0].status == "closed"


async def test_evidence_of_invalidated_votes_is_informational_only(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await generate(bed)
    await bed.sql(
        "UPDATE evaluations SET status = 'invalidated', invalid_reason = 'fraud_confirmed',"
        " invalidated_at = now() WHERE id = (SELECT min(id::text)::uuid FROM evaluations)"
    )
    report = await _reconcile(bed)
    assert report.invalid_evidence == 1


async def test_purge_deletes_only_what_is_past_its_retention(bed: Bed) -> None:
    w, m = await people(bed, "A")
    old, recent = bed.now - timedelta(days=31), bed.now - timedelta(days=5)
    for when in (old, recent):
        await bed.sql(
            "INSERT INTO connection_operations (account_id, operation_id, kind, subject_id,"
            " request_key, result_state, created_at)"
            " VALUES (:a, gen_random_uuid(), 'decide', gen_random_uuid(), 'interested',"
            " 'interested', :t)",
            a=w,
            t=when,
        )
        await bed.sql(
            "INSERT INTO connection_events (kind, opportunity_id, occurred_at)"
            " VALUES ('recommendation_created', gen_random_uuid(), :t)",
            t=when,
        )
    assert m
    assert await purge(bed.sm, cctx(bed), bed.now) == {"operations": 1, "events": 1}
    assert await bed.scalar("SELECT count(*) FROM connection_operations") == 1
    assert await bed.scalar("SELECT count(*) FROM connection_events") == 1
