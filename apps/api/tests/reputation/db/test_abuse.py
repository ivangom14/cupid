"""Anti-abuse rules with real data, and their hold on the ranking."""

import pytest

from cupid_api.modules.reputation.application import operator
from tests.matchmaking.helpers import Bed
from tests.reputation.db.helpers import (
    account,
    cupid,
    easy_policy,
    ledger,
    outcome,
    recompute,
    rep_ctx,
    row,
)

pytestmark = pytest.mark.db


async def _kinds(bed: Bed) -> list[str]:
    rows = await bed.sql("SELECT kind FROM reputation_anomalies ORDER BY id")
    return [r.kind for r in rows]


async def test_recommending_a_person_the_cupid_matched_with_is_neutral(bed: Bed) -> None:
    who = await cupid(bed)
    friend = await account(bed)
    low, high = sorted([who, friend])
    await bed.sql(
        "INSERT INTO matches (id, account_low, account_high, status, rules_version) VALUES"
        " (gen_random_uuid(), :l, :h, 'active', 't')",
        l=low,
        h=high,
    )
    await outcome(bed, who, "match", low=friend)
    await recompute(bed, who)
    got = await row(bed, who)
    assert (got.resolved, got.connections) == (0, 0)
    assert await _kinds(bed) == ["close_contact"]


async def test_reciprocal_credit_is_neutral(bed: Bed) -> None:
    first, second = await cupid(bed, "Uno"), await cupid(bed, "Dos")
    await outcome(bed, first, "match", low=second)  # first recommends second
    await outcome(bed, second, "match", low=first)  # second recommends first
    await recompute(bed, first)
    assert (await row(bed, first)).connections == 0
    assert "reciprocal_credit" in await _kinds(bed)


async def test_concentration_holds_and_an_operator_releases(bed: Bed) -> None:
    easy_policy(bed, max_successes_per_person=1, hold_open_anomalies=2)
    who = await cupid(bed)
    star = await account(bed)
    for _ in range(3):
        await outcome(bed, who, "match", low=star)
    await recompute(bed, who)
    got = await row(bed, who)
    assert got.connections == 1 and got.on_hold is True
    assert await _kinds(bed) == ["person_concentration", "person_concentration"]
    await recompute(bed, who)
    assert len(await ledger(bed, who, "anomaly_detected")) == 2
    assert len(await ledger(bed, who, "ranking_hold")) == 1
    async with bed.sm() as s:
        items = await operator.open_anomalies(s)
    assert await operator.dismiss_anomaly(bed.sm, rep_ctx(bed), items[0]["id"], "ana", bed.now)
    got = await row(bed, who)
    assert got.on_hold is False and got.connections == 1  # still neutral
    assert len(await ledger(bed, who, "ranking_released")) == 1
    assert not await operator.dismiss_anomaly(bed.sm, rep_ctx(bed), items[0]["id"], "ana", bed.now)
