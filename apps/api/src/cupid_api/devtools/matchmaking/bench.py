# ruff: noqa: E501, S101, S106, S108, B023  (dev tool: seeded PRNG, long SQL lines, CLI output)

"""Performance benchmark of the matchmaking engine on REAL PostgreSQL (DEVELOPMENT ONLY).

    python -m cupid_api.devtools.matchmaking.bench --sizes 100,1000,10000 \
        --scenarios dense,sparse,restrictive --yes --out /tmp/bench.json

Use a dedicated database (`cupid_bench`, PostGIS + `alembic upgrade head`); the dataset `bench` is
wiped and re-seeded for every (scenario, size). Measures, per run: candidate search per seed
(latency, SQL statements, rows, EXPLAIN ANALYZE BUFFERS), pair generation, assignment through the
application layer (sequential cold path, steady state, concurrent), window 60/200/300, table and
index sizes, process memory and CPU (client and PostgreSQL). Never claims anything unmeasured.
"""

import argparse
import asyncio
import json
import os
import random
import resource
import statistics
import sys
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from cupid_api.devtools.matchmaking.clean import clean_dataset
from cupid_api.devtools.matchmaking.common import (
    check_target,
    load_settings,
    make_context,
    open_db,
    utcnow,
)
from cupid_api.devtools.matchmaking.seed import SeedPlan, seed_dataset
from cupid_api.modules.matchmaking.application.assignment import top_up
from cupid_api.modules.matchmaking.application.generation import run_generation
from cupid_api.modules.matchmaking.application.pairs import close_with_slots
from cupid_api.modules.matchmaking.application.queries import collect_stats
from cupid_api.modules.matchmaking.infrastructure.models import AssignmentModel, PairModel
from cupid_api.modules.matchmaking.infrastructure.search import (
    facts_of_row,
    search_partners,
    search_statement,
)
from cupid_api.modules.profiles.domain.catalog import Gender  # noqa: F401

DATASET = "bench"
SCENARIOS: dict[str, dict[str, Any]] = {
    "dense": {"city_mode": "madrid_dense", "pref_mode": "mixed", "cities": 25},
    "sparse": {"city_mode": "spread", "pref_mode": "mixed", "cities": 400},
    "restrictive": {"city_mode": "realistic", "pref_mode": "restrictive", "cities": 25},
}


# ------------------------------------------------------------------------------- measuring
class SqlCounter:
    """Counts statements and their client-side wall time on one engine."""

    def __init__(self, engine: AsyncEngine) -> None:
        self.count = 0
        self.seconds = 0.0
        self._start: float = 0.0
        event.listen(engine.sync_engine, "before_cursor_execute", self._before)
        event.listen(engine.sync_engine, "after_cursor_execute", self._after)

    def _before(self, *_args: Any) -> None:
        self._start = time.perf_counter()
        self.count += 1

    def _after(self, *_args: Any) -> None:
        self.seconds += time.perf_counter() - self._start

    def reset(self) -> tuple[int, float]:
        out = (self.count, self.seconds)
        self.count, self.seconds = 0, 0.0
        return out


def pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q / 100 * (len(ordered) - 1)))]


def summary(values_s: list[float]) -> dict[str, float]:
    ms = [v * 1000 for v in values_s]
    return {
        "n": len(ms),
        "p50_ms": round(pct(ms, 50), 2),
        "p95_ms": round(pct(ms, 95), 2),
        "p99_ms": round(pct(ms, 99), 2),
        "mean_ms": round(statistics.fmean(ms), 2) if ms else 0.0,
    }


def pg_cpu_seconds() -> float:
    """CPU time (user+system) consumed by all postgres processes of this machine."""
    total = 0
    ticks = os.sysconf("SC_CLK_TCK")
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/stat") as fh:
                stat = fh.read()
            comm = stat[stat.index("(") + 1 : stat.rindex(")")]
            if not comm.startswith("postgres"):
                continue
            fields = stat[stat.rindex(")") + 2 :].split()
            total += int(fields[11]) + int(fields[12])
        except (OSError, ValueError, IndexError):
            continue
    return total / ticks


def rss_mb() -> float:
    with open("/proc/self/status") as fh:
        for line in fh:
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 1)
    return 0.0


async def pg_counters(session: AsyncSession) -> dict[str, int]:
    row = (
        await session.execute(
            sa.text(
                "SELECT blks_hit, blks_read, tup_returned, tup_fetched, xact_commit, temp_bytes "
                "FROM pg_stat_database WHERE datname = current_database()"
            )
        )
    ).one()
    await session.rollback()
    return {k: int(v) for k, v in row._mapping.items()}


def delta(after: dict[str, int], before: dict[str, int]) -> dict[str, int]:
    return {k: after[k] - before[k] for k in after}


def plan_nodes(
    plan: dict[str, Any], acc: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    acc = [] if acc is None else acc
    acc.append(
        {
            "node": plan.get("Node Type"),
            "index": plan.get("Index Name"),
            "relation": plan.get("Relation Name"),
            "rows": plan.get("Actual Rows"),
            "loops": plan.get("Actual Loops"),
            "removedByFilter": plan.get("Rows Removed by Filter"),
            "removedByRecheck": plan.get("Rows Removed by Index Recheck"),
            "hit": plan.get("Shared Hit Blocks"),
            "read": plan.get("Shared Read Blocks"),
        }
    )
    for child in plan.get("Plans", []):
        plan_nodes(child, acc)
    return acc


async def explain(session: AsyncSession, stmt: sa.Select[Any]) -> dict[str, Any]:
    compiled = stmt.compile(
        dialect=session.get_bind().dialect,
        compile_kwargs={"literal_binds": True},
    )
    text = "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + str(compiled)
    result = (await session.execute(sa.text(text))).scalar_one()
    await session.rollback()
    root = result[0]
    nodes = plan_nodes(root["Plan"])
    scanned = [n for n in nodes if n["rows"] is not None]
    return {
        "execution_ms": round(root["Execution Time"], 2),
        "planning_ms": round(root["Planning Time"], 2),
        "shared_hit": root["Plan"].get("Shared Hit Blocks"),
        "shared_read": root["Plan"].get("Shared Read Blocks"),
        "seq_scans_on": [n["relation"] for n in nodes if n["node"] == "Seq Scan"],
        "indexes": sorted({n["index"] for n in nodes if n["index"]}),
        "rows_removed_by_filter": sum(int(n["removedByFilter"] or 0) for n in scanned),
        "rows_out": root["Plan"].get("Actual Rows"),
        "nodes": [f"{n['node']}{'(' + n['index'] + ')' if n['index'] else ''}" for n in nodes],
    }


# ------------------------------------------------------------------------------ one run
@dataclass
class RunSpec:
    scenario: str
    users: int
    seed: int = 1
    search_samples: int = 200
    assign_samples: int = 150
    full_pass_limit: int = 10_000
    windows: tuple[int, ...] = (60, 200, 300)
    concurrency: tuple[int, ...] = (1, 10, 50)


async def usage_snapshot(session: AsyncSession) -> dict[str, int]:
    """Cumulative scan counters of indexes and sequential scans (deltas are taken later)."""
    out: dict[str, int] = {}
    rows = await session.execute(
        sa.text(
            "SELECT 'idx:' || relname || '.' || indexrelname, idx_scan, idx_tup_read "
            "FROM pg_stat_user_indexes WHERE relname LIKE 'matchmaking_%' OR relname = 'localities'"
        )
    )
    for name, scans, tuples in rows.all():
        out[name], out[name + "#t"] = int(scans), int(tuples)
    rows = await session.execute(
        sa.text(
            "SELECT 'seq:' || relname, seq_scan, seq_tup_read FROM pg_stat_user_tables "
            "WHERE relname LIKE 'matchmaking_%' OR relname IN ('profiles','accounts','profile_photos')"
        )
    )
    for name, scans, tuples in rows.all():
        out[name], out[name + "#t"] = int(scans), int(tuples)
    await session.rollback()
    return out


async def table_sizes(session: AsyncSession, baseline: dict[str, int]) -> dict[str, Any]:
    tables = (
        "accounts", "profiles", "profile_photos", "consent_records", "matchmaking_candidates",
        "matchmaking_pairs", "matchmaking_assignments", "matchmaking_exposure",
    )  # fmt: skip
    out: dict[str, Any] = {}
    for table in tables:
        row = (
            await session.execute(
                sa.text(
                    "SELECT pg_total_relation_size(CAST(:t AS regclass)), "
                    "pg_relation_size(CAST(:t AS regclass)), "
                    "pg_indexes_size(CAST(:t AS regclass)), "
                    "(SELECT reltuples::bigint FROM pg_class WHERE oid = CAST(:t AS regclass))"
                ),
                {"t": table},
            )
        ).one()
        out[table] = {
            "total_mb": round(row[0] / 1e6, 1),
            "heap_mb": round(row[1] / 1e6, 1),
            "indexes_mb": round(row[2] / 1e6, 1),
            "rows_est": int(row[3]),
        }
    idx = await session.execute(
        sa.text(
            "SELECT indexrelname, pg_relation_size(indexrelid) FROM pg_stat_user_indexes "
            "WHERE relname IN ('matchmaking_candidates','matchmaking_pairs',"
            "'matchmaking_assignments') ORDER BY 2 DESC LIMIT 8"
        )
    )
    now_stats = await usage_snapshot(session)
    deltas = {k: now_stats[k] - baseline.get(k, 0) for k in now_stats}
    index_rows: list[dict[str, Any]] = []
    index_rows.extend(
        {"index": k[4:], "scans": v, "tuples_read": deltas[k + "#t"]}
        for k, v in deltas.items()
        if k.startswith("idx:") and not k.endswith("#t") and v > 0
    )
    out["index_usage"] = sorted(index_rows, key=lambda d: -int(d["scans"]))[:10]
    out["seq_scans"] = {
        k[4:]: {"scans": v, "tuples_read": deltas[k + "#t"]}
        for k, v in deltas.items()
        if k.startswith("seq:") and not k.endswith("#t") and v > 0
    }
    out["largest_indexes_mb"] = {r[0]: round(r[1] / 1e6, 1) for r in idx.all()}
    await session.rollback()
    return out


async def bench_search(
    sm: async_sessionmaker[AsyncSession],
    counter: SqlCounter,
    ctx: Any,
    spec: RunSpec,
    today: datetime,
) -> dict[str, Any]:
    cfg = ctx.config
    async with sm() as session:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT account_id FROM matchmaking_candidates "
                    "ORDER BY md5(account_id::text || :s) LIMIT :n"
                ),
                {"s": str(spec.seed), "n": spec.search_samples},
            )
        ).all()
        await session.rollback()
    seeds = [r[0] for r in rows]
    times: list[float] = []
    found_counts: list[int] = []
    counter.reset()
    async with sm() as session:
        from cupid_api.modules.matchmaking.infrastructure.models import CandidateModel

        for seed_id in seeds:
            row = await session.get(CandidateModel, seed_id)
            if row is None:
                continue
            facts = facts_of_row(row)
            started = time.perf_counter()
            found = await search_partners(
                session, facts, today.date(), cursor=None,
                budget=cfg.scan_budget_rows, max_active_pairs=cfg.max_active_pairs_per_person,
            )  # fmt: skip
            times.append(time.perf_counter() - started)
            found_counts.append(len(found))
            session.expunge_all()
        await session.rollback()
    statements, _ = counter.reset()
    # EXPLAIN on the most / least / median populated seeds (by candidates in the seed's city).
    async with sm() as session:
        ranked = (
            await session.execute(
                sa.text(
                    "SELECT c.account_id, count(*) OVER (PARTITION BY c.locality_id) n "
                    "FROM matchmaking_candidates c WHERE c.account_id = ANY(:ids) ORDER BY n DESC"
                ),
                {"ids": seeds},
            )
        ).all()
        await session.rollback()
    picks = (
        {"densest": ranked[0][0], "median": ranked[len(ranked) // 2][0], "sparsest": ranked[-1][0]}
        if ranked
        else {}
    )
    plans: dict[str, Any] = {}
    async with sm() as session:
        for label, seed_id in picks.items():
            row = await session.get(CandidateModel, seed_id)
            assert row is not None
            stmt = search_statement(
                facts_of_row(row), today.date(), cursor=None,
                budget=cfg.scan_budget_rows, max_active_pairs=cfg.max_active_pairs_per_person,
            )  # fmt: skip
            plans[label] = await explain(session, stmt)
            plans[label]["seed_city_candidates"] = next(r[1] for r in ranked if r[0] == seed_id)
            plans[label]["warm_ms"] = (await explain(session, stmt))["execution_ms"]
    return {
        "latency": summary(times),
        "statements_per_search": round(
            (statements - len(times)) / max(len(times), 1), 2
        ),  # without the seed row read
        "rows_returned_mean": round(statistics.fmean(found_counts), 1) if found_counts else 0,
        "rows_returned_p50": pct([float(v) for v in found_counts], 50),
        "zero_result_share": round(
            sum(1 for v in found_counts if v == 0) / max(len(found_counts), 1), 3
        ),
        "explain": plans,
    }


async def bench_generation(
    sm: async_sessionmaker[AsyncSession],
    counter: SqlCounter,
    ctx: Any,
    spec: RunSpec,
    candidates: int,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    # (1) one standard run (seeds_per_run) with counters
    counter.reset()
    async with sm() as s:
        before = await pg_counters(s)
    cpu0, pg0 = time.process_time(), pg_cpu_seconds()
    started = time.perf_counter()
    report = await run_generation(
        sm, ctx, utcnow(), max_seeds=ctx.config.seeds_per_run, reconcile=False
    )
    wall = time.perf_counter() - started
    statements, sql_s = counter.reset()
    async with sm() as s:
        after = await pg_counters(s)
    out["one_run"] = {
        "seeds": report.seeds, "pairs_created": report.pairs_created, "errors": report.errors,
        "wall_s": round(wall, 2), "ms_per_seed": round(wall / max(report.seeds, 1) * 1000, 1),
        "statements_per_seed": round(statements / max(report.seeds, 1), 1),
        "client_sql_share": round(sql_s / wall, 2) if wall else 0,
        "client_cpu_s": round(time.process_time() - cpu0, 2),
        "pg_cpu_s": round(pg_cpu_seconds() - pg0, 2),
        "pg_blocks_hit": delta(after, before)["blks_hit"], "pg_blocks_read": delta(after, before)["blks_read"],
    }  # fmt: skip
    # (2) coverage: a full pass over every candidate (real when small, sampled otherwise)
    target = candidates if candidates <= spec.full_pass_limit else 2000
    done = report.seeds
    started = time.perf_counter()
    passes = 0
    while done < target and passes < 200:
        step = await run_generation(
            sm,
            ctx,
            utcnow(),
            max_seeds=min(ctx.config.seeds_per_run, target - done),
            reconcile=False,
        )
        passes += 1
        if not step.ran or step.seeds == 0:
            break
        done += step.seeds
    extra = time.perf_counter() - started
    total_s = wall + extra
    out["coverage"] = {
        "seeds_run": done, "of_candidates": candidates, "wall_s": round(total_s, 1),
        "real_full_pass": candidates <= spec.full_pass_limit,
        "projected_full_pass_s": round(total_s / max(done, 1) * candidates, 0),
    }  # fmt: skip
    async with sm() as s:
        out["stats"] = await collect_stats(s)
        await s.rollback()
    return out


async def cupid_ids(session: AsyncSession, limit: int, offset: int) -> list[Any]:
    rows = await session.execute(
        sa.text(
            "SELECT d.account_id FROM dev_synthetic_accounts d JOIN profiles p ON p.account_id = d.account_id "
            "WHERE d.dataset = :d AND p.is_cupid ORDER BY md5(d.account_id::text) OFFSET :o LIMIT :n"
        ),
        {"d": DATASET, "o": offset, "n": limit},
    )
    return [r[0] for r in rows.all()]


async def reset_assignments(sm: async_sessionmaker[AsyncSession]) -> None:
    """Back to «nobody has been assigned anything» (pairs kept) so each measurement starts equal."""
    async with sm() as session:
        await session.execute(sa.text("DELETE FROM matchmaking_assignments"))
        await session.execute(sa.text("TRUNCATE matchmaking_exposure"))
        await session.execute(
            sa.text(
                "UPDATE matchmaking_pairs SET assigned_count = 0, viewed_count = 0, "
                "last_assigned_at = NULL"
            )
        )
        await session.commit()


async def _release(session: AsyncSession, ctx: Any, assignment_id: Any, now: Any) -> None:
    """Close an open assignment without a vote (the benchmark's stand-in for «moving on»)."""
    await close_with_slots(
        session,
        now=now,
        status="released",
        reason="bench_skip",
        period_days=ctx.config.exposure_period_days,
        assignment_ids=[assignment_id],
    )
    await session.commit()


def selection_statement(cupid_id: Any, window: int, cap: int) -> sa.Select[Any]:
    """Mirror of the window query of `assignment._assign_new` (kept literal for EXPLAIN)."""
    reopenable = sa.and_(
        AssignmentModel.status.in_(("expired", "invalidated")), AssignmentModel.viewed_at.is_(None)
    )
    return (
        sa.select(PairModel)
        .where(
            PairModel.status == "active",
            PairModel.evaluation_open,
            PairModel.account_low != cupid_id,
            PairModel.account_high != cupid_id,
            PairModel.assigned_count < cap,
            ~sa.exists().where(
                AssignmentModel.pair_id == PairModel.id,
                AssignmentModel.cupid_account_id == cupid_id,
                AssignmentModel.evaluation_cycle == PairModel.evaluation_cycle,
                ~reopenable,
            ),
        )
        .order_by(PairModel.assigned_count, PairModel.score.desc(), PairModel.id)
        .limit(window)
    )


async def selection_with_history(
    sm: async_sessionmaker[AsyncSession], engine: AsyncEngine, ctx: Any, candidates: int
) -> dict[str, Any]:
    """The window query with a realistic volume of CLOSED assignments (history of every Cupid).

    Fills `matchmaking_assignments` with synthetic closed rows (`released`, only for this
    benchmark, removed again by the next run) and re-measures the window EXPLAIN: the NOT EXISTS
    of the Cupid's history must stay index-driven as the table grows."""
    per_pair = 3
    async with sm() as session:
        await session.execute(sa.text("DELETE FROM matchmaking_assignments"))
        result = await session.execute(
            sa.text(
                "WITH cupids AS (SELECT array_agg(d.account_id ORDER BY d.account_id) a "
                "FROM dev_synthetic_accounts d JOIN profiles p USING (account_id) "
                "WHERE d.dataset = 'bench' AND p.is_cupid), "
                "ks AS (SELECT generate_series(0, :k - 1) k) "
                "INSERT INTO matchmaking_assignments (id, pair_id, cupid_account_id, status, "
                "pair_revision, engine_version, assigned_at, expires_at, closed_at, close_reason) "
                "SELECT gen_random_uuid(), p.id, c.a[1 + (abs(hashtext(p.id::text)) + ks.k) % "
                "cardinality(c.a)], 'released', 1, 'mm-1', now() - interval '2 days', "
                "now() - interval '2 days', now() - interval '2 days', 'bench_history' "
                "FROM matchmaking_pairs p CROSS JOIN cupids c CROSS JOIN ks "
                "WHERE p.status = 'active' AND p.account_low <> c.a[1 + (abs(hashtext(p.id::text)) + ks.k) % cardinality(c.a)] "
                "AND p.account_high <> c.a[1 + (abs(hashtext(p.id::text)) + ks.k) % cardinality(c.a)] "
                "ON CONFLICT DO NOTHING"
            ),
            {"k": per_pair},
        )
        inserted = int(getattr(result, "rowcount", 0) or 0)
        await session.commit()
    await vacuum(engine, ("matchmaking_assignments",))
    async with sm() as session:
        cupid = (await cupid_ids(session, 1, 0))[0]
        window = ctx.config.selection_window
        plan = await explain(
            session, selection_statement(cupid, window, ctx.config.max_assignments_per_pair)
        )
        history_mb = await session.scalar(
            sa.text("SELECT pg_total_relation_size('matchmaking_assignments') / 1e6")
        )
        await session.rollback()
    return {
        "history_rows": inserted,
        "table_mb": round(float(history_mb or 0), 1),
        "window": window,
        **plan,
    }


async def bench_assignment(
    sm: async_sessionmaker[AsyncSession], counter: SqlCounter, ctx: Any, spec: RunSpec
) -> dict[str, Any]:
    out: dict[str, Any] = {"by_window": {}, "selection_explain": {}}
    original = ctx.config
    async with sm() as session:
        total_cupids = int(
            await session.scalar(
                sa.text(
                    "SELECT count(*) FROM dev_synthetic_accounts d JOIN profiles p USING (account_id)"
                    " WHERE d.dataset = 'bench' AND p.is_cupid"
                )
            )
            or 0
        )
        sample = await cupid_ids(session, min(spec.assign_samples, total_cupids), 0)
        pool = await cupid_ids(session, 400, 0)
        await session.rollback()
    out["active_cupids"] = total_cupids
    out["cupids_sampled"] = len(sample)
    for window in spec.windows:
        await reset_assignments(sm)
        ctx.config = replace(original, selection_window=window)
        times: list[float] = []
        gave: list[int] = []
        counter.reset()
        async with sm() as s:
            before = await pg_counters(s)
        cpu0, pg0 = time.process_time(), pg_cpu_seconds()
        wall0 = time.perf_counter()
        for cupid in sample:
            now = utcnow()
            async with sm() as session:
                started = time.perf_counter()
                result = await top_up(sm, session, ctx, cupid, 3, now)
                times.append(time.perf_counter() - started)
                gave.append(len(result.items))
        wall = time.perf_counter() - wall0
        statements, sql_s = counter.reset()
        async with sm() as s:
            after = await pg_counters(s)
        out["by_window"][str(window)] = {
            "latency": summary(times),
            "statements_per_call": round(statements / max(len(sample), 1), 1),
            "sql_ms_per_call": round(sql_s / max(len(sample), 1) * 1000, 1),
            "items_mean": round(statistics.fmean(gave), 2) if gave else 0,
            "exhausted_share": round(sum(1 for g in gave if g < 3) / max(len(gave), 1), 3),
            "client_cpu_s": round(time.process_time() - cpu0, 2),
            "pg_cpu_s": round(pg_cpu_seconds() - pg0, 2),
            "wall_s": round(wall, 2),
            "pg_blocks_hit": delta(after, before)["blks_hit"],
            "pg_blocks_read": delta(after, before)["blks_read"],
        }
        if sample:
            async with sm() as session:
                out["selection_explain"][str(window)] = await explain(
                    session,
                    selection_statement(sample[0], window, original.max_assignments_per_pair),
                )
    ctx.config = replace(original, selection_window=200)  # recommended window for the rest
    # steady state: skip + refill (history grows: NOT EXISTS over the Cupid's assignments)
    await reset_assignments(sm)
    times = []
    for _ in range(3):
        for cupid in sample[:50]:
            async with sm() as session:
                now = utcnow()
                batch = await top_up(sm, session, ctx, cupid, 3, now)
                for item in batch.items:
                    await _release(session, ctx, item.assignment.id, now)
                started = time.perf_counter()
                await top_up(sm, session, ctx, cupid, 3, now)
                times.append(time.perf_counter() - started)
    out["steady_refill"] = summary(times)
    # concurrent: C workers doing top_up (+ skip of one) over many Cupids
    out["concurrent"] = {}
    for workers in spec.concurrency:
        await reset_assignments(sm)
        lat: list[float] = []
        errors: dict[str, int] = {}
        locks: dict[Any, asyncio.Lock] = {}
        queue: asyncio.Queue[Any] = asyncio.Queue()
        total_ops = max(workers * 12, 120)
        for k in range(total_ops):
            queue.put_nowait(pool[k % len(pool)])

        async def worker() -> None:
            while True:
                try:
                    cupid = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                try:
                    # one device per Cupid: never two simultaneous requests of the same person
                    async with locks.setdefault(cupid, asyncio.Lock()), sm() as session:
                        now = utcnow()
                        started = time.perf_counter()
                        batch = await top_up(sm, session, ctx, cupid, 3, now)
                        lat.append(time.perf_counter() - started)
                        for item in batch.items[:1]:
                            await _release(session, ctx, item.assignment.id, now)
                except Exception as exc:
                    errors[type(exc).__name__] = errors.get(type(exc).__name__, 0) + 1

        cpu0 = time.process_time()
        wall0 = time.perf_counter()
        await asyncio.gather(*(worker() for _ in range(workers)))
        wall = time.perf_counter() - wall0
        out["concurrent"][str(workers)] = {
            **summary(lat),
            "ops_per_s": round(len(lat) / wall, 1) if wall else 0,
            "errors": errors,
            "client_cpu_pct": round((time.process_time() - cpu0) / wall * 100) if wall else 0,
        }
    ctx.config = original
    return out


MAINTAINED = (
    "matchmaking_assignments", "matchmaking_pairs", "matchmaking_candidates", "matchmaking_exposure",
    "profile_photos", "profile_interests", "profile_lifestyle", "profile_traits", "profile_prompts",
    "search_preferences", "consent_records", "password_credentials", "profiles", "accounts",
    "dev_synthetic_accounts",
)  # fmt: skip


async def vacuum(engine: AsyncEngine, tables: tuple[str, ...], full: bool = False) -> None:
    async with engine.connect() as conn:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        for table in tables:
            await conn.execute(sa.text(f"VACUUM ({'FULL, ' if full else ''}ANALYZE) {table}"))


async def run_one(settings: Any, spec: RunSpec, media_root: Path) -> dict[str, Any]:
    scenario = SCENARIOS[spec.scenario]
    plan = SeedPlan(
        dataset=DATASET, seed=spec.seed, users=spec.users, cupid_only=0.10, both=0.15,
        cities=scenario["cities"], city_mode=scenario["city_mode"], pref_mode=scenario["pref_mode"],
        photos="rows",
    )  # fmt: skip
    result: dict[str, Any] = {"scenario": spec.scenario, "users": spec.users}
    async with open_db(settings) as (engine, sm):
        await clean_dataset(sm, DATASET, media_root, apply=True)
        await vacuum(engine, MAINTAINED, full=True)  # no dead space from previous runs in the sizes
        async with sm() as s:
            await s.execute(sa.text("TRUNCATE matchmaking_exposure"))
            await s.commit()
        t0 = time.perf_counter()
        counts = await seed_dataset(
            settings,
            plan,
            password="bench-only-pass",
            media_root=media_root,
            log=False,
            concurrency=4,
        )
        result["seed"] = {**counts, "wall_s": round(time.perf_counter() - t0, 1)}
        await vacuum(engine, ("matchmaking_candidates", "profiles", "accounts"))
        async with sm() as s:
            baseline = await usage_snapshot(s)
        counter = SqlCounter(engine)
        ctx = make_context(settings)
        today = utcnow()
        async with sm() as s:
            result["population"] = {
                "registered_accounts": int(await s.scalar(sa.text("SELECT count(*) FROM dev_synthetic_accounts WHERE dataset='bench'")) or 0),
                "eligible_candidates_indexed": int(await s.scalar(sa.text("SELECT count(*) FROM matchmaking_candidates")) or 0),
                "localities_in_use": int(await s.scalar(sa.text("SELECT count(DISTINCT locality_id) FROM matchmaking_candidates")) or 0),
                "top_city_share": float(await s.scalar(sa.text("SELECT round(max(c)::numeric / sum(c), 3) FROM (SELECT count(*) c FROM matchmaking_candidates GROUP BY locality_id) t")) or 0),
            }  # fmt: skip
            await s.rollback()
        candidates = result["population"]["eligible_candidates_indexed"]
        # before any pair exists (the first pass) and again with the pair table populated
        result["search_empty"] = await bench_search(sm, counter, ctx, spec, today)
        result["generation"] = await bench_generation(sm, counter, ctx, spec, candidates)
        await vacuum(engine, ("matchmaking_candidates", "matchmaking_pairs"))
        result["search"] = await bench_search(sm, counter, ctx, spec, today)
        await vacuum(engine, ("matchmaking_candidates", "matchmaking_pairs"))
        result["assignment"] = await bench_assignment(sm, counter, ctx, spec)
        result["selection_history"] = await selection_with_history(sm, engine, ctx, candidates)
        async with sm() as s:
            result["sizes"] = await table_sizes(s, baseline)
        result["process"] = {
            "rss_mb": rss_mb(),
            "max_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
        }
    return result


def render_markdown(results: list[dict[str, Any]]) -> str:
    """Compact Markdown tables from the JSON results (what `docs/matchmaking/performance.md` shows)."""
    lines: list[str] = []

    def table(title: str, header: list[str], rows: list[list[Any]]) -> None:
        lines.append(f"\n**{title}**\n")
        lines.append("| " + " | ".join(header) + " |")
        lines.append("|" + "|".join("---" for _ in header) + "|")
        for row in rows:
            lines.append("| " + " | ".join(str(c) for c in row) + " |")

    def lat(d: dict[str, Any]) -> str:
        return f"{d['p50_ms']} / {d['p95_ms']} / {d['p99_ms']}"

    table(
        "Población y preparación",
        ["escenario", "registrados", "candidatos elegibles", "Cupidos", "municipios", "% ciudad mayor", "siembra+índice (s)"],
        [
            [r["scenario"], r["population"]["registered_accounts"], r["population"]["eligible_candidates_indexed"],
             r["assignment"]["active_cupids"], r["population"]["localities_in_use"], r["population"]["top_city_share"],
             r["seed"]["wall_s"]]
            for r in results
        ],
    )  # fmt: skip
    table(
        "Búsqueda por semilla con parejas generadas (1 consulta SQL; p50 / p95 / p99 ms, 200 semillas)",
        ["escenario", "candidatos", "latencia ms", "SQL/búsqueda", "filas devueltas (media)", "sin resultado"],
        [
            [r["scenario"], r["population"]["eligible_candidates_indexed"], lat(r["search"]["latency"]),
             r["search"]["statements_per_search"], r["search"]["rows_returned_mean"], r["search"]["zero_result_share"]]
            for r in results
        ],
    )  # fmt: skip
    plan_rows: list[list[Any]] = []
    for r in results:
        for label, plan in r["search"]["explain"].items():
            plan_rows.append(
                [r["scenario"], r["population"]["eligible_candidates_indexed"], label, plan["seed_city_candidates"],
                 plan["execution_ms"], plan["shared_hit"], plan["shared_read"], plan["rows_out"],
                 plan["rows_removed_by_filter"], ", ".join(plan["seq_scans_on"]) or "-"]
            )  # fmt: skip
    table(
        "Búsqueda con la tabla de parejas vacía (primera pasada; p50 / p95 / p99 ms)",
        ["escenario", "candidatos", "latencia ms", "filas devueltas (media)"],
        [
            [r["scenario"], r["population"]["eligible_candidates_indexed"], lat(r["search_empty"]["latency"]),
             r["search_empty"]["rows_returned_mean"]]
            for r in results
        ],
    )  # fmt: skip
    table(
        "EXPLAIN (ANALYZE, BUFFERS) de la búsqueda (con las parejas ya generadas y ANALYZE)",
        ["escenario", "candidatos", "semilla", "candidatos en su ciudad", "ms", "buffers hit", "read", "filas", "descartadas por filtro", "seq scan en"],
        plan_rows,
    )  # fmt: skip
    table(
        "Generación de parejas",
        ["escenario", "candidatos", "ms/semilla", "SQL/semilla", "parejas (200 semillas)", "pasada completa (s)", "real/proyectada", "CPU cliente / PG (s, 200 sem.)"],
        [
            [r["scenario"], r["population"]["eligible_candidates_indexed"], r["generation"]["one_run"]["ms_per_seed"],
             r["generation"]["one_run"]["statements_per_seed"], r["generation"]["one_run"]["pairs_created"],
             r["generation"]["coverage"].get("projected_full_pass_s") if not r["generation"]["coverage"]["real_full_pass"] else r["generation"]["coverage"]["wall_s"],
             "real" if r["generation"]["coverage"]["real_full_pass"] else "proyectada",
             f"{r['generation']['one_run']['client_cpu_s']} / {r['generation']['one_run']['pg_cpu_s']}"]
            for r in results
        ],
    )  # fmt: skip
    table(
        "Asignación (top_up want=3, cola fría, capa de aplicación, 1 petición a la vez; p50 / p95 / p99 ms)",
        ["escenario", "candidatos", "ventana", "latencia ms", "SQL/llamada", "SQL ms/llamada", "agotadas", "CPU cliente / PG (s)"],
        [
            [r["scenario"], r["population"]["eligible_candidates_indexed"], w, lat(v["latency"]), v["statements_per_call"],
             v["sql_ms_per_call"], v["exhausted_share"], f"{v['client_cpu_s']} / {v['pg_cpu_s']}"]
            for r in results
            for w, v in r["assignment"]["by_window"].items()
        ],
    )  # fmt: skip
    table(
        "Selección de la ventana (EXPLAIN ANALYZE de la consulta de `_assign_new`)",
        ["escenario", "candidatos", "ventana", "ms", "buffers", "plan"],
        [
            [r["scenario"], r["population"]["eligible_candidates_indexed"], w, v["execution_ms"], v["shared_hit"], " > ".join(v["nodes"])]
            for r in results
            for w, v in r["assignment"]["selection_explain"].items()
        ],
    )  # fmt: skip
    conc_rows: list[list[Any]] = []
    for r in results:
        for workers, v in r["assignment"]["concurrent"].items():
            conc_rows.append(
                [r["scenario"], r["population"]["eligible_candidates_indexed"], workers, v["n"], lat(v), v["ops_per_s"], v["client_cpu_pct"], v["errors"] or 0]
            )  # fmt: skip
    table(
        "Ventana de selección con historial de asignaciones cerradas (EXPLAIN ANALYZE, ventana 200)",
        ["escenario", "candidatos", "filas de historial", "tabla MB", "ms", "buffers", "plan"],
        [
            [r["scenario"], r["population"]["eligible_candidates_indexed"], r["selection_history"]["history_rows"],
             r["selection_history"]["table_mb"], r["selection_history"]["execution_ms"],
             r["selection_history"]["shared_hit"], " > ".join(r["selection_history"]["nodes"])]
            for r in results
            if "selection_history" in r
        ],
    )  # fmt: skip
    table(
        "Concurrencia (top_up+skip, ventana 200, un proceso Python, pool de 40+40)",
        ["escenario", "candidatos", "peticiones simultáneas", "operaciones", "latencia ms", "ops/s", "CPU cliente %", "errores"],
        conc_rows,
    )  # fmt: skip
    table(
        "Tamaños (MB) y proceso",
        ["escenario", "candidatos", "candidates", "pairs", "assignments", "accounts+profiles+photos+consents", "RSS máx. cliente (MB)"],
        [
            [r["scenario"], r["population"]["eligible_candidates_indexed"],
             f"{r['sizes']['matchmaking_candidates']['total_mb']} (idx {r['sizes']['matchmaking_candidates']['indexes_mb']})",
             f"{r['sizes']['matchmaking_pairs']['total_mb']} (idx {r['sizes']['matchmaking_pairs']['indexes_mb']}); {r['generation']['stats']['pairsByStatus'].get('active', 0)} activas",
             r["sizes"]["matchmaking_assignments"]["total_mb"],
             round(sum(r["sizes"][t]["total_mb"] for t in ("accounts", "profiles", "profile_photos", "consent_records")), 1),
             r["process"]["max_rss_mb"]]
            for r in results
        ],
    )  # fmt: skip
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.matchmaking.bench")
    p.add_argument("--sizes", default="100,1000,10000")
    p.add_argument("--scenarios", default="dense,sparse,restrictive")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", type=Path, default=None, help="JSON de resultados (se añade)")
    p.add_argument("--database-url", default=None)
    p.add_argument("--pool", type=int, default=40, help="tamaño del pool de conexiones del cliente")
    p.add_argument("--full-pass-limit", type=int, default=10_000)
    p.add_argument(
        "--render", type=Path, default=None, help="solo imprime las tablas Markdown de un JSON"
    )
    p.add_argument(
        "--yes", action="store_true", help="obligatorio: BORRA y re-siembra el dataset `bench`"
    )
    return p.parse_args(argv)


async def _run(args: argparse.Namespace) -> int:
    if args.render:
        print(render_markdown(json.loads(args.render.read_text())))
        return 0
    settings = load_settings(args.database_url).model_copy(
        update={"db_pool_size": args.pool, "db_max_overflow": args.pool}
    )
    target = check_target(settings)
    if "bench" not in target and "e2e" not in target:
        print(
            f"RECHAZADO: el benchmark borra y re-siembra el dataset `bench`: usa una BD cupid_bench (destino: {target})."
        )
        return 2
    print(f"Base de datos de destino: {target}")
    if not args.yes:
        print("Falta --yes: no se ha hecho nada.")
        return 2
    media_root = Path("/tmp/cupii-bench-media")
    results: list[dict[str, Any]] = []
    for scenario in args.scenarios.split(","):
        for size in (int(s) for s in args.sizes.split(",")):
            print(f"== {scenario} {size} ==", flush=True)
            started = time.perf_counter()
            result = await run_one(
                settings,
                RunSpec(scenario, size, args.seed, full_pass_limit=args.full_pass_limit),
                media_root,
            )
            result["total_s"] = round(time.perf_counter() - started, 1)
            results.append(result)
            print(json.dumps(result, default=str)[:600], flush=True)
            if args.out:
                existing = json.loads(args.out.read_text()) if args.out.exists() else []
                existing.append(result)
                args.out.write_text(json.dumps(existing, indent=1, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    random.seed(0)
    return asyncio.run(_run(parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
