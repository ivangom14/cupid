# ruff: noqa: E501, S101, S311, S608, B023  (dev tool: seeded PRNG, constant SQL, CLI output)
"""Performance benchmark of the community evaluations on REAL PostgreSQL (DEVELOPMENT ONLY).

    python -m cupid_api.devtools.evaluations.bench --sizes 1000,10000,100000,1000000 --yes \
        --out /tmp/ev-bench.json [--min-pairs 90000]

Needs a dedicated `cupid_bench`-like database (name contains `bench`, `alembic upgrade head`) that
already holds the matchmaking dataset `bench` (`make matchmaking-seed DATASET=bench …` + generation
passes; the Phase 5 bench leaves one; `--min-pairs` keeps generating pairs until there are N).

What it does, per volume V (cumulative: the volume only grows between stages):
  * LOAD: valid votes of the synthetic Cupids of the dataset, in batches with `COPY`, each one with
    its own `completed` assignment (coherent with the schema: composite FKs, unique constraints,
    a Cupid never votes a pair they belong to). 10-15 votes per pair (the cap per cycle is 15), spread
    over the last 3 days. Then the REAL `reconcile --fix` rebuilds the cycle aggregates and the
    pair states by replaying the votes with the domain function (it is timed), the daily activity is
    aggregated with one SQL statement, and a read-only `reconcile` must find 0 differences.
    The loaded rows are a VOLUME generator; every MEASUREMENT below uses the real services.
  * MEASURE with probe Cupids that the loader never touches: `top_up` (next assignment),
    `record_evaluation` (new and replay), `get_activity`, `history`, concurrent workers (1/10/50
    asyncio tasks, one process), a HOT PAIR (15 Cupids voting the same pair at once, compared with
    15 on different pairs; lock waits sampled from `pg_stat_activity`/`pg_locks`), SQL statements
    per operation and time per statement kind (SQLAlchemy events), EXPLAIN (ANALYZE, BUFFERS) of the
    queries involved, table/index sizes, CPU (client and PostgreSQL, from /proc) and memory.
Nothing here claims a capacity that was not measured: «evaluations stored» is not «concurrent users».
"""

import argparse
import asyncio
import json
import os
import random
import re
import resource
import statistics
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.devtools.evaluations.seed import synthetic_cupids
from cupid_api.devtools.matchmaking.bench import (
    delta,
    pg_counters,
    pg_cpu_seconds,
    rss_mb,
    selection_statement,
    summary,
    vacuum,
)
from cupid_api.devtools.matchmaking.common import (
    GuardError,
    check_target,
    copy_rows,
    load_settings,
    make_context,
    open_db,
    utcnow,
)
from cupid_api.modules.evaluations.application import activity as activity_svc
from cupid_api.modules.evaluations.application.reconcile import reconcile
from cupid_api.modules.evaluations.application.record import record_evaluation
from cupid_api.modules.evaluations.bootstrap import build_context as build_evaluations
from cupid_api.modules.evaluations.domain.model import Decision
from cupid_api.modules.matchmaking.application.assignment import top_up
from cupid_api.modules.matchmaking.application.generation import run_generation

DATASET = "bench"
PROBES = 900  # Cupids reserved for measurements (never used by the loader)
HOT_TRIALS = 5
HOT_CUPIDS = 15
POLICY = ("sup-1", "cyc-1")
VOTES_PER_PAIR = (10, 15)


# ------------------------------------------------------------------------------ profiler
_KIND = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH|EXPLAIN)\b", re.IGNORECASE)
_TABLE = re.compile(r"\b(?:FROM|INTO|UPDATE)\s+([a-z_]+)", re.IGNORECASE)


def statement_kind(statement: str) -> str:
    """`SELECT evaluations`, `UPDATE evaluation_pair_cycles`, `SELECT pg_advisory_xact_lock`…"""
    verb = _KIND.match(statement)
    table = _TABLE.search(statement)
    if "pg_advisory_xact_lock" in statement:
        return "SELECT pg_advisory_xact_lock"
    return f"{verb.group(1).upper() if verb else statement[:12]} {table.group(1) if table else '-'}"


class Profiler:
    """Counts statements and their client-side wall time per kind on one engine."""

    def __init__(self, engine: AsyncEngine) -> None:
        self.count = 0
        self.seconds = 0.0
        self.by_kind: dict[str, list[float]] = {}
        self._started: list[float] = []
        event.listen(engine.sync_engine, "before_cursor_execute", self._before)
        event.listen(engine.sync_engine, "after_cursor_execute", self._after)

    def _before(self, _c: Any, _cur: Any, statement: str, *_a: Any) -> None:
        self._started.append(time.perf_counter())
        self.count += 1

    def _after(self, _c: Any, _cur: Any, statement: str, *_a: Any) -> None:
        elapsed = time.perf_counter() - self._started.pop()
        self.seconds += elapsed
        slot = self.by_kind.setdefault(statement_kind(statement), [0.0, 0.0])
        slot[0] += 1
        slot[1] += elapsed

    def reset(self) -> tuple[int, float, dict[str, list[float]]]:
        out = (self.count, self.seconds, self.by_kind)
        self.count, self.seconds, self.by_kind = 0, 0.0, {}
        self._started = []
        return out


def per_op(prof: tuple[int, float, dict[str, list[float]]], ops: int) -> dict[str, Any]:
    count, seconds, kinds = prof
    ops = max(ops, 1)
    top = sorted(kinds.items(), key=lambda kv: -kv[1][1])[:12]
    return {
        "sql_per_op": round(count / ops, 1),
        "sql_ms_per_op": round(seconds / ops * 1000, 2),
        "by_kind": {
            k: {"n_per_op": round(v[0] / ops, 2), "ms_per_op": round(v[1] / ops * 1000, 2)}
            for k, v in top
        },
    }


# --------------------------------------------------------------------------------- guards
def check_bench_database(settings: Settings) -> str:
    target = check_target(settings)
    name = make_url(settings.database_url.get_secret_value()).database or ""
    if "bench" not in name:
        raise GuardError(f"la BD {name!r} no es de benchmark (su nombre debe contener `bench`).")
    return target


# ------------------------------------------------------------------------ state / preparation
async def reset_state(sm: async_sessionmaker[AsyncSession]) -> None:
    """Back to «no evaluations, no assignments» keeping the pairs (the people and pairs stay)."""
    async with sm() as s:
        await s.execute(
            sa.text(
                "TRUNCATE evaluation_signals, evaluation_audit, evaluation_cupid_daily, evaluations, evaluation_pair_cycles CASCADE"
            )
        )
        await s.execute(sa.text("DELETE FROM matchmaking_assignments"))
        await s.execute(sa.text("TRUNCATE matchmaking_exposure"))
        await s.execute(
            sa.text(
                "UPDATE matchmaking_pairs SET assigned_count = 0, viewed_count = 0, last_assigned_at = NULL, "
                "evaluation_cycle = 1, evaluation_open = true, evaluation_priority = 0 "
                "WHERE assigned_count <> 0 OR viewed_count <> 0 OR NOT evaluation_open OR evaluation_priority <> 0 OR evaluation_cycle <> 1"
            )
        )
        await s.commit()


async def ensure_pairs(
    sm: async_sessionmaker[AsyncSession], settings: Settings, minimum: int
) -> int:
    ctx = make_context(settings)
    while True:
        async with sm() as s:
            n = int(
                await s.scalar(
                    sa.text("SELECT count(*) FROM matchmaking_pairs WHERE status = 'active'")
                )
                or 0
            )
            await s.rollback()
        if n >= minimum:
            return n
        report = await run_generation(sm, ctx, utcnow(), max_seeds=2000, reconcile=False)
        print(f"  parejas activas: {n} (+{report.pairs_created} en esta pasada)", flush=True)
        if not report.ran or report.pairs_created + report.pairs_reactivated == 0:
            return n


async def load_bulk(
    sm: async_sessionmaker[AsyncSession],
    rng: random.Random,
    bulk_cupids: list[uuid.UUID],
    target_votes: int,
    reserved_pairs: int,
) -> dict[str, int]:
    """Add valid votes (with their completed assignments) until the table holds `target_votes`.
    Uses only pairs without aggregate yet; leaves `reserved_pairs` pairs untouched for the probes."""
    async with sm() as s:
        have = int(await s.scalar(sa.text("SELECT count(*) FROM evaluations")) or 0)
        await s.rollback()
    need = target_votes - have
    if need <= 0:
        return {"added": 0, "pairs": 0, "assignments": 0}
    async with sm() as s:
        total_free = int(
            await s.scalar(
                sa.text(
                    "SELECT count(*) FROM matchmaking_pairs p WHERE p.status = 'active' AND NOT EXISTS "
                    "(SELECT 1 FROM evaluation_pair_cycles c WHERE c.pair_id = p.id)"
                )
            )
            or 0
        )
        await s.rollback()
    usable = max(0, total_free - reserved_pairs)
    mean = sum(VOTES_PER_PAIR) / 2
    wanted_pairs = min(usable, int(need / mean) + 2)
    async with sm() as s:
        rows = (
            await s.execute(
                sa.text(
                    "SELECT p.id, p.account_low, p.account_high, p.revision, p.engine_version FROM matchmaking_pairs p "
                    "WHERE p.status = 'active' AND NOT EXISTS (SELECT 1 FROM evaluation_pair_cycles c WHERE c.pair_id = p.id) "
                    "ORDER BY md5(p.id::text) LIMIT :n"
                ),
                {"n": wanted_pairs},
            )
        ).all()
        await s.rollback()
    now = utcnow()
    added = 0
    pairs_used = 0
    ass_cols = (
        "id",
        "pair_id",
        "cupid_account_id",
        "status",
        "pair_revision",
        "engine_version",
        "assigned_at",
        "expires_at",
        "delivered_at",
        "viewed_at",
        "closed_at",
        "close_reason",
        "evaluation_cycle",
    )
    ev_cols = (
        "id",
        "operation_id",
        "cupid_account_id",
        "pair_id",
        "member_low",
        "member_high",
        "assignment_id",
        "cycle",
        "decision",
        "created_at",
        "assignment_delivered_at",
        "policy_version",
        "cycle_policy_version",
        "engine_version",
        "status",
    )
    cyc_cols = ("pair_id", "cycle", "policy_version", "cycle_policy_version", "opened_at")
    ass_buf: list[tuple[Any, ...]] = []
    ev_buf: list[tuple[Any, ...]] = []
    cyc_buf: list[tuple[Any, ...]] = []

    async def flush() -> None:
        if not ev_buf:
            return
        async with sm() as s:
            await copy_rows(s, "evaluation_pair_cycles", cyc_cols, cyc_buf)
            await copy_rows(s, "matchmaking_assignments", ass_cols, ass_buf)
            await copy_rows(s, "evaluations", ev_cols, ev_buf)
            await s.commit()
        ass_buf.clear()
        ev_buf.clear()
        cyc_buf.clear()

    for pair_id, low, high, revision, engine in rows:
        if added >= need:
            break
        k = min(rng.randint(*VOTES_PER_PAIR), need - added)
        fit_p = 0.1 + 0.8 * rng.betavariate(2, 2)
        chosen: set[uuid.UUID] = set()
        while len(chosen) < k:
            cupid = bulk_cupids[rng.randrange(len(bulk_cupids))]
            if cupid not in (low, high):
                chosen.add(cupid)
        cyc_buf.append((pair_id, 1, POLICY[0], POLICY[1], now - timedelta(days=3)))
        for cupid in chosen:
            created = now - timedelta(seconds=rng.randint(3600, 3 * 86400))
            delivered = created - timedelta(seconds=rng.randint(8, 90))
            aid = uuid.uuid4()
            ass_buf.append(
                (
                    aid,
                    pair_id,
                    cupid,
                    "completed",
                    revision,
                    engine,
                    delivered - timedelta(seconds=5),
                    delivered + timedelta(minutes=30),
                    delivered,
                    created,
                    created,
                    "evaluated",
                    1,
                )
            )
            ev_buf.append(
                (
                    uuid.uuid4(),
                    uuid.uuid4(),
                    cupid,
                    pair_id,
                    low,
                    high,
                    aid,
                    1,
                    "fit" if rng.random() < fit_p else "no_fit",
                    created,
                    delivered,
                    POLICY[0],
                    POLICY[1],
                    engine,
                    "valid",
                )
            )
            added += 1
        pairs_used += 1
        if len(ev_buf) >= 20_000:
            await flush()
    await flush()
    async with sm() as s:
        await s.execute(
            sa.text(
                "UPDATE matchmaking_pairs p SET assigned_count = c.n, viewed_count = c.n FROM "
                "(SELECT pair_id, count(*) n FROM matchmaking_assignments WHERE status = 'completed' GROUP BY 1) c "
                "WHERE c.pair_id = p.id AND p.assigned_count < c.n"
            )
        )
        await s.commit()
    return {"added": added, "pairs": pairs_used, "assignments": added}


async def build_aggregates(
    settings: Settings, sm: async_sessionmaker[AsyncSession]
) -> dict[str, Any]:
    """The daily aggregate by SQL, then `reconcile --fix` (the real code: replay of the votes) for the
    cycles and pair states, then a read-only reconcile that must find nothing. The daily aggregate goes
    FIRST on purpose: `reconcile --fix` takes one advisory lock per differing Cupid-day inside ONE
    transaction and runs out of lock-table slots («out of shared memory») beyond a few thousand."""
    ev = build_evaluations(settings, make_context(settings))
    t0 = time.perf_counter()
    async with sm() as s:
        await s.execute(
            sa.text(
                "INSERT INTO evaluation_cupid_daily (cupid_account_id, day, fits, no_fits, last_at) "
                "SELECT cupid_account_id, (created_at AT TIME ZONE 'UTC')::date, count(*) FILTER (WHERE decision='fit'), "
                "count(*) FILTER (WHERE decision='no_fit'), max(created_at) FROM evaluations "
                "WHERE cupid_account_id IS NOT NULL GROUP BY 1, 2 "
                "ON CONFLICT (cupid_account_id, day) DO UPDATE SET fits = EXCLUDED.fits, no_fits = EXCLUDED.no_fits, last_at = EXCLUDED.last_at"
            )
        )
        await s.commit()
    t_daily = time.perf_counter() - t0
    t0 = time.perf_counter()
    fix = await reconcile(sm, ev, utcnow(), fix=True)
    t_fix = time.perf_counter() - t0
    t0 = time.perf_counter()
    verify = await reconcile(sm, ev, utcnow(), fix=False)
    t_verify = time.perf_counter() - t0
    return {
        "reconcile_fix_s": round(t_fix, 1),
        "daily_sql_s": round(t_daily, 1),
        "reconcile_verify_s": round(t_verify, 1),
        "fix": fix.as_counts(),
        "verify": verify.as_counts(),
    }


# ----------------------------------------------------------------------------- measuring
async def counters(sm: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
    async with sm() as s:
        row = (
            await s.execute(
                sa.text(
                    "SELECT (SELECT count(*) FROM evaluations), (SELECT count(*) FROM evaluations WHERE status='valid'), "
                    "(SELECT count(*) FROM evaluation_pair_cycles), "
                    "(SELECT count(*) FROM evaluation_pair_cycles WHERE support_state='supported'), "
                    "(SELECT count(*) FROM evaluation_pair_cycles WHERE support_state='not_supported'), "
                    "(SELECT count(*) FROM evaluation_pair_cycles WHERE support_state='inconclusive'), "
                    "(SELECT count(*) FROM evaluation_pair_cycles WHERE support_state IN ('collecting','pending')), "
                    "(SELECT count(*) FROM evaluation_cupid_daily), "
                    "(SELECT count(*) FROM matchmaking_pairs WHERE status='active' AND evaluation_open), "
                    "(SELECT count(DISTINCT cupid_account_id) FROM evaluations)"
                )
            )
        ).one()
        await s.rollback()
    keys = (
        "evaluations",
        "valid",
        "cycles",
        "supported",
        "not_supported",
        "inconclusive",
        "collecting",
        "daily_rows",
        "open_pairs",
        "distinct_cupids",
    )
    return dict(zip(keys, (int(v) for v in row), strict=True))


async def assign_probes(
    sm: async_sessionmaker[AsyncSession],
    mm: Any,
    prof: Profiler,
    cupids: list[uuid.UUID],
    want: int = 3,
) -> tuple[dict[uuid.UUID, list[uuid.UUID]], dict[str, Any]]:
    """`top_up` for each probe Cupid (the «next assignment» measurement). Returns their open items."""
    times: list[float] = []
    out: dict[uuid.UUID, list[uuid.UUID]] = {}
    prof.reset()
    for cupid in cupids:
        async with sm() as session:
            started = time.perf_counter()
            batch = await top_up(sm, session, mm, cupid, want, utcnow())
            times.append(time.perf_counter() - started)
        out[cupid] = [it.assignment.id for it in batch.items]
    stats = {
        **summary(times),
        **per_op(prof.reset(), len(cupids)),
        "items_mean": round(statistics.fmean(len(v) for v in out.values()), 2),
    }
    return out, stats


async def vote_sequential(
    sm: async_sessionmaker[AsyncSession],
    ev: Any,
    prof: Profiler,
    work: list[tuple[uuid.UUID, uuid.UUID]],
    rng: random.Random,
) -> dict[str, Any]:
    new_t: list[float] = []
    ops: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID, Decision]] = []
    prof.reset()
    cpu0, pg0, wall0 = time.process_time(), pg_cpu_seconds(), time.perf_counter()
    for cupid, aid in work:
        op = uuid.uuid4()
        decision = Decision.FIT if rng.random() < 0.6 else Decision.NO_FIT
        async with sm() as session:
            started = time.perf_counter()
            await record_evaluation(session, ev, cupid, aid, decision, op, utcnow())
            new_t.append(time.perf_counter() - started)
        ops.append((cupid, aid, op, decision))
    wall = time.perf_counter() - wall0
    result: dict[str, Any] = {
        "new": {
            **summary(new_t),
            **per_op(prof.reset(), len(work)),
            "client_cpu_s": round(time.process_time() - cpu0, 2),
            "pg_cpu_s": round(pg_cpu_seconds() - pg0, 2),
            "ops_per_s": round(len(work) / wall, 1),
        }
    }
    replay_t: list[float] = []
    for cupid, aid, op, decision in ops[:300]:
        async with sm() as session:
            started = time.perf_counter()
            receipt = await record_evaluation(session, ev, cupid, aid, decision, op, utcnow())
            replay_t.append(time.perf_counter() - started)
            assert receipt.replayed
    result["replay"] = {**summary(replay_t), **per_op(prof.reset(), len(replay_t))}
    return result


async def bench_reads(
    sm: async_sessionmaker[AsyncSession], ev: Any, prof: Profiler, cupids: list[uuid.UUID]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    act: list[float] = []
    prof.reset()
    for cupid in cupids:
        async with sm() as s:
            started = time.perf_counter()
            await activity_svc.get_activity(s, ev, cupid, utcnow())
            act.append(time.perf_counter() - started)
            await s.rollback()
    out["activity"] = {**summary(act), **per_op(prof.reset(), len(cupids))}
    hist: list[float] = []
    for cupid in cupids:
        async with sm() as s:
            started = time.perf_counter()
            page = await activity_svc.history(s, cupid, None, 20)
            if page.next_cursor:
                await activity_svc.history(s, cupid, page.next_cursor, 20)
            hist.append(time.perf_counter() - started)
            await s.rollback()
    out["history_2_pages"] = {**summary(hist), **per_op(prof.reset(), len(cupids))}
    return out


async def run_concurrent(
    sm: async_sessionmaker[AsyncSession],
    ev: Any,
    work: list[tuple[uuid.UUID, uuid.UUID]],
    workers: int,
) -> dict[str, Any]:
    lat: list[float] = []
    errors: dict[str, int] = {}
    queue: asyncio.Queue[tuple[uuid.UUID, uuid.UUID]] = asyncio.Queue()
    for item in work:
        queue.put_nowait(item)

    async def worker() -> None:
        while True:
            try:
                cupid, aid = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            try:
                async with sm() as session:
                    started = time.perf_counter()
                    await record_evaluation(
                        session, ev, cupid, aid, Decision.FIT, uuid.uuid4(), utcnow()
                    )
                    lat.append(time.perf_counter() - started)
            except Exception as exc:
                errors[type(exc).__name__] = errors.get(type(exc).__name__, 0) + 1

    cpu0, pg0, wall0 = time.process_time(), pg_cpu_seconds(), time.perf_counter()
    await asyncio.gather(*(worker() for _ in range(workers)))
    wall = time.perf_counter() - wall0
    return {
        **summary(lat),
        "workers": workers,
        "ops": len(lat),
        "ops_per_s": round(len(lat) / wall, 1) if wall else 0,
        "errors": errors,
        "client_cpu_pct": round((time.process_time() - cpu0) / wall * 100) if wall else 0,
        "pg_cpu_s": round(pg_cpu_seconds() - pg0, 2),
    }


@dataclass
class LockSamples:
    samples: int = 0
    with_lock_wait: int = 0
    max_waiting: int = 0
    ungranted_max: int = 0
    wait_events: dict[str, int] = field(default_factory=dict)


async def monitor_locks(engine: AsyncEngine, stop: asyncio.Event, out: LockSamples) -> None:
    async with engine.connect() as conn:
        while not stop.is_set():
            rows = (
                await conn.execute(
                    sa.text(
                        "SELECT coalesce(wait_event_type,'') || ':' || coalesce(wait_event,'') FROM pg_stat_activity "
                        "WHERE datname = current_database() AND pid <> pg_backend_pid() AND state = 'active' AND wait_event_type IS NOT NULL"
                    )
                )
            ).all()
            ungranted = int(
                await conn.scalar(sa.text("SELECT count(*) FROM pg_locks WHERE NOT granted")) or 0
            )
            await conn.rollback()
            waiting = [r[0] for r in rows]
            out.samples += 1
            lock_waits = [w for w in waiting if w.startswith("Lock:")]
            if lock_waits or ungranted:
                out.with_lock_wait += 1
            out.max_waiting = max(out.max_waiting, len(lock_waits))
            out.ungranted_max = max(out.ungranted_max, ungranted)
            for w in waiting:
                out.wait_events[w] = out.wait_events.get(w, 0) + 1
            await asyncio.sleep(0.004)


async def hot_pair(
    sm: async_sessionmaker[AsyncSession],
    engine: AsyncEngine,
    ev: Any,
    cupids: list[uuid.UUID],
    rng: random.Random,
) -> dict[str, Any]:
    """HOT_CUPIDS Cupids vote the SAME pair at once, vs. the same number on DIFFERENT pairs.

    The assignments of the hot pair are created with SQL (the engine hands a pair to a Cupid at a time
    and cannot be told which one); every vote goes through `record_evaluation` and its live check."""
    now = utcnow()
    res: dict[str, Any] = {"cupids": HOT_CUPIDS, "trials": HOT_TRIALS}
    async with sm() as s:
        pairs = (
            await s.execute(
                sa.text(
                    "SELECT p.id, p.account_low, p.account_high, p.revision, p.engine_version, p.evaluation_cycle FROM matchmaking_pairs p "
                    "WHERE p.status = 'active' AND p.evaluation_open AND NOT EXISTS (SELECT 1 FROM evaluation_pair_cycles c WHERE c.pair_id = p.id) "
                    "ORDER BY md5(p.id::text || 'hot') LIMIT :n"
                ),
                {"n": HOT_TRIALS * (HOT_CUPIDS + 1)},
            )
        ).all()
        await s.rollback()
    if len(pairs) < HOT_TRIALS * (HOT_CUPIDS + 1) or len(cupids) < HOT_TRIALS * HOT_CUPIDS * 2:
        return {"skipped": "faltan parejas o Cupidos libres"}
    ass_cols = (
        "id",
        "pair_id",
        "cupid_account_id",
        "status",
        "pair_revision",
        "engine_version",
        "assigned_at",
        "expires_at",
        "delivered_at",
        "evaluation_cycle",
    )

    async def make_assignments(
        work: list[tuple[Any, uuid.UUID]],
    ) -> list[tuple[uuid.UUID, uuid.UUID]]:
        rows = [
            (
                uuid.uuid4(),
                p[0],
                c,
                "assigned",
                p[3],
                p[4],
                now - timedelta(seconds=60),
                now + timedelta(minutes=30),
                now - timedelta(seconds=30),
                p[5],
            )
            for p, c in work
        ]
        async with sm() as s:
            await copy_rows(s, "matchmaking_assignments", ass_cols, rows)
            await s.commit()
        return [(r[2], r[0]) for r in rows]

    out: dict[str, list[Any]] = {"hot": [], "spread": []}
    lock_total = LockSamples()
    for trial in range(HOT_TRIALS):
        for mode in ("hot", "spread"):
            idx = trial * 2 + (0 if mode == "hot" else 1)
            chunk = cupids[idx * HOT_CUPIDS : (idx + 1) * HOT_CUPIDS]
            if mode == "hot":
                pair = pairs[trial]
                work = [(pair, c) for c in chunk if c not in (pair[1], pair[2])]
            else:
                base = HOT_TRIALS + trial * HOT_CUPIDS
                work = [
                    (pairs[base + j], c)
                    for j, c in enumerate(chunk)
                    if c not in (pairs[base + j][1], pairs[base + j][2])
                ]
            items = await make_assignments(work)
            async with sm() as s:
                dl0 = int(
                    await s.scalar(
                        sa.text(
                            "SELECT deadlocks FROM pg_stat_database WHERE datname = current_database()"
                        )
                    )
                    or 0
                )
                await s.rollback()
            stop = asyncio.Event()
            samples = LockSamples()
            mon = asyncio.create_task(monitor_locks(engine, stop, samples))
            await asyncio.sleep(0.05)
            lat: list[float] = []
            errors: dict[str, int] = {}

            async def one(cupid: uuid.UUID, aid: uuid.UUID) -> None:
                try:
                    async with sm() as session:
                        started = time.perf_counter()
                        await record_evaluation(
                            session,
                            ev,
                            cupid,
                            aid,
                            Decision.FIT if rng.random() < 0.6 else Decision.NO_FIT,
                            uuid.uuid4(),
                            utcnow(),
                        )
                        lat.append(time.perf_counter() - started)
                except Exception as exc:
                    errors[type(exc).__name__] = errors.get(type(exc).__name__, 0) + 1

            wall0 = time.perf_counter()
            await asyncio.gather(*(one(c, a) for c, a in items))
            wall = time.perf_counter() - wall0
            stop.set()
            await mon
            async with sm() as s:
                dl1 = int(
                    await s.scalar(
                        sa.text(
                            "SELECT deadlocks FROM pg_stat_database WHERE datname = current_database()"
                        )
                    )
                    or 0
                )
                await s.rollback()
            out[mode].append(
                {
                    "wall_ms": round(wall * 1000, 1),
                    "lat": lat,
                    "errors": errors,
                    "deadlocks": dl1 - dl0,
                    "samples": samples,
                }
            )
            if mode == "hot":
                lock_total.samples += samples.samples
                lock_total.with_lock_wait += samples.with_lock_wait
                lock_total.max_waiting = max(lock_total.max_waiting, samples.max_waiting)
                lock_total.ungranted_max = max(lock_total.ungranted_max, samples.ungranted_max)
                for k, v in samples.wait_events.items():
                    lock_total.wait_events[k] = lock_total.wait_events.get(k, 0) + v
    for mode in ("hot", "spread"):
        lats = [x for t in out[mode] for x in t["lat"]]
        walls = [t["wall_ms"] for t in out[mode]]
        spread_samples = [t["samples"] for t in out[mode]]
        res[mode] = {
            **summary(lats),
            "ops": len(lats),
            "wall_ms_per_batch_median": round(statistics.median(walls), 1),
            "errors": {
                k: sum(t["errors"].get(k, 0) for t in out[mode])
                for t in out[mode]
                for k in t["errors"]
            },
            "deadlocks": sum(t["deadlocks"] for t in out[mode]),
            "monitor_samples": sum(x.samples for x in spread_samples),
            "samples_with_lock_wait": sum(x.with_lock_wait for x in spread_samples),
            "max_backends_waiting_on_lock": max(x.max_waiting for x in spread_samples),
            "max_ungranted_locks": max(x.ungranted_max for x in spread_samples),
            "wait_events": {
                k: sum(x.wait_events.get(k, 0) for x in spread_samples)
                for k in {k for x in spread_samples for k in x.wait_events}
            },
        }
    res["contention_ratio_p50"] = round(
        res["hot"]["p50_ms"] / max(res["spread"]["p50_ms"], 0.01), 2
    )
    return res


# -------------------------------------------------------------------------------- EXPLAIN
def _nodes(plan: dict[str, Any], acc: list[dict[str, Any]]) -> list[dict[str, Any]]:
    acc.append(
        {
            "node": plan.get("Node Type"),
            "index": plan.get("Index Name"),
            "relation": plan.get("Relation Name"),
        }
    )
    for child in plan.get("Plans", []):
        _nodes(child, acc)
    return acc


async def explain_sql(session: AsyncSession, sql: str) -> dict[str, Any]:
    result = (
        await session.execute(sa.text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql))
    ).scalar_one()
    await session.rollback()
    root = result[0]
    nodes = _nodes(root["Plan"], [])
    return {
        "execution_ms": round(root["Execution Time"], 3),
        "planning_ms": round(root["Planning Time"], 3),
        "shared_hit": root["Plan"].get("Shared Hit Blocks"),
        "shared_read": root["Plan"].get("Shared Read Blocks"),
        "seq_scans_on": [n["relation"] for n in nodes if n["node"] == "Seq Scan"],
        "indexes": sorted({n["index"] for n in nodes if n["index"]}),
        "plan": " > ".join(
            f"{n['node']}{'(' + n['index'] + ')' if n['index'] else ''}" for n in nodes
        ),
    }


async def explains(sm: async_sessionmaker[AsyncSession], sample: dict[str, Any]) -> dict[str, Any]:
    c, o, a, p = sample["cupid"], sample["operation"], sample["assignment"], sample["pair"]
    q = {
        "lookup_operation": f"SELECT * FROM evaluations WHERE cupid_account_id = '{c}' AND operation_id = '{o}'",
        "lookup_assignment": f"SELECT * FROM evaluations WHERE cupid_account_id = '{c}' AND assignment_id = '{a}'",
        "lock_cycle_for_update": f"SELECT * FROM evaluation_pair_cycles WHERE pair_id = '{p}' AND cycle = 1 FOR UPDATE",
        "votes_of_cycle (reconcile/recompute)": f"SELECT id, created_at, decision, status, cupid_account_id FROM evaluations WHERE pair_id = '{p}' AND cycle = 1",
        "activity_totals": f"SELECT coalesce(sum(fits),0), coalesce(sum(no_fits),0) FROM evaluation_cupid_daily WHERE cupid_account_id = '{c}'",
        "activity_today": f"SELECT fits + no_fits FROM evaluation_cupid_daily WHERE cupid_account_id = '{c}' AND day = current_date",
        "activity_30_days": f"SELECT day, fits, no_fits FROM evaluation_cupid_daily WHERE cupid_account_id = '{c}' AND day >= current_date - 29",
        "history_page": f"SELECT id, decision, created_at FROM evaluations WHERE cupid_account_id = '{c}' ORDER BY created_at DESC, id DESC LIMIT 21",
        "burst_signal_count": f"SELECT count(*) FROM evaluations WHERE cupid_account_id = '{c}' AND created_at >= now() - interval '60 seconds'",
        "signal_dedupe": f"SELECT id FROM evaluation_signals WHERE cupid_account_id = '{c}' AND kind = 'burst' AND created_at > now() - interval '24 hours' LIMIT 1",
        "supported_pairs (Phase 7 feed)": "SELECT c.pair_id, c.cycle, c.valid_count FROM evaluation_pair_cycles c JOIN matchmaking_pairs p ON p.id = c.pair_id AND p.evaluation_cycle = c.cycle WHERE c.status = 'open' AND c.support_state = 'supported' AND c.supported_at IS NOT NULL ORDER BY c.supported_at, c.pair_id LIMIT 101",
        "stats_state_counts": "SELECT support_state, count(*) FROM evaluation_pair_cycles WHERE status = 'open' GROUP BY 1",
    }
    out: dict[str, Any] = {}
    async with sm() as s:
        for name, sql in q.items():
            out[name] = await explain_sql(s, sql)
        stmt = selection_statement(c, 200, 15)
        compiled = str(
            stmt.compile(dialect=s.get_bind().dialect, compile_kwargs={"literal_binds": True})
        )
        out["selection_window (next assignment)"] = await explain_sql(s, compiled)
    return out


async def sizes(sm: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    async with sm() as s:
        for table in (
            "evaluations",
            "evaluation_pair_cycles",
            "evaluation_cupid_daily",
            "evaluation_signals",
            "matchmaking_assignments",
            "matchmaking_pairs",
            "matchmaking_exposure",
        ):
            row = (
                await s.execute(
                    sa.text(
                        "SELECT pg_total_relation_size(CAST(:t AS regclass)), pg_relation_size(CAST(:t AS regclass)), "
                        "pg_indexes_size(CAST(:t AS regclass)), (SELECT reltuples::bigint FROM pg_class WHERE oid = CAST(:t AS regclass))"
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
        idx = await s.execute(
            sa.text(
                "SELECT indexrelname, idx_scan, pg_relation_size(indexrelid) FROM pg_stat_user_indexes WHERE relname IN ('evaluations','evaluation_pair_cycles','evaluation_cupid_daily') ORDER BY 3 DESC"
            )
        )
        out["indexes"] = {r[0]: {"mb": round(r[2] / 1e6, 1), "scans": int(r[1])} for r in idx.all()}
        await s.rollback()
    return out


# ------------------------------------------------------------------------------- one stage
async def stage(
    settings: Settings,
    engine: AsyncEngine,
    sm: async_sessionmaker[AsyncSession],
    prof: Profiler,
    mm: Any,
    ev: Any,
    volume: int,
    rng: random.Random,
    probes: list[uuid.UUID],
    bulk: list[uuid.UUID],
) -> dict[str, Any]:
    result: dict[str, Any] = {"target_volume": volume}
    t0 = time.perf_counter()
    result["load"] = await load_bulk(sm, rng, bulk, volume, reserved_pairs=12_000)
    result["load"]["wall_s"] = round(time.perf_counter() - t0, 1)
    print(f"  carga: {result['load']}", flush=True)
    result["aggregates_build"] = await build_aggregates(settings, sm)
    print(f"  agregados: {result['aggregates_build']}", flush=True)
    await vacuum(
        engine,
        (
            "evaluations",
            "evaluation_pair_cycles",
            "evaluation_cupid_daily",
            "matchmaking_assignments",
            "matchmaking_pairs",
            "evaluation_signals",
        ),
    )
    result["counters"] = await counters(sm)
    result["sizes"] = await sizes(sm)
    pg_before = None
    async with sm() as s:
        pg_before = await pg_counters(s)
    cpu_c0, cpu_p0 = time.process_time(), pg_cpu_seconds()
    # 1. next assignment (top_up) for 700 probe Cupids
    pool = probes[:700]
    items, result["next_assignment_top_up"] = await assign_probes(sm, mm, prof, pool)
    print(f"  top_up: {result['next_assignment_top_up']['p50_ms']} ms p50", flush=True)
    await asyncio.sleep(2.5)  # the votes below are not «fast votes»
    # 2. sequential votes (new + replay): 200 Cupids x their open items
    seq = [(c, a) for c in pool[:200] for a in items[c]]
    result["record_sequential"] = await vote_sequential(sm, ev, prof, seq, rng)
    print(
        f"  record: {result['record_sequential']['new']['p50_ms']} ms p50 / {result['record_sequential']['new']['sql_per_op']} SQL",
        flush=True,
    )
    # 3. concurrent workers (distinct Cupids; one vote each)
    firsts = [(c, items[c][0]) for c in pool[200:] if items[c]]
    result["concurrent"] = {}
    cursor = 0
    for workers, ops in ((1, 100), (10, 150), (50, 250)):
        chunk = firsts[cursor : cursor + ops]
        cursor += ops
        result["concurrent"][str(workers)] = await run_concurrent(sm, ev, chunk, workers)
        print(
            f"  concurrente {workers}: {result['concurrent'][str(workers)]['ops_per_s']} ops/s",
            flush=True,
        )
    # 4. reads (activity, history): bulk Cupids with the most votes
    async with sm() as s:
        top = [
            r[0]
            for r in await s.execute(
                sa.text(
                    "SELECT cupid_account_id FROM evaluations GROUP BY 1 ORDER BY count(*) DESC LIMIT 300"
                )
            )
        ]
        await s.rollback()
    result["reads"] = await bench_reads(sm, ev, prof, top)
    result["reads"]["cupids_sampled_votes_each"] = "los 300 Cupidos con más votos"
    # 5. hot pair
    result["hot_pair"] = await hot_pair(sm, engine, ev, probes[700:], rng)
    print(
        f"  pareja caliente: {json.dumps({k: v for k, v in result['hot_pair'].items() if k in ('hot', 'spread', 'contention_ratio_p50')}, default=str)[:400]}",
        flush=True,
    )
    # 6. process and database counters
    async with sm() as s:
        pg_after = await pg_counters(s)
    result["process"] = {
        "rss_mb": rss_mb(),
        "max_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
        "client_cpu_s_measure": round(time.process_time() - cpu_c0, 1),
        "pg_cpu_s_measure": round(pg_cpu_seconds() - cpu_p0, 1),
        "pg_counters_delta": delta(pg_after, pg_before),
    }
    # 7. EXPLAIN with a real vote of a probe
    async with sm() as s:
        row = (
            await s.execute(
                sa.text(
                    "SELECT e.cupid_account_id, e.operation_id, e.assignment_id, e.pair_id FROM evaluations e WHERE e.cupid_account_id = :c ORDER BY created_at DESC LIMIT 1"
                ),
                {"c": probes[0]},
            )
        ).one()
        await s.rollback()
    result["explain"] = await explains(
        sm, {"cupid": row[0], "operation": row[1], "assignment": row[2], "pair": row[3]}
    )
    return result


async def run(args: argparse.Namespace) -> dict[str, Any]:
    settings = load_settings(args.database_url)
    target = check_bench_database(settings)
    print(f"Base de datos de destino: {target}")
    sizes_wanted = sorted(int(s) for s in args.sizes.split(","))
    rng = random.Random(args.seed)
    async with open_db(settings) as (engine, sm):
        async with sm() as s:
            ids = await synthetic_cupids(s, DATASET, 0)
            await s.rollback()
        if len(ids) < PROBES + 1000:
            raise GuardError(
                f"el dataset {DATASET!r} no existe o es pequeño ({len(ids)} Cupidos): `make matchmaking-seed DATASET=bench …`."
            )
        probes, bulk = ids[:PROBES], ids[PROBES:]
        pairs = await ensure_pairs(sm, settings, args.min_pairs) if args.min_pairs else None
        await reset_state(sm)
        await vacuum(
            engine,
            (
                "matchmaking_pairs",
                "matchmaking_assignments",
                "evaluations",
                "evaluation_pair_cycles",
            ),
        )
        async with sm() as s:
            info = {
                "postgres": await s.scalar(sa.text("SELECT version()")),
                "settings": {
                    k: await s.scalar(sa.text(f"SHOW {k}"))
                    for k in (
                        "shared_buffers",
                        "work_mem",
                        "max_connections",
                        "synchronous_commit",
                        "effective_cache_size",
                        "wal_level",
                        "fsync",
                    )
                },
                "active_pairs": int(
                    await s.scalar(
                        sa.text("SELECT count(*) FROM matchmaking_pairs WHERE status='active'")
                    )
                    or 0
                ),
                "cupids_in_dataset": len(ids),
                "probes": len(probes),
                "bulk_cupids": len(bulk),
            }
            await s.rollback()
        info["cpu_count"] = os.cpu_count()
        info["ram_mb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e6)
        info["pairs_after_ensure"] = pairs
        print(f"Entorno: {json.dumps(info, default=str)}", flush=True)
        mm = make_context(settings)
        ev = build_evaluations(settings, mm)
        prof = Profiler(engine)
        results: dict[str, Any] = {
            "environment": info,
            "started": datetime.now(UTC).isoformat(),
            "stages": [],
        }
        for volume in sizes_wanted:
            print(f"== Volumen {volume} ==", flush=True)
            results["stages"].append(
                await stage(settings, engine, sm, prof, mm, ev, volume, rng, probes, bulk)
            )
        ev_ctx = ev
        t0 = time.perf_counter()
        final = await reconcile(sm, ev_ctx, utcnow(), fix=False)
        results["final_reconcile"] = {
            **final.as_counts(),
            "seconds": round(time.perf_counter() - t0, 1),
            "samples": final.samples[:3],
        }
        print(f"Reconcile final (solo lectura): {results['final_reconcile']}", flush=True)
    return results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.evaluations.bench")
    p.add_argument(
        "--sizes",
        default="1000,10000,100000",
        help="volúmenes acumulados de evaluaciones almacenadas",
    )
    p.add_argument("--min-pairs", type=int, default=0, help="genera parejas hasta tener N activas")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--database-url", default=None)
    p.add_argument(
        "--yes",
        action="store_true",
        help="obligatorio: BORRA las evaluaciones y asignaciones de la BD de benchmark",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.yes:
        print(
            "Falta --yes: borra evaluaciones y asignaciones de la BD de benchmark. No se ha hecho nada."
        )
        return 2
    try:
        results = asyncio.run(run(args))
    except GuardError as exc:
        return int(exc.code or 2)
    if args.out:
        args.out.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
        print(f"Resultados en {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
