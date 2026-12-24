"""Capture with cursors, the queue, the sweep and the listener."""

import asyncio
import uuid

import pytest

from cupid_api.modules.reputation.application import operator, processing
from cupid_api.modules.reputation.application import processing as p
from cupid_api.modules.reputation.application.recompute import recompute_cupid
from cupid_api.modules.reputation.bootstrap import reputation_lifespan
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.chat.helpers import connected_with_opp, send_direct
from tests.connections.factory import decide_as, make_opp
from tests.matchmaking.helpers import Bed
from tests.reputation.db.helpers import (
    cupid,
    easy_policy,
    ledger,
    outcome,
    process,
    recompute,
    rep_ctx,
    row,
)
from tests.safety.helpers import lift, restrict

pytestmark = pytest.mark.db


async def _queue(bed: Bed) -> set[uuid.UUID]:
    return {r.account_id for r in await bed.sql("SELECT account_id FROM reputation_dirty")}


async def test_events_are_captured_once_and_duplicates_are_harmless(bed: Bed) -> None:
    opp = await make_opp(bed)
    await processing.capture(bed.sm, rep_ctx(bed), bed.now)
    assert await _queue(bed) == set(opp.cupids)
    position = await bed.scalar(
        "SELECT position FROM reputation_cursors WHERE source = 'connection_events'"
    )
    again = await processing.capture(bed.sm, rep_ctx(bed), bed.now)
    assert again["events"] == 0 and await _queue(bed) == set(opp.cupids)
    assert position == await bed.scalar(
        "SELECT position FROM reputation_cursors WHERE source = 'connection_events'"
    )
    await bed.sql("UPDATE reputation_cursors SET position = 0 WHERE source = 'connection_events'")
    await processing.capture(bed.sm, rep_ctx(bed), bed.now)  # a replay
    assert await _queue(bed) == set(opp.cupids)


async def test_the_queue_is_processed_and_a_match_arrives(bed: Bed) -> None:
    opp = await make_opp(bed)
    await process(bed)
    who = opp.cupids[0]
    assert (await row(bed, who)).connections == 0
    await decide_as(bed, opp, opp.low)
    await decide_as(bed, opp, opp.high)
    counts = await process(bed)
    assert counts["processed"] >= 5 and counts["failed"] == 0
    assert (await row(bed, who)).connections == 1
    assert await _queue(bed) == set()


async def test_chat_activity_and_invalidations_are_captured(bed: Bed) -> None:
    ana, ben, opp, conv = await connected_with_opp(bed)
    await process(bed)
    who = opp.cupids[0]
    assert (await row(bed, who)).reciprocal == 0
    await send_direct(bed, ana.id, conv, "uno")
    await send_direct(bed, ben.id, conv, "dos")
    captured = await processing.capture(bed.sm, rep_ctx(bed), bed.now)
    assert captured["chat"] == len(opp.cupids)
    await processing.process_dirty(bed.sm, rep_ctx(bed), bed.now)
    assert (await row(bed, who)).reciprocal == 1
    await bed.sql(
        "UPDATE evaluations SET status = 'invalidated', invalid_reason = 'fraud_confirmed',"
        " invalidated_at = :t WHERE cupid_account_id = :c",
        t=bed.now,
        c=who,
    )
    captured = await processing.capture(bed.sm, rep_ctx(bed), bed.now)
    assert captured["invalidations"] == 1
    await processing.process_dirty(bed.sm, rep_ctx(bed), bed.now)
    assert (await row(bed, who)).connections == 0


async def test_one_failing_cupid_does_not_block_the_others(
    bed: Bed, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = await cupid(bed, "Uno"), await cupid(bed, "Dos")
    await bed.sql(
        "INSERT INTO reputation_dirty VALUES (:a, 't', :n), (:b, 't', :n)",
        a=first,
        b=second,
        n=bed.now,
    )

    async def broken(session, ctx, account_id, now, actor="system"):  # type: ignore[no-untyped-def]
        if account_id == first:
            raise RuntimeError("boom")
        await recompute_cupid(session, ctx, account_id, now, actor)

    monkeypatch.setattr(p, "recompute_cupid", broken)
    report = await processing.process_dirty(bed.sm, rep_ctx(bed), bed.now)
    assert (report.processed, report.failed) == (1, 1)
    assert await _queue(bed) == {first}
    assert await row(bed, second) is not None


async def test_concurrent_workers_leave_a_coherent_state(bed: Bed) -> None:
    people = [await cupid(bed, f"C{i}") for i in range(4)]
    for who in people:
        await outcome(bed, who, "match")
    await processing.capture(bed.sm, rep_ctx(bed), bed.now)
    await bed.sql(
        "INSERT INTO reputation_dirty SELECT cupid_account_id, 't', now() FROM connection_evidence"
        " ON CONFLICT DO NOTHING"
    )
    await asyncio.gather(
        *(processing.process_dirty(bed.sm, rep_ctx(bed), bed.now) for _ in range(3)),
        *(recompute(bed, who) for who in people),
    )
    assert await _queue(bed) == set()
    assert await bed.scalar("SELECT count(*) FROM reputation_badges") == 4
    assert (
        await bed.scalar("SELECT count(*) FROM reputation_ledger WHERE kind = 'badge_granted'") == 4
    )


async def test_the_sweep_marks_everybody_once_per_period(bed: Bed) -> None:
    who = await cupid(bed)
    await outcome(bed, who, "match")
    ctx = rep_ctx(bed)
    assert await processing.sweep(bed.sm, ctx, bed.now) == 1
    assert await processing.sweep(bed.sm, ctx, bed.now) == 0
    bed.h.clock.advance(hours=25)
    assert await processing.sweep(bed.sm, ctx, bed.now) == 1


async def test_a_restriction_freezes_and_lifting_it_resumes(bed: Bed) -> None:
    easy_policy(bed)
    who = await cupid(bed)
    await outcome(bed, who, "match")
    await outcome(bed, who, "match")
    await recompute(bed, who)
    restriction = await restrict(bed, who, RestrictionKind.EVALUATE)
    await outcome(bed, who, "match")
    await recompute(bed, who)
    got = await row(bed, who)
    assert got.frozen and got.connections == 2
    await recompute(bed, who)
    assert len(await ledger(bed, who, "frozen")) == 1
    bed.h.clock.advance(days=3)
    await lift(bed, restriction)
    await recompute(bed, who)
    got = await row(bed, who)
    assert not got.frozen and got.connections == 3
    assert len(await ledger(bed, who, "unfrozen")) == 1


async def test_retention_purge(bed: Bed) -> None:
    who = await cupid(bed)
    await outcome(bed, who, "match")
    await recompute(bed, who)
    bed.h.clock.advance(days=800)
    out = await processing.purge(bed.sm, rep_ctx(bed), bed.now)
    assert out["ledger"] > 0 and out["snapshots"] == 1
    assert await ledger(bed, who) == []


async def test_stats_are_aggregates_only(bed: Bed) -> None:
    who = await cupid(bed)
    await recompute(bed, who)
    async with bed.sm() as s:
        stats = await operator.collect_stats(s)
    assert stats["cupids"] == 1 and str(who) not in str(stats)


async def test_the_loop_is_off_in_tests(bed: Bed) -> None:
    async with reputation_lifespan(bed.h.app):
        pass


async def test_a_queued_change_is_not_applied_on_read(bed: Bed) -> None:
    """C-06: reading the screen never applies a pending change inline (deferred recompute),
    so a Cupid cannot refresh to time a pair's conversation or feedback."""
    from cupid_api.modules.reputation.application import service

    who = await cupid(bed)

    async def connections() -> int:
        async with bed.sm() as s:
            mine = await service.my_reputation(s, rep_ctx(bed), who, bed.now)
            return mine.stats.connections

    assert await connections() == 0  # first read creates the row inline
    await outcome(bed, who, "match")
    await bed.sql(
        "INSERT INTO reputation_dirty (account_id, reason, marked_at) VALUES (:a, 'test', :t)",
        a=who,
        t=bed.now,
    )
    assert await connections() == 0  # queued: still the previous value
    await process(bed)
    assert await connections() == 1


async def test_a_restriction_change_queues_the_cupid(bed: Bed) -> None:
    """C-09: freezing/unfreezing does not wait for the daily sweep."""
    who = await cupid(bed)
    await recompute(bed, who)
    await bed.sql("DELETE FROM reputation_dirty")
    restriction = await restrict(bed, who, RestrictionKind.EVALUATE)
    queued = "SELECT reason FROM reputation_dirty WHERE account_id = :a"
    assert [r[0] for r in await bed.sql(queued, a=who)] == ["restriction_changed"]
    await process(bed)
    assert (await row(bed, who)).frozen
    await lift(bed, restriction)
    assert [r[0] for r in await bed.sql(queued, a=who)] == ["restriction_changed"]
