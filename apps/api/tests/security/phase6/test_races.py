"""Phase 6 review: races a hostile or unlucky client can provoke (real concurrent sessions)."""

import asyncio
import uuid
from datetime import timedelta
from typing import Any

import pytest

from cupid_api.modules.matchmaking.application.assignment import expire_assignments
from cupid_api.modules.matchmaking.application.errors import AssignmentError
from tests.evaluations.helpers import assigned, cupid, cupids, cycle_row, one_pair, vote, votes
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _settled(bed: Bed, pair_id: uuid.UUID) -> None:
    """Invariants that must hold whatever interleaving happened."""
    rows = await votes(bed)
    for v in rows:
        status = await bed.scalar(
            "SELECT status FROM matchmaking_assignments WHERE id = :a", a=v.assignment_id
        )
        assert status == "completed", (v.id, status)  # a vote always completed its assignment
    cycle = await cycle_row(bed, pair_id)
    valid = [v for v in rows if v.status == "valid"]
    if cycle is None:
        assert not valid
    else:
        assert cycle.valid_count == len(valid) == cycle.fits + cycle.no_fits
        assert cycle.fits == sum(1 for v in valid if v.decision == "fit")
    daily = await bed.scalar("SELECT coalesce(sum(fits + no_fits), 0) FROM evaluation_cupid_daily")
    assert int(daily) == len(rows)
    evaluated = await bed.scalar("SELECT coalesce(sum(evaluated), 0) FROM matchmaking_exposure")
    assert int(evaluated) == 2 * len(rows)  # both members of the pair, once per vote


async def test_same_operation_with_opposite_decisions_at_once_records_one_vote(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    op = uuid.uuid4()
    out: list[Any] = await asyncio.gather(
        *(vote(bed, c, item.assignment.id, d, op) for d in ["fit", "no_fit"] * 6),
        return_exceptions=True,
    )
    ok = [o for o in out if not isinstance(o, Exception)]
    bad = [o for o in out if isinstance(o, Exception)]
    assert len([o for o in ok if not o.replayed]) == 1
    assert all(isinstance(e, AssignmentError) and e.status == 409 for e in bad)
    [row] = await votes(bed)
    assert all(o.decision.value == row.decision for o in ok)  # nobody was told the other one
    await _settled(bed, pair_id)


async def test_the_same_operation_id_used_by_many_cupids_at_once_makes_one_vote_each(
    bed: Bed,
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 6)
    items = [await assigned(bed, p) for p in people]
    op = uuid.uuid4()
    results = await asyncio.gather(
        *(vote(bed, p, i.assignment.id, "fit", op) for p, i in zip(people, items, strict=True))
    )
    assert all(not r.replayed for r in results)
    assert len(await votes(bed)) == 6
    assert (await cycle_row(bed, pair_id)).distinct_cupids == 6
    await _settled(bed, pair_id)


async def test_a_vote_racing_the_invalidation_of_its_pair_is_all_or_nothing(bed: Bed) -> None:
    woman, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 8)
    items = [await assigned(bed, p) for p in people]

    async def withdraw() -> None:
        await bed.sql(
            "UPDATE consent_records SET status = 'withdrawn' WHERE account_id = :a", a=woman
        )
        await bed.refresh(woman)

    out: list[Any] = await asyncio.gather(
        *(vote(bed, p, i.assignment.id, "fit") for p, i in zip(people, items, strict=True)),
        withdraw(),
        return_exceptions=True,
    )
    for o in out[:-1]:
        assert not isinstance(o, Exception) or (
            isinstance(o, AssignmentError) and o.status in (404, 410)
        ), o
    assert await bed.scalar("SELECT status FROM matchmaking_pairs WHERE id = :p", p=pair_id) == (
        "invalidated"
    )
    assert (
        await bed.scalar(
            "SELECT count(*) FROM matchmaking_assignments WHERE status IN ('assigned','viewed')"
        )
        == 0
    )
    await _settled(bed, pair_id)


async def test_a_vote_racing_the_expiry_sweep_is_all_or_nothing(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 8)
    items = [await assigned(bed, p) for p in people]
    late = bed.now + timedelta(days=3000)  # far beyond the new expiry: the sweep expires them all

    async def sweep() -> None:
        async with bed.sm() as s:
            await expire_assignments(s, bed.ctx, late)
            await s.commit()

    # Valid for the voters (clock now), expired for the sweep (clock `late`).
    await bed.sql(
        "UPDATE matchmaking_assignments SET expires_at = :t", t=bed.now + timedelta(days=1)
    )
    out: list[Any] = await asyncio.gather(
        *(vote(bed, p, i.assignment.id, "no_fit") for p, i in zip(people, items, strict=True)),
        sweep(),
        return_exceptions=True,
    )
    for o in out[:-1]:
        assert not isinstance(o, Exception) or (
            isinstance(o, AssignmentError) and o.status == 410
        ), o
    assert not isinstance(out[-1], Exception)
    await _settled(bed, pair_id)
    # Every assignment ended either completed (voted) or expired (not voted): none left open.
    statuses = {r.status for r in await bed.assignments()}
    assert statuses <= {"completed", "expired"}


async def test_a_vote_racing_the_loss_of_the_cupid_role_is_all_or_nothing(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 6)
    items = [await assigned(bed, p) for p in people]

    async def drop_role(who: uuid.UUID) -> None:
        await bed.sql(
            "UPDATE profiles SET is_cupid = false, is_seeking = true WHERE account_id = :a", a=who
        )

    out: list[Any] = await asyncio.gather(
        *(vote(bed, p, i.assignment.id, "fit") for p, i in zip(people, items, strict=True)),
        *(drop_role(p) for p in people[:3]),
        return_exceptions=True,
    )
    for o in out[:6]:
        assert not isinstance(o, Exception) or (
            isinstance(o, AssignmentError) and o.status in (403, 404, 410)
        ), o
    await _settled(bed, pair_id)
    # Afterwards nobody who lost the role and has not voted yet can vote.
    voted = {v.cupid_account_id for v in await votes(bed)}
    for p, i in zip(people[:3], items[:3], strict=True):
        if p not in voted:
            with pytest.raises(AssignmentError) as caught:
                await vote(bed, p, i.assignment.id, "fit")
            assert caught.value.status in (403, 410)  # 410: a racing request already closed it
