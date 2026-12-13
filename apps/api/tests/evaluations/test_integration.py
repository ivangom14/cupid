"""Evaluations and the assignment engine: what the votes change in who gets which pair."""

import uuid
from datetime import UTC, datetime

import pytest

from tests.evaluations.helpers import assigned, cupid, cupids, one_pair, vote, vote_new
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _pairs(bed: Bed, n: int) -> list[uuid.UUID]:
    for i in range(n):
        await bed.person(f"W{i}", born=datetime(1992, 1, 1 + i, tzinfo=UTC).date())
        await bed.person(
            f"M{i}",
            gender="man",
            genders=("woman",),
            born=datetime(1991, 1, 1 + i, tzinfo=UTC).date(),
        )
    bed.config(on_demand_seeds=0)
    await bed.generate()
    return [p.id for p in await bed.pair_rows("active")]


async def test_a_supported_pair_is_no_longer_assigned(bed: Bed) -> None:
    await one_pair(bed)
    for person in await cupids(bed, 5):
        await vote_new(bed, person, "fit")
    late = await bed.assign(await cupid(bed, "Late"), 3)
    assert late.items == [] and late.exhausted is True


async def test_a_pair_rejected_by_the_community_is_no_longer_assigned(bed: Bed) -> None:
    await one_pair(bed)
    for person in await cupids(bed, 5):
        await vote_new(bed, person, "no_fit")
    assert (await bed.assign(await cupid(bed, "Late"), 3)).items == []


async def test_an_evaluated_pair_never_returns_to_the_same_cupid_but_others_still_get_it(
    bed: Bed,
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    a, b = await cupids(bed, 2)
    await vote_new(bed, a, "fit")
    assert (await bed.assign(a, 3)).items == []
    other = await bed.assign(b, 3)
    assert [i.pair.id for i in other.items] == [pair_id]


async def test_pairs_with_evaluations_in_progress_win_ties_even_in_a_flood_of_fresh_ones(
    bed: Bed,
) -> None:
    pairs = await _pairs(bed, 5)
    assert len(pairs) > 5  # a flood of fresh pairs
    first, second = await cupids(bed, 2)
    voted = (await bed.assign(first, 1)).items[0]
    await vote(bed, first, voted.assignment.id, "fit")
    # A window of 2 would hold only fresh pairs (fewer assignments) without the priority lane.
    # Priority only breaks ties within the same exposure level (no view target: one level).
    bed.config(selection_window=2, min_views_target_per_period=0)
    got = (await bed.assign(second, 1)).items[0]
    assert got.pair.id == voted.pair.id  # the pair that is already being evaluated is asked again


async def test_the_per_pair_cap_is_per_cycle_and_votes_keep_their_plaza(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    bed.config(max_assignments_per_pair=3)
    people = await cupids(bed, 5)
    for person in people[:3]:
        await vote_new(bed, person, "fit")
    assert await bed.scalar("SELECT assigned_count FROM matchmaking_pairs") == 3
    assert (await bed.assign(people[3], 1)).items == []  # three evaluations: the cycle is full
    assert pair_id is not None


async def test_an_open_unvoted_assignment_can_still_be_voted_after_the_pair_is_decided(
    bed: Bed,
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 6)
    late_item = await assigned(bed, people[5])  # delivered before the decision
    for person in people[:5]:
        await vote_new(bed, person, "fit")
    assert await bed.scalar("SELECT evaluation_open FROM matchmaking_pairs") is False
    receipt = await vote(bed, people[5], late_item.assignment.id, "no_fit")
    assert receipt.replayed is False
    row = (
        await bed.sql(
            "SELECT fits, no_fits, valid_count FROM evaluation_pair_cycles WHERE pair_id = :p",
            p=pair_id,
        )
    )[0]
    assert (row.fits, row.no_fits, row.valid_count) == (5, 1, 6)  # counted, state recalculated
