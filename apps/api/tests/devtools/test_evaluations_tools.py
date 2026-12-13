"""Synthetic evaluations tools (seed, clean, scenario helpers, bench pieces) on real PostgreSQL."""

import argparse
import random
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.devtools.evaluations import bench as bench_tool
from cupid_api.devtools.evaluations import clean as clean_tool
from cupid_api.devtools.evaluations import scenario as scenario_tool
from cupid_api.devtools.evaluations import seed as eval_seed
from cupid_api.devtools.matchmaking import scenario as mm_scenario
from cupid_api.devtools.matchmaking import seed as seed_tool
from cupid_api.devtools.matchmaking.common import GuardError, make_context, utcnow
from cupid_api.modules.evaluations.application.reconcile import reconcile
from cupid_api.modules.evaluations.bootstrap import build_context as build_evaluations
from cupid_api.modules.matchmaking.application.generation import run_generation
from tests.identity.conftest import make_settings


def plan(dataset: str, users: int = 120, seed: int = 5) -> seed_tool.SeedPlan:
    return seed_tool.SeedPlan(
        dataset=dataset, seed=seed, users=users, cupid_only=0.2, both=0.2, cities=3,
        city_mode="madrid_dense", pref_mode="mixed", photos="rows",
    )  # fmt: skip


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
async def sm(settings: Settings) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_engine(settings)
    yield create_sessionmaker(engine)
    await engine.dispose()


async def scalar(sm: async_sessionmaker[AsyncSession], sql: str, **params: object) -> int:
    async with sm() as session:
        value = await session.scalar(sa.text(sql), params)
        await session.rollback()
    return int(value or 0)


async def world(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path, *datasets: str
) -> None:
    for i, dataset in enumerate(datasets):
        await seed_tool.seed_dataset(
            settings, plan(dataset, seed=5 + i), password="synthetic-test-pass-42",
            media_root=tmp_path / "media", log=False,
        )  # fmt: skip
    for _ in range(3):
        await run_generation(sm, make_context(settings), utcnow(), max_seeds=300, reconcile=False)
    assert await scalar(sm, "SELECT count(*) FROM matchmaking_pairs WHERE status='active'") > 20


# ------------------------------------------------------------------------------------ seed
def test_decisions_and_operation_ids_are_reproducible() -> None:
    p = eval_seed.EvalPlan("d", seed=3, fit_rate=0.6)
    cupid, pair = uuid.uuid4(), uuid.uuid4()
    assert eval_seed.decide_vote(p, cupid, pair) == eval_seed.decide_vote(p, cupid, pair)
    assert eval_seed.operation_id(p, cupid, pair) == eval_seed.operation_id(p, cupid, pair)
    assert eval_seed.operation_id(p, cupid, pair) != eval_seed.operation_id(p, cupid, uuid.uuid4())
    fits = sum(
        eval_seed.decide_vote(p, uuid.uuid4(), uuid.uuid4()).value == "fit" for _ in range(2000)
    )
    assert 0.45 < fits / 2000 < 0.75  # around the requested rate


async def test_seed_votes_only_with_marked_cupids_through_the_real_services(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    await world(settings, sm, tmp_path, "ev1", "ev2")
    result = await eval_seed.seed_evaluations(
        settings, eval_seed.EvalPlan("ev1", seed=2, cupids=6, votes_per_cupid=4)
    )
    assert result.votes > 0 and result.fits + result.no_fits == result.votes
    assert await scalar(sm, "SELECT count(*) FROM evaluations") == result.votes
    # every voter is a Cupid MARKED in dataset ev1 (never ev2, never an unmarked account)
    assert (
        await scalar(
            sm,
            "SELECT count(*) FROM evaluations e WHERE NOT EXISTS (SELECT 1 FROM dev_synthetic_accounts d "
            "WHERE d.account_id = e.cupid_account_id AND d.dataset = 'ev1')",
        )
        == 0
    )
    # votes went through assignments the engine created (composite FK) and completed them
    assert (
        await scalar(
            sm,
            "SELECT count(*) FROM evaluations e JOIN matchmaking_assignments a ON a.id = e.assignment_id "
            "WHERE a.status = 'completed' AND a.close_reason = 'evaluated'",
        )
        == result.votes
    )
    # aggregates were written by the service: reconcile finds nothing
    report = await reconcile(sm, build_evaluations(settings, make_context(settings)), utcnow())
    assert report.clean and report.cycles_checked > 0
    # reproducible decisions: a second run adds votes only on pairs not seen before
    again = await eval_seed.seed_evaluations(
        settings, eval_seed.EvalPlan("ev1", seed=2, cupids=6, votes_per_cupid=4)
    )
    assert again.replays == 0
    assert await scalar(sm, "SELECT count(*) FROM evaluations") == result.votes + again.votes


async def test_seed_dry_run_and_yes_required(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await world(settings, sm, tmp_path, "ev1")
    monkeypatch.setattr(eval_seed, "load_settings", lambda _url=None: settings)
    base = ["--dataset", "ev1", "--cupids", "3"]
    assert await eval_seed._run(eval_seed.parse_args([*base, "--dry-run"])) == 0
    assert await eval_seed._run(eval_seed.parse_args(base)) == 2
    assert await scalar(sm, "SELECT count(*) FROM evaluations") == 0
    with pytest.raises(GuardError):
        eval_seed.plan_of(eval_seed.parse_args(["--dataset", "Bad Name"]))


# ----------------------------------------------------------------------------------- clean
async def test_clean_deletes_only_votes_of_the_dataset_and_reconciles(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    await world(settings, sm, tmp_path, "ev1", "ev2")
    one = await eval_seed.seed_evaluations(settings, eval_seed.EvalPlan("ev1", 2, 6, 5))
    two = await eval_seed.seed_evaluations(settings, eval_seed.EvalPlan("ev2", 3, 6, 5))
    assert one.votes and two.votes
    dry = await clean_tool.clean_evaluations(settings, sm, "ev1", apply=False)
    assert dry["votes"] == one.votes and dry["votesOfOthersKept"] == two.votes
    assert await scalar(sm, "SELECT count(*) FROM evaluations") == one.votes + two.votes
    done = await clean_tool.clean_evaluations(settings, sm, "ev1", apply=True)
    assert done["deleted"]["votes"] == one.votes
    assert (
        await scalar(sm, "SELECT count(*) FROM evaluations") == two.votes
    )  # the other dataset stays
    assert (
        await scalar(
            sm,
            "SELECT count(*) FROM evaluation_cupid_daily t JOIN dev_synthetic_accounts d "
            "ON d.account_id = t.cupid_account_id WHERE d.dataset = 'ev1'",
        )
        == 0
    )
    # aggregates follow the remaining votes (no stale counters of deleted votes)
    ev = build_evaluations(settings, make_context(settings))
    assert (await reconcile(sm, ev, utcnow())).clean
    assert (
        await scalar(sm, "SELECT coalesce(sum(valid_count),0) FROM evaluation_pair_cycles")
        == two.votes
    )
    # an unknown dataset deletes nothing
    nothing = await clean_tool.clean_evaluations(settings, sm, "nothing", apply=True)
    assert nothing["deleted"] == {"votes": 0, "daily": 0, "signals": 0}
    assert await scalar(sm, "SELECT count(*) FROM evaluations") == two.votes


async def test_clean_needs_yes_and_a_valid_dataset(
    settings: Settings, sm: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clean_tool, "load_settings", lambda _url=None: settings)
    args = argparse.Namespace(dataset="ev1", dry_run=False, yes=False, database_url=None)
    assert await clean_tool._run(args) == 2
    with pytest.raises(GuardError):
        await clean_tool._run(
            argparse.Namespace(dataset="X;", dry_run=True, yes=False, database_url=None)
        )


@pytest.mark.parametrize("env", ["staging", "production"])
def test_guards_refuse_deployed_environments_and_foreign_databases(env: str) -> None:
    from cupid_api.devtools.matchmaking.common import check_target

    def cfg(app_env: Any, name: str, host: str = "127.0.0.1") -> Settings:
        return Settings.model_construct(
            app_env=app_env,
            database_url=SecretStr(f"postgresql+psycopg://u:p@{host}:5432/{name}"),
        )

    with pytest.raises(GuardError):
        check_target(cfg(env, "cupid_bench"))
    with pytest.raises(GuardError):
        check_target(cfg("development", "cupid_prod"))
    with pytest.raises(GuardError):
        check_target(cfg("development", "cupid_bench", host="db.example.com"))
    # the benchmark additionally needs `bench` in the name
    with pytest.raises(GuardError):
        bench_tool.check_bench_database(cfg("development", "cupid_test"))
    assert "cupid_bench" in bench_tool.check_bench_database(cfg("development", "cupid_bench"))


# ---------------------------------------------------------------------------------- scenario
async def test_scenario_extra_cupids_are_marked_idempotent_and_vote(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    media = tmp_path / "media"
    result = await mm_scenario.setup(settings, "synthetic-test-pass-42", media_root=media)
    assert result["pairs"] > 5
    created = await scenario_tool.add_extra_cupids(settings, 3, "synthetic-test-pass-42", media)
    assert created == 3
    assert await scenario_tool.add_extra_cupids(settings, 3, "synthetic-test-pass-42", media) == 0
    assert (
        await scalar(
            sm,
            "SELECT count(*) FROM profiles p JOIN dev_synthetic_accounts d ON d.account_id = p.account_id "
            "WHERE d.dataset = 'escenario' AND p.first_name LIKE 'Cupido%' AND p.is_cupid",
        )
        == 3
    )
    ids = await scenario_tool._extra_ids(settings, 2)
    voted = await eval_seed.seed_evaluations(
        settings,
        eval_seed.EvalPlan(
            "escenario", seed=1, cupids=2, votes_per_cupid=6, only_cupids=tuple(ids)
        ),
    )
    assert voted.cupids == 2 and voted.votes > 0
    assert (
        await scalar(
            sm,
            "SELECT count(DISTINCT cupid_account_id) FROM evaluations WHERE cupid_account_id <> ALL(:ids)",
            ids=ids,
        )
        == 0
    )
    # the Phase 5 reset path: votes must be cleaned before their accounts can be deleted
    await clean_tool.clean_evaluations(settings, sm, "escenario", apply=True)
    assert await scalar(sm, "SELECT count(*) FROM evaluations") == 0


# ------------------------------------------------------------------------------------ bench
def test_statement_kinds_and_percentiles() -> None:
    assert (
        bench_tool.statement_kind("SELECT * FROM evaluations WHERE x = 1") == "SELECT evaluations"
    )
    assert (
        bench_tool.statement_kind("UPDATE evaluation_pair_cycles SET fits = 1")
        == "UPDATE evaluation_pair_cycles"
    )
    assert (
        bench_tool.statement_kind("INSERT INTO evaluation_cupid_daily (a) VALUES (1)")
        == "INSERT evaluation_cupid_daily"
    )
    assert (
        bench_tool.statement_kind("SELECT pg_advisory_xact_lock(1, 2)")
        == "SELECT pg_advisory_xact_lock"
    )


async def test_bench_loader_builds_coherent_votes_and_reconcile_is_clean(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    await world(settings, sm, tmp_path, "bench")
    async with sm() as s:
        cupids = await eval_seed.synthetic_cupids(s, "bench", 0)
        await s.rollback()
    rng = random.Random(4)  # noqa: S311
    first = await bench_tool.load_bulk(sm, rng, cupids, 150, reserved_pairs=5)
    assert first["added"] == 150
    built = await bench_tool.build_aggregates(settings, sm)
    assert built["verify"]["clean"] is True
    counts = await bench_tool.counters(sm)
    assert (
        counts["evaluations"] == 150
        and counts["valid"] == 150
        and counts["cycles"] == first["pairs"]
    )
    # no Cupid votes a pair they belong to; one vote per (pair, Cupid, cycle) (DB constraints)
    assert (
        await scalar(
            sm,
            "SELECT count(*) FROM evaluations WHERE cupid_account_id IN (member_low, member_high)",
        )
        == 0
    )
    # cumulative: asking for more adds only the difference, on pairs without aggregate yet
    second = await bench_tool.load_bulk(sm, rng, cupids, 220, reserved_pairs=5)
    assert second["added"] == 70
    assert (await bench_tool.build_aggregates(settings, sm))["verify"]["clean"] is True
    assert (await bench_tool.counters(sm))["evaluations"] == 220
    # the daily activity equals the votes per Cupid and UTC day
    assert (
        await scalar(sm, "SELECT coalesce(sum(fits + no_fits), 0) FROM evaluation_cupid_daily")
        == 220
    )
