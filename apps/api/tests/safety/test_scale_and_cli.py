"""Constant number of queries for any number of pairs, the CLI and the privacy of its output."""

import json
import sys

import pytest
from sqlalchemy import event

from cupid_api.modules.safety.application.policy import authorize_cupid_members, authorize_pairs
from cupid_api.modules.safety.application.stats import collect_stats
from cupid_api.modules.safety.domain.vocabulary import InteractionContext, RestrictionKind
from tests.matchmaking.helpers import Bed
from tests.safety.helpers import block_by_account, reconcile, restrict

pytestmark = pytest.mark.db


async def _count_queries(bed: Bed, work: object) -> int:
    seen: list[str] = []
    engine = bed.sm.kw["bind"].sync_engine

    def hook(conn: object, cursor: object, statement: str, *args: object) -> None:
        seen.append(statement)

    event.listen(engine, "before_cursor_execute", hook)
    try:
        await work  # type: ignore[misc]
    finally:
        event.remove(engine, "before_cursor_execute", hook)
    return len(seen)


async def test_policy_queries_are_constant_in_the_number_of_pairs(bed: Bed) -> None:
    people = [await bed.person(f"P{i}", index=False) for i in range(24)]
    await block_by_account(bed, people[0], people[1])
    await restrict(bed, people[2], RestrictionKind.CONTACT)

    async def pairs(n: int) -> None:
        async with bed.sm() as s:
            wanted = [(people[i], people[i + 1]) for i in range(n)]
            await authorize_pairs(s, wanted, InteractionContext.MATCH, bed.now)

    async def members(n: int) -> None:
        async with bed.sm() as s:
            await authorize_cupid_members(s, people[-1], people[:n], bed.now)

    small, large = await _count_queries(bed, pairs(2)), await _count_queries(bed, pairs(20))
    assert small == large
    small_m, large_m = await _count_queries(bed, members(2)), await _count_queries(bed, members(20))
    assert small_m == large_m


async def test_verdicts_of_the_batch_functions_are_correct(bed: Bed) -> None:
    a, b, c, d = [await bed.person(n, index=False) for n in "ABCD"]
    await block_by_account(bed, a, b)
    await restrict(bed, c, RestrictionKind.CONTACT)
    async with bed.sm() as s:
        got = await authorize_pairs(
            s, [(a, b), (b, a), (a, c), (a, d), (c, d)], InteractionContext.MATCH, bed.now
        )
    assert got == {(a, b): False, (b, a): False, (a, c): False, (a, d): True, (c, d): False}


async def test_stats_are_counts_only(bed: Bed) -> None:
    a, b = await bed.person("A", index=False), await bed.person("B", index=False)
    await block_by_account(bed, a, b)
    await restrict(bed, a, RestrictionKind.PUBLISH)
    async with bed.sm() as s:
        stats = await collect_stats(s, bed.now)
    assert stats["blocks"]["active"] == 1
    assert stats["restrictions"]["inForceByKind"] == {"publish": 1}
    assert str(a) not in json.dumps(stats) and str(b) not in json.dumps(stats)


async def test_reconcile_function_is_idempotent(bed: Bed) -> None:
    a = await bed.person("A", index=False)
    await restrict(bed, a, RestrictionKind.EVALUATE, hours=1)
    bed.h.clock.advance(hours=2)
    assert await reconcile(bed) == 1 and await reconcile(bed) == 0


def test_cli_parser_exposes_stats_and_reconcile(capsys: pytest.CaptureFixture[str]) -> None:
    from cupid_api.modules.safety import cli

    with pytest.raises(SystemExit):
        cli.main(["nope"])
    assert "invalid choice" in capsys.readouterr().err
    assert sys.modules["cupid_api.modules.safety.cli"].main
