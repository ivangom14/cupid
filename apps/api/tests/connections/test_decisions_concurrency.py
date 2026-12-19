"""Real concurrency (separate sessions on real PostgreSQL): one match, serialised reversals."""

import asyncio
import uuid
from typing import Any

import pytest

from cupid_api.modules.connections.application.errors import ConnectionError_
from tests.connections.factory import (
    decide_as,
    events,
    make_opp,
    matches,
    operations_of,
    opp_row,
    pair_lock,
    part_state,
    revert_as,
)
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def test_two_simultaneous_acceptances_make_exactly_one_match(bed: Bed) -> None:
    for _ in range(4):  # a few rounds: the race must never produce two matches or none
        opp = await make_opp(bed)
        a, b = await asyncio.gather(
            decide_as(bed, opp, opp.low, "interested"), decide_as(bed, opp, opp.high, "interested")
        )
        ids = {r.match_id for r in (a, b) if r.match_id is not None}
        assert len(ids) == 1  # exactly one of them (the second to commit) created it
        assert sum(r.match_id is not None for r in (a, b)) == 1
        assert (await opp_row(bed, opp.id)).status == "matched"
        assert await pair_lock(bed, opp.pair_id) == "matched"
    assert len(await matches(bed)) == 4
    assert len(await events(bed, "match_created")) == 4


async def test_the_same_acceptance_sent_many_times_at_once_is_one_change(bed: Bed) -> None:
    opp = await make_opp(bed)
    op = uuid.uuid4()
    results = await asyncio.gather(
        *(decide_as(bed, opp, opp.low, "interested", op) for _ in range(8))
    )
    assert sorted(r.replayed for r in results) == [False] + [True] * 7
    assert len({r.recorded_at for r in results}) == 1
    assert len(await operations_of(bed, opp.low)) == 1
    assert len(await events(bed, "decision_recorded")) == 1


async def test_many_different_operations_with_the_same_decision_record_it_once(bed: Bed) -> None:
    opp = await make_opp(bed)
    results = await asyncio.gather(*(decide_as(bed, opp, opp.low, "interested") for _ in range(6)))
    assert sum(not r.replayed for r in results) == 1
    assert len(await events(bed, "decision_recorded")) == 1


async def test_opposite_decisions_at_once_keep_one_of_them(bed: Bed) -> None:
    opp = await make_opp(bed)
    outcomes: list[Any] = await asyncio.gather(
        *(decide_as(bed, opp, opp.low, "interested") for _ in range(4)),
        *(decide_as(bed, opp, opp.low, "declined") for _ in range(4)),
        return_exceptions=True,
    )
    winners = [o for o in outcomes if not isinstance(o, Exception) and not o.replayed]
    assert len(winners) == 1
    assert all(
        isinstance(o, ConnectionError_) and o.code.value == "decision_conflict"
        for o in outcomes
        if isinstance(o, Exception)
    )
    assert (await part_state(bed, opp.rec[opp.low])).state == winners[0].state


async def test_withdraw_against_the_other_acceptance_never_leaves_a_half_match(bed: Bed) -> None:
    """Either the withdrawal wins (no match) or the acceptance does (match + already_matched)."""
    for _ in range(6):
        opp = await make_opp(bed)
        await decide_as(bed, opp, opp.low, "interested")
        raced: list[Any] = list(
            await asyncio.gather(
                decide_as(bed, opp, opp.high, "interested"),
                revert_as(bed, opp, opp.low, "withdraw"),
                return_exceptions=True,
            )
        )
        accept, withdraw = raced
        rows = [m for m in await matches(bed) if m.opportunity_id == opp.id]
        status = (await opp_row(bed, opp.id)).status
        if isinstance(withdraw, ConnectionError_):  # the acceptance created the match first
            assert withdraw.code.value == "already_matched" and withdraw.match_id == rows[0].id
            assert status == "matched" and len(rows) == 1 and accept.match_id == rows[0].id
        else:  # the withdrawal came first: the late acceptance finds nobody interested
            assert withdraw.state == "pending" and not isinstance(accept, Exception)
            assert accept.match_id is None and rows == [] and status == "open"


async def test_two_requests_with_one_operation_id_for_two_subjects_cannot_both_win(
    bed: Bed,
) -> None:
    first, second = await make_opp(bed), await make_opp(bed)
    # Two different people (one per opportunity) may share an UUID; the SAME person may not use it
    # for two recommendations at once.
    person = first.low
    from cupid_api.modules.connections.application import decisions
    from cupid_api.modules.connections.domain.rules import Decision
    from tests.connections.factory import conn_ctx

    # Make `person` a participant of the second opportunity too (a fixture shortcut).
    await bed.sql(
        "UPDATE connection_participants SET account_id = :p WHERE id = :r",
        p=person,
        r=second.rec[second.low],
    )
    op = uuid.uuid4()

    async def go(rec: uuid.UUID) -> Any:
        async with bed.sm() as s:
            return await decisions.decide(
                s, conn_ctx(bed), person, rec, Decision.INTERESTED, op, bed.now
            )

    outcomes: list[Any] = list(
        await asyncio.gather(
            go(first.rec[first.low]), go(second.rec[second.low]), return_exceptions=True
        )
    )
    ok = [o for o in outcomes if not isinstance(o, Exception)]
    bad = [o for o in outcomes if isinstance(o, Exception)]
    assert len(ok) == 1 and len(bad) == 1
    assert isinstance(bad[0], ConnectionError_) and bad[0].code.value == "operation_id_reused"
    assert len(await operations_of(bed, person)) == 1
