"""Races between a block and the operations it gates: the outcome is always consistent."""

import asyncio
import uuid

import pytest

from tests.connections.factory import (
    decide_as,
    make_opp,
    matches,
    opp_row,
)
from tests.evaluations.helpers import cupid, one_pair, vote
from tests.matchmaking.helpers import Bed
from tests.safety.helpers import block_by_account

pytestmark = pytest.mark.db

ROUNDS = 4


async def _safe(coro: object) -> object:
    try:
        return await coro  # type: ignore[misc]
    except Exception as exc:  # the loser of a race may be refused: that is allowed
        return exc


async def test_block_racing_the_second_acceptance_never_leaves_a_live_match(bed: Bed) -> None:
    outcomes: set[str] = set()
    for _ in range(ROUNDS):
        opp = await make_opp(bed)
        await decide_as(bed, opp, opp.low)  # the first person already said «Me interesa»
        results = await asyncio.gather(
            _safe(decide_as(bed, opp, opp.high)),
            _safe(block_by_account(bed, opp.low, opp.high)),
        )
        assert not isinstance(results[1], Exception), results[1]
        found = [
            m for m in await matches(bed) if {m.account_low, m.account_high} == set(opp.people)
        ]
        # Whatever the interleaving: there is NEVER an active match between a blocked pair.
        assert all(m.status != "active" for m in found)
        outcomes.add("match_then_ended" if found else "no_match")
        row = await opp_row(bed, opp.id)
        assert row.status in ("closed", "matched")
        assert (
            await bed.scalar(
                "SELECT count(*) FROM user_blocks WHERE status = 'active' AND blocker_id = :a",
                a=opp.low,
            )
            >= 1
        )
        await bed.sql("DELETE FROM user_blocks")
    assert outcomes <= {"match_then_ended", "no_match"}


async def test_block_racing_a_vote_is_either_before_or_after_never_torn(bed: Bed) -> None:
    for round_ in range(ROUNDS):
        if round_:
            await bed.sql("DELETE FROM matchmaking_pairs")
            await bed.sql("DELETE FROM user_blocks")
        woman, man, _pair = await one_pair(bed) if round_ == 0 else (await _fresh_pair(bed, round_))
        voter = await cupid(bed, f"Voter{round_}")
        item = (await bed.assign(voter, 1)).items[0]
        results = await asyncio.gather(
            _safe(vote(bed, voter, item.assignment.id, "fit")),
            _safe(block_by_account(bed, voter, man)),
        )
        assert not isinstance(results[1], Exception), results[1]
        voted = await bed.scalar(
            "SELECT count(*) FROM evaluations WHERE cupid_account_id = :c", c=voter
        )
        (row,) = [r for r in await bed.assignments(voter) if r.id == item.assignment.id]
        if voted:  # the vote committed first: history intact, assignment completed
            assert row.status == "completed"
        else:  # the block won: the vote was refused and the assignment was left without a vote
            assert row.status in ("released", "invalidated", "expired")
            assert isinstance(results[0], Exception)
        assert woman


async def _fresh_pair(bed: Bed, index: int) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    from datetime import date

    woman = await bed.person(f"Ana{index}", born=date(1980 + index, 3, 1), age=(25, 60))
    man = await bed.person(
        f"Ben{index}", gender="man", genders=("woman",), born=date(1980 + index, 5, 2), age=(25, 60)
    )
    await bed.generate()
    row = await bed.pair_status(woman, man)
    assert row is not None and row.status == "active"
    return woman, man, row.id


async def test_two_simultaneous_blocks_create_one_row(bed: Bed) -> None:
    opp = await make_opp(bed)
    results = await asyncio.gather(
        *(_safe(block_by_account(bed, opp.low, opp.high)) for _ in range(4))
    )
    assert not any(isinstance(r, Exception) for r in results), results
    assert sum(1 for r in results if getattr(r, "created", False)) == 1
    assert await bed.scalar("SELECT count(*) FROM user_blocks WHERE status = 'active'") == 1


async def test_mutual_simultaneous_blocks_do_not_deadlock(bed: Bed) -> None:
    opp = await make_opp(bed)
    results = await asyncio.gather(
        _safe(block_by_account(bed, opp.low, opp.high)),
        _safe(block_by_account(bed, opp.high, opp.low)),
    )
    assert not any(isinstance(r, Exception) for r in results), results
    assert await bed.scalar("SELECT count(*) FROM user_blocks WHERE status = 'active'") == 2
