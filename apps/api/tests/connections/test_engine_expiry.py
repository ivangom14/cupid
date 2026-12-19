"""Expiry and the pair lock: declined vs expired, nothing recreated, Cupids/cycles leave it alone."""

import pytest

from cupid_api.modules.connections.application.expiry import expire_due
from cupid_api.modules.evaluations.application.cycles import sweep_cycles
from tests.connections.test_engine_helpers import (
    cctx,
    generate,
    make_supported,
    opportunities,
    people,
    supported_cupids,
)
from tests.evaluations.helpers import cupid, ev_ctx, one_pair, vote_new
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _expire(bed: Bed, **kw: object) -> int:
    async with bed.sm() as s:
        closed = await expire_due(s, cctx(bed), bed.now, **kw)  # type: ignore[arg-type]
        await s.commit()
    return closed


async def _setup(bed: Bed) -> tuple[object, object]:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await generate(bed)
    return w, m


async def test_nothing_expires_before_its_time(bed: Bed) -> None:
    await _setup(bed)
    bed.h.clock.advance(days=13)
    assert await _expire(bed) == 0
    [opp] = await opportunities(bed)
    assert opp.status == "open"


async def test_an_unanswered_opportunity_expires_and_frees_the_pair_lock(bed: Bed) -> None:
    await _setup(bed)
    bed.h.clock.advance(days=14, seconds=1)
    assert await _expire(bed) == 1
    [opp] = await opportunities(bed)
    assert (opp.status, opp.close_reason) == ("closed", "expired") and opp.closed_at == bed.now
    assert await bed.scalar("SELECT recommendation_lock FROM matchmaking_pairs") is None
    kinds = [k.kind for k in await bed.sql("SELECT kind FROM connection_events ORDER BY id")]
    assert kinds[-1] == "recommendation_expired"


async def test_an_expired_opportunity_is_not_recreated_for_the_same_cycle(bed: Bed) -> None:
    await _setup(bed)
    bed.h.clock.advance(days=15)
    await _expire(bed)
    report = await generate(bed)
    assert report.created == 0 and report.skipped.get("has_opportunity") == 1
    assert len(await opportunities(bed)) == 1


async def test_expiring_with_a_decline_in_force_is_remembered_as_declined(bed: Bed) -> None:
    w, _m = await _setup(bed)
    await bed.sql(
        "UPDATE connection_participants SET state = 'declined', decided_at = now()"
        " WHERE account_id = :a",
        a=w,
    )
    bed.h.clock.advance(days=15)
    assert await _expire(bed) == 1
    [opp] = await opportunities(bed)
    assert (opp.status, opp.close_reason) == ("closed", "declined")
    assert await bed.scalar("SELECT recommendation_lock FROM matchmaking_pairs") == "declined"
    assert (await generate(bed)).created == 0


async def test_a_pending_interest_is_discarded_on_expiry_not_turned_into_a_match(bed: Bed) -> None:
    w, _m = await _setup(bed)
    await bed.sql(
        "UPDATE connection_participants SET state = 'interested', decided_at = now()"
        " WHERE account_id = :a",
        a=w,
    )
    bed.h.clock.advance(days=15)
    await _expire(bed)
    [opp] = await opportunities(bed)
    assert opp.close_reason == "expired" and await bed.scalar("SELECT count(*) FROM matches") == 0


async def test_expiry_can_be_limited_to_one_person_and_to_a_batch(bed: Bed) -> None:
    w1, _m1 = await people(bed, "A", born_day=1)
    w2, m2 = await people(bed, "B", born_day=2)
    voters = await supported_cupids(bed)
    m1 = (await bed.sql("SELECT account_id FROM profiles WHERE first_name = 'AM'"))[0][0]
    await make_supported(bed, w1, m1, voters)
    await make_supported(bed, w2, m2, voters)
    await generate(bed)
    bed.h.clock.advance(days=15)
    assert await _expire(bed, account_id=w1) == 1
    statuses = {r.status for r in await opportunities(bed)}
    assert statuses == {"open", "closed"}
    assert await _expire(bed, limit=1) == 1
    assert {r.status for r in await opportunities(bed)} == {"closed"}


async def test_a_locked_pair_is_not_assigned_to_cupids(bed: Bed) -> None:
    await one_pair(bed)
    await bed.sql("UPDATE matchmaking_pairs SET recommendation_lock = 'recommended'")
    late = await bed.assign(await cupid(bed, "Late"), 3)
    assert late.items == []
    await bed.sql("UPDATE matchmaking_pairs SET recommendation_lock = NULL")
    assert len((await bed.assign(await cupid(bed, "Later"), 3)).items) == 1


async def test_a_locked_pair_opens_no_new_evaluation_cycle(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    await vote_new(bed, await cupid(bed, "C0"), "fit")
    bed.h.clock.advance(days=181)  # old enough to expire the cycle by age
    await bed.sql("UPDATE matchmaking_pairs SET recommendation_lock = 'matched'")
    report = await sweep_cycles(bed.sm, ev_ctx(bed), bed.now)
    assert report.opened == 0
    assert (
        await bed.scalar("SELECT evaluation_cycle FROM matchmaking_pairs WHERE id = :p", p=pair_id)
        == 1
    )
    await bed.sql("UPDATE matchmaking_pairs SET recommendation_lock = NULL")
    assert (await sweep_cycles(bed.sm, ev_ctx(bed), bed.now)).opened == 1
