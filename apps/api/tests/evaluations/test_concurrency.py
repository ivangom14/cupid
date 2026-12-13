"""Real concurrency (separate sessions on real PostgreSQL): idempotency and exact counters."""

import asyncio
import uuid
from datetime import date
from typing import Any

import pytest
from psycopg import errors as pg_errors
from sqlalchemy.exc import DBAPIError

from cupid_api.modules.evaluations.application import record
from cupid_api.modules.matchmaking.application.errors import AssignmentError
from tests.evaluations.helpers import assigned, cupid, cupids, cycle_row, one_pair, vote, votes
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def test_the_same_operation_sent_many_times_at_once_makes_one_vote(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    op = uuid.uuid4()
    results = await asyncio.gather(
        *(vote(bed, c, item.assignment.id, "fit", op) for _ in range(12))
    )
    assert sorted(r.replayed for r in results) == [False] + [True] * 11
    assert len({r.recorded_at for r in results}) == 1  # everyone got the ORIGINAL result
    assert len(await votes(bed)) == 1
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.valid_count, cycle.distinct_cupids) == (1, 1, 1)
    assert await bed.scalar("SELECT fits + no_fits FROM evaluation_cupid_daily") == 1


async def test_many_operations_on_the_same_assignment_make_one_vote(bed: Bed) -> None:
    await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    outcomes: list[Any] = await asyncio.gather(
        *(vote(bed, c, item.assignment.id, "fit") for _ in range(8)),
        *(vote(bed, c, item.assignment.id, "no_fit") for _ in range(8)),
        return_exceptions=True,
    )
    winners = [o for o in outcomes if not isinstance(o, Exception) and not o.replayed]
    assert len(winners) == 1
    fails = [o for o in outcomes if isinstance(o, Exception)]
    assert all(isinstance(e, AssignmentError) and e.status == 409 for e in fails)
    [row] = await votes(bed)
    assert row.decision == winners[0].decision.value  # never replaced by the loser
    assert len(fails) == 8  # the other side lost every race


async def test_many_cupids_on_one_pair_keep_the_counters_exact(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 12)
    items = [await assigned(bed, p) for p in people]
    decisions = ["fit" if i % 3 else "no_fit" for i in range(12)]  # 8 fits, 4 no_fits
    results = await asyncio.gather(
        *(
            vote(bed, p, it.assignment.id, d)
            for p, it, d in zip(people, items, decisions, strict=True)
        )
    )
    assert all(not r.replayed for r in results)
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits, cycle.valid_count, cycle.distinct_cupids) == (8, 4, 12, 12)
    assert len(await votes(bed, pair_id=pair_id, status="valid")) == 12
    pair = (await bed.pair_rows())[0]
    assert pair.assigned_count == 12  # every vote kept its plaza
    assert await bed.scalar("SELECT sum(evaluated) FROM matchmaking_exposure") == 24  # 2 members
    days = await bed.sql("SELECT fits + no_fits AS n FROM evaluation_cupid_daily")
    assert sorted(d.n for d in days) == [1] * 12


async def test_one_cupid_voting_on_several_pairs_at_once_counts_each_once(bed: Bed) -> None:
    for i in range(3):
        await bed.person(f"W{i}", born=date(1992, 1, 1 + i))
        await bed.person(
            f"M{i}",
            gender="man",
            genders=("woman",),
            born=date(1991, 1, 1 + i),
        )
    bed.config(on_demand_seeds=0)
    await bed.generate()
    c = await cupid(bed, "C0")
    items = (await bed.assign(c, 3)).items
    assert len(items) == 3
    await asyncio.gather(*(vote(bed, c, it.assignment.id, "fit") for it in items))
    assert len(await votes(bed)) == 3
    assert await bed.scalar("SELECT fits FROM evaluation_cupid_daily") == 3


async def test_a_deadlock_is_retried_with_the_same_operation(
    bed: Bed, monkeypatch: pytest.MonkeyPatch
) -> None:
    await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    real = record._record_once
    calls = {"n": 0}

    async def flaky(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise DBAPIError("stmt", {}, pg_errors.DeadlockDetected("deadlock"))
        return await real(*args, **kwargs)

    monkeypatch.setattr(record, "_record_once", flaky)
    receipt = await vote(bed, c, item.assignment.id, "fit")
    assert calls["n"] == 2 and receipt.replayed is False
    assert len(await votes(bed)) == 1
