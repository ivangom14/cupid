"""Ranking runs: eligibility, ties, stability, live filters, deltas and purge."""

import uuid

import pytest

from cupid_api.modules.reputation.application import processing, service
from cupid_api.modules.reputation.application.errors import ReputationError
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.matchmaking.helpers import Bed
from tests.reputation.db.helpers import (
    cupid,
    easy_policy,
    outcome,
    recompute,
    rep_ctx,
    row,
)
from tests.safety.helpers import block_by_account, restrict

pytestmark = pytest.mark.db


async def _join(bed: Bed, who: uuid.UUID, join: bool = True) -> None:
    async with bed.sm() as s:
        await service.set_participation(s, rep_ctx(bed), who, join, bed.now)


async def _ranked(bed: Bed, name: str, successes: int, misses: int = 0) -> uuid.UUID:
    who = await cupid(bed, name)
    for _ in range(successes):
        await outcome(bed, who, "match")
    for _ in range(misses):
        await outcome(bed, who, "declined")
    await recompute(bed, who)
    await _join(bed, who)
    return who


async def _build(bed: Bed) -> None:
    await processing.refresh_ranking(bed.sm, rep_ctx(bed), bed.now, force=True)


async def _page(bed: Bed, who: uuid.UUID, cursor: str | None = None, limit: int = 20):  # type: ignore[no-untyped-def]
    async with bed.sm() as s:
        return await service.ranking_page(s, rep_ctx(bed), who, cursor, limit, bed.now)


async def test_too_few_cupids_means_no_ranking(bed: Bed) -> None:
    easy_policy(bed, ranking_min_entries=5)
    who = await _ranked(bed, "Uno", 2)
    await _build(bed)
    page = await _page(bed, who)
    assert not page.available and page.items == [] and page.me is None


async def test_order_ties_pagination_and_eligibility(bed: Bed) -> None:
    easy_policy(bed)
    best = await _ranked(bed, "Ada", 6)
    tie_a = await _ranked(bed, "Bea", 3)
    tie_b = await _ranked(bed, "Cal", 3)
    worst = await _ranked(bed, "Dan", 2, 6)
    low_level = await _ranked(bed, "Eva", 0, 3)  # not enough level
    not_joined = await cupid(bed, "Fer")
    for _ in range(3):
        await outcome(bed, not_joined, "match")
    await recompute(bed, not_joined)
    await _build(bed)
    page = await _page(bed, best)
    assert page.available and page.total == 4
    assert [i.position for i in page.items] == [1, 2, 2, 4]
    assert next(i.first_name for i in page.items) == "Ada"
    assert page.me is not None and page.me.position == 1
    assert page.items[0].is_me and page.items[0].featured_badges
    # Stable pagination: two pages of two contain exactly the same people, in order.
    first = await _page(bed, best, limit=2)
    second = await _page(bed, best, first.next_cursor, limit=2)
    assert second.next_cursor is None
    assert [i.handle for i in first.items + second.items] == [i.handle for i in page.items]
    with pytest.raises(ReputationError) as error:
        await _page(bed, best, "nonsense")
    assert error.value.status == 422
    assert {tie_a, tie_b, worst, low_level}


async def test_live_filters_apply_before_the_next_run(bed: Bed) -> None:
    easy_policy(bed)
    people = [await _ranked(bed, n, 3) for n in ("Ada", "Bea", "Cal", "Dan")]
    await _build(bed)
    viewer = people[0]
    assert (await _page(bed, viewer)).total == 4
    await restrict(bed, people[1], RestrictionKind.EVALUATE)
    await _join(bed, people[2], False)
    assert (await _page(bed, viewer)).total == 2
    await block_by_account(bed, viewer, people[3])
    blocked = await _page(bed, viewer)
    # The blocked person is hidden, but `total` does not drop (it would hint at the block).
    assert blocked.total == 2 and len(blocked.items) == 1
    # Re-joining gets a new handle: the old entry is not shown.
    await _join(bed, people[2])
    assert len((await _page(bed, viewer)).items) == 1


async def test_public_profile_is_uniform_404(bed: Bed) -> None:
    easy_policy(bed)
    ada = await _ranked(bed, "Ada", 3)
    bea = await _ranked(bed, "Bea", 3)
    await _build(bed)
    handle = (await row(bed, bea)).handle
    async with bed.sm() as s:
        got = await service.public_cupid(s, rep_ctx(bed), ada, handle, bed.now)
    assert got.first_name == "Bea" and not got.is_me and got.badges
    await _join(bed, bea, False)
    for wanted in (handle, uuid.uuid4()):
        with pytest.raises(ReputationError) as error:
            async with bed.sm() as s:
                await service.public_cupid(s, rep_ctx(bed), ada, wanted, bed.now)
        assert (error.value.status, error.value.code) == (404, "cupid_not_found")


async def test_position_delta_against_a_week_old_run(bed: Bed) -> None:
    easy_policy(bed)
    ada = await _ranked(bed, "Ada", 6)
    bea = await _ranked(bed, "Bea", 2)
    await _build(bed)
    assert all(i.position_delta is None and not i.is_new for i in (await _page(bed, ada)).items)
    bed.h.clock.advance(days=8)
    for _ in range(14):
        await outcome(bed, bea, "match")
    await recompute(bed, bea)
    cal = await _ranked(bed, "Cal", 2)
    await _build(bed)
    items = {i.first_name: i for i in (await _page(bed, ada)).items}
    assert items["Bea"].position == 1 and items["Bea"].position_delta == 1
    assert items["Ada"].position_delta == -1
    assert items["Cal"].is_new and items["Cal"].position_delta is None
    assert cal


async def test_refresh_period_and_run_retention(bed: Bed) -> None:
    easy_policy(bed)
    await _ranked(bed, "Ada", 3)
    await _ranked(bed, "Bea", 3)
    ctx = rep_ctx(bed)
    assert await processing.refresh_ranking(bed.sm, ctx, bed.now)
    assert not await processing.refresh_ranking(bed.sm, ctx, bed.now)
    bed.h.clock.advance(minutes=61)
    assert await processing.refresh_ranking(bed.sm, ctx, bed.now)
    # Runs of the last 24 h are kept (open cursors pin them); older ones, one per day.
    assert await bed.scalar("SELECT count(*) FROM reputation_ranking_runs") == 2
    bed.h.clock.advance(days=40)
    await processing.refresh_ranking(bed.sm, ctx, bed.now)
    assert await bed.scalar("SELECT count(*) FROM reputation_ranking_runs") == 1


async def test_a_held_or_frozen_cupid_is_told_why(bed: Bed) -> None:
    easy_policy(bed)
    who = await _ranked(bed, "Ada", 3)
    await restrict(bed, who, RestrictionKind.EVALUATE)
    async with bed.sm() as s:
        mine = await service.my_reputation(s, rep_ctx(bed), who, bed.now)
    assert mine.paused and mine.message == "paused" and not mine.ranking.eligible
    assert "paused" in mine.ranking.missing


async def test_held_and_deleted_cupids_leave_the_ranking(bed: Bed) -> None:
    easy_policy(bed)
    people = [await _ranked(bed, n, 3) for n in ("Ada", "Bea", "Cal", "Dan")]
    await _build(bed)
    viewer = people[0]
    await bed.sql("UPDATE cupid_reputation SET on_hold = true WHERE account_id = :a", a=people[1])
    assert (await _page(bed, viewer)).total == 3
    listeners = bed.h.app.state.identity.listeners
    async with bed.sm() as s:
        for listener in listeners:
            await listener.on_account_deleted(s, people[2], bed.now)
        await s.commit()
    assert (await _page(bed, viewer)).total == 2
    bed.h.clock.advance(minutes=61)
    await _build(bed)
    page = await _page(bed, viewer)
    assert page.total == 2 and {i.first_name for i in page.items} == {"Ada", "Dan"}


async def test_cursor_pins_its_run_across_a_rebuild(bed: Bed) -> None:
    """C-03: a rebuild between pages neither skips nor repeats; a purged run asks to restart."""
    easy_policy(bed)
    people = [await _ranked(bed, n, 3 + i) for i, n in enumerate(("Ada", "Bea", "Cal", "Dan"))]
    await _build(bed)
    whole = await _page(bed, people[0])
    first = await _page(bed, people[0], limit=2)
    newcomer = await _ranked(bed, "Eli", 9)  # would take position 1 in the next run
    bed.h.clock.advance(minutes=61)
    await _build(bed)
    second = await _page(bed, people[0], first.next_cursor, limit=2)
    assert [i.handle for i in first.items + second.items] == [i.handle for i in whole.items]
    assert (await _page(bed, people[0])).total == 5 and newcomer
    await bed.sql(
        "DELETE FROM reputation_ranking_runs WHERE id = (SELECT min(id) FROM reputation_ranking_runs)"
    )
    with pytest.raises(ReputationError) as error:
        await _page(bed, people[0], first.next_cursor, limit=2)
    assert error.value.status == 422
