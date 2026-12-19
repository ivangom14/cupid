"""Caps per person, deferral and exposure balance (ADR 0019 §3, §5)."""

import uuid
from datetime import date

import pytest

from tests.connections.test_engine_helpers import (
    generate,
    lazy,
    make_supported,
    opportunities,
    people,
    policy,
    supported_cupids,
)
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _three_pairs_of_one_woman(bed: Bed, n: int = 3) -> tuple[uuid.UUID, list[uuid.UUID]]:
    voters = await supported_cupids(bed)
    woman, first = await people(bed, "P0", born_day=1)
    men = [first]
    await make_supported(bed, woman, first, voters)
    for i in range(1, n):
        extra = await bed.person(
            f"P{i}M", gender="man", genders=("woman",), born=date(1991, 5, 1 + i)
        )
        men.append(extra)
        await make_supported(bed, woman, extra, voters)
    return woman, men


async def test_a_person_at_the_pending_cap_defers_the_next_pair_instead_of_dropping_it(
    bed: Bed,
) -> None:
    policy(bed, max_pending_per_person=1, max_open_per_person=5)
    await _three_pairs_of_one_woman(bed, 2)
    report = await generate(bed)
    assert (report.created, report.deferred_caps) == (1, 1)
    assert len(await opportunities(bed)) == 1
    # Still capped on the next pass; nothing is lost or duplicated.
    again = await generate(bed)
    assert (again.created, again.deferred_caps) == (0, 1)


async def test_deciding_frees_a_pending_slot_for_the_deferred_pair(bed: Bed) -> None:
    policy(bed, max_pending_per_person=1, max_open_per_person=5)
    woman, _men = await _three_pairs_of_one_woman(bed, 2)
    await generate(bed)
    await bed.sql(
        "UPDATE connection_participants SET state = 'interested', decided_at = now()"
        " WHERE account_id = :a",
        a=woman,
    )
    report = await generate(bed)
    assert report.created == 1 and len(await opportunities(bed)) == 2


async def test_the_open_cap_counts_every_individual_state(bed: Bed) -> None:
    policy(bed, max_pending_per_person=3, max_open_per_person=3)
    woman, _men = await _three_pairs_of_one_woman(bed, 4)
    await generate(bed)
    await bed.sql(
        "UPDATE connection_participants SET state = 'declined', decided_at = now()"
        " WHERE account_id = :a",
        a=woman,
    )
    report = await generate(bed)
    assert report.created == 0 and report.deferred_caps == 1  # 3 open, none pending: still capped
    assert len(await opportunities(bed)) == 3


async def test_an_expired_opportunity_frees_the_cap(bed: Bed) -> None:
    from cupid_api.modules.connections.application.expiry import expire_due
    from tests.connections.test_engine_helpers import cctx

    policy(bed, max_pending_per_person=1, max_open_per_person=1)
    await _three_pairs_of_one_woman(bed, 2)
    await generate(bed)
    bed.h.clock.advance(days=15)
    async with bed.sm() as s:
        assert await expire_due(s, cctx(bed), bed.now) == 1
        await s.commit()
    report = await generate(bed)
    # The expired pair is not re-created for the same cycle; the deferred one now fits.
    assert report.created == 1 and report.deferred_caps == 0
    assert len(await opportunities(bed)) == 2


async def test_the_less_exposed_pair_is_created_first(bed: Bed) -> None:
    voters = await supported_cupids(bed)
    a, b = await people(bed, "X", born_day=1)
    c, d = await people(bed, "Y", born_day=2)
    e, f = await people(bed, "Z", born_day=3)
    await make_supported(bed, a, b, voters)
    await generate(bed)  # a and b now have one open opportunity each
    # Support (a, d-like man) first so it is OLDER than (e, f); balance must still prefer (e, f).
    g = await bed.person("GM", gender="man", genders=("woman",), born=date(1990, 1, 1))
    await make_supported(bed, a, g, voters)
    await make_supported(bed, e, f, voters)
    assert (await generate(bed)).created == 2
    rows = await opportunities(bed)
    order = [{r.account_low, r.account_high} for r in rows]
    assert order[1] == {e, f} and order[2] == {a, g}
    assert c and d  # (kept: two more people exist in the community)


async def test_lazy_generation_respects_the_caps_too(bed: Bed) -> None:
    policy(bed, max_pending_per_person=1, max_open_per_person=5)
    woman, _men = await _three_pairs_of_one_woman(bed, 3)
    assert await lazy(bed, woman) == 1
    assert await lazy(bed, woman) == 0
