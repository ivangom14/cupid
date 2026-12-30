"""Phase 14 (ADR 0032): controlled test accounts and real people never meet.

No pair is generated across cohorts, a Cupido never gets a pair of the other cohort, the safety
policy refuses any cross-cohort interaction, and the operator statistics leave test accounts out.
"""

import uuid

import pytest

from cupid_api.modules.connections.application.stats import collect_stats as funnel_stats
from cupid_api.modules.matchmaking.application.queries import collect_stats
from cupid_api.modules.safety.application.policy import (
    authorize_cupid_members,
    authorize_pairs,
)
from cupid_api.modules.safety.application.policy import (
    test_accounts_among as flagged_among,
)
from cupid_api.modules.safety.domain.vocabulary import InteractionContext
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _as_test_account(bed: Bed, account_id: uuid.UUID, local: str) -> None:
    await bed.sql(
        "UPDATE accounts SET email = :e, is_test_account = true WHERE id = :a",
        e=f"{local}full@example.com",
        a=account_id,
    )
    await bed.refresh(account_id)


async def test_pairs_are_only_generated_inside_each_cohort(bed: Bed) -> None:
    real_w = await bed.person("RealW", gender="woman", genders=("man",))
    real_m = await bed.person("RealM", gender="man", genders=("woman",))
    test_w = await bed.person("TestW", gender="woman", genders=("man",))
    test_m = await bed.person("TestM", gender="man", genders=("woman",))
    await _as_test_account(bed, test_w, "testw")
    await _as_test_account(bed, test_m, "testm")
    await bed.generate()
    pairs = {frozenset((r.account_low, r.account_high)) for r in await bed.pair_rows("active")}
    assert pairs == {frozenset((real_w, real_m)), frozenset((test_w, test_m))}
    async with bed.sm() as s:
        assert await flagged_among(s, [real_w, real_m, test_w, test_m]) == {test_w, test_m}


async def test_a_cupid_only_sees_pairs_of_its_own_cohort(bed: Bed) -> None:
    real_w = await bed.person("RealW", gender="woman", genders=("man",))
    real_m = await bed.person("RealM", gender="man", genders=("woman",))
    test_w = await bed.person("TestW", gender="woman", genders=("man",))
    test_m = await bed.person("TestM", gender="man", genders=("woman",))
    real_cupid = await bed.person("RealCupid", seeking=False)
    test_cupid = await bed.person("TestCupid", seeking=False)
    for who, local in ((test_w, "a"), (test_m, "b"), (test_cupid, "c")):
        await _as_test_account(bed, who, local)
    real_pair = await bed.make_pair(real_w, real_m)
    test_pair = await bed.make_pair(test_w, test_m)
    await bed.assign(real_cupid, want=5)
    await bed.assign(test_cupid, want=5)
    assert {r.pair_id for r in await bed.assignments(real_cupid)} == {real_pair}
    assert {r.pair_id for r in await bed.assignments(test_cupid)} == {test_pair}
    async with bed.sm() as s:
        members = await authorize_cupid_members(s, real_cupid, [real_w, test_w], bed.now)
        verdicts = await authorize_pairs(
            s, [(real_w, real_m), (real_w, test_m), (test_w, test_m)], InteractionContext.MATCH,
            bed.now,
        )  # fmt: skip
    assert members == {real_w: True, test_w: False}
    assert verdicts == {(real_w, real_m): True, (real_w, test_m): False, (test_w, test_m): True}


async def test_operator_statistics_leave_test_accounts_out(bed: Bed) -> None:
    real_w = await bed.person("RealW", gender="woman", genders=("man",))
    real_m = await bed.person("RealM", gender="man", genders=("woman",))
    test_w = await bed.person("TestW", gender="woman", genders=("man",))
    test_m = await bed.person("TestM", gender="man", genders=("woman",))
    await _as_test_account(bed, test_w, "a")
    await _as_test_account(bed, test_m, "b")
    await bed.make_pair(real_w, real_m)
    await bed.make_pair(test_w, test_m)
    async with bed.sm() as s:
        stats = await collect_stats(s)
        funnel = await funnel_stats(s, bed.now)
    assert stats["candidates"] == 2
    assert stats["testAccountsExcluded"] == 2
    assert stats["pairsByStatus"] == {"active": 1}
    assert funnel["pairs"]["generated"] == 1
