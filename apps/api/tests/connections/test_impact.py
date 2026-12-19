"""«Mi impacto» (ADR 0019 §7, ADR 0020 §10): own aggregates, valid votes only, no leaks."""

import uuid

import pytest

from cupid_api.modules.connections.application import impact
from cupid_api.modules.connections.application.errors import ConnectionError_
from cupid_api.modules.evaluations.application.invalidation import invalidate
from cupid_api.modules.evaluations.application.support_queries import cupid_supported_pairs
from tests.connections.factory import conn_ctx, decide_as, make_opp, matched_opp
from tests.evaluations.helpers import assigned, cupid, ev_ctx, vote
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _impact(bed: Bed, who: uuid.UUID):  # type: ignore[no-untyped-def]
    async with bed.sm() as s:
        return await impact.cupid_impact(s, conn_ctx(bed), who, bed.now)


async def test_a_contributing_cupid_counts_the_recommendation_but_not_yet_a_connection(
    bed: Bed,
) -> None:
    opp = await make_opp(bed)
    got = await _impact(bed, opp.cupids[0])
    assert (got.evaluated, got.fits, got.supported_pairs) == (1, 1, 1)
    assert (got.recommendations, got.connections) == (1, 0)
    assert got.attribution_version == "attr-1"
    await decide_as(bed, opp, opp.low)  # one acceptance is not a connection
    assert (await _impact(bed, opp.cupids[0])).connections == 0


async def test_every_contributing_cupid_gets_the_connection_once(bed: Bed) -> None:
    opp, _match = await matched_opp(bed)
    for who in opp.cupids:
        got = await _impact(bed, who)
        assert (got.recommendations, got.connections) == (1, 1)
    async with bed.sm() as s:
        assert await cupid_supported_pairs(s, opp.cupids[0]) == 1


async def test_the_connection_still_counts_after_it_is_ended_and_says_nothing_else(
    bed: Bed,
) -> None:
    from cupid_api.modules.connections.application import matches as match_uc

    opp, match_id = await matched_opp(bed)
    async with bed.sm() as s:
        await match_uc.end_match(s, conn_ctx(bed), opp.low, match_id, uuid.uuid4(), bed.now)
    got = await _impact(bed, opp.cupids[0])
    assert got.connections == 1
    assert set(got.model_dump(by_alias=True)) == {
        "evaluated",
        "fits",
        "supportedPairs",
        "recommendations",
        "connections",
        "attributionVersion",
    }


async def test_a_vote_after_the_opportunity_is_not_attributed(bed: Bed) -> None:
    from tests.connections.factory import open_opportunity
    from tests.evaluations.helpers import cupids, one_pair, vote_new

    # The late Cupid receives the pair BEFORE it is supported and votes AFTER the opportunity.
    late = await cupid(bed, "Late")
    _w, _m, pair_id = await one_pair(bed)
    item = await assigned(bed, late)
    for voter in await cupids(bed, 5, prefix="Early"):
        await vote_new(bed, voter, "fit")
    await open_opportunity(bed, pair_id)
    await vote(bed, late, item.assignment.id, "fit")
    got = await _impact(bed, late)
    assert got.evaluated == 1 and got.recommendations == 0 and got.connections == 0


async def test_an_invalidated_vote_stops_counting_and_nothing_else_changes(bed: Bed) -> None:
    opp, _match = await matched_opp(bed)
    victim, bystander = opp.cupids[0], opp.cupids[1]
    report = await invalidate(
        bed.sm,
        ev_ctx(bed),
        cupid_id=victim,
        reason="fraud_confirmed",
        actor="op",
        now=bed.now,
        confirm=True,
    )
    assert report.votes == 1
    got = await _impact(bed, victim)
    # The effort stays (they did evaluate); the contributions that relied on it stop counting.
    assert got.fits == 1
    assert (got.recommendations, got.connections, got.supported_pairs) == (0, 0, 0)
    assert (await _impact(bed, bystander)).connections == 1
    assert await bed.scalar("SELECT count(*) FROM connection_evidence") == 5  # nothing was touched


async def test_a_person_who_is_not_a_cupid_gets_403(bed: Bed) -> None:
    only_seeking = await bed.person("Solo", cupid=False)
    with pytest.raises(ConnectionError_) as caught:
        await _impact(bed, only_seeking)
    assert (caught.value.status, caught.value.code.value) == (403, "cupid_role_required")


async def test_a_cupid_without_contributions_has_zeros(bed: Bed) -> None:
    fresh = await cupid(bed, "Fresh")
    got = await _impact(bed, fresh)
    assert (got.evaluated, got.supported_pairs, got.recommendations, got.connections) == (
        0,
        0,
        0,
        0,
    )
