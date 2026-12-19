# ruff: noqa: E501, S101, S311, S608, S106, B023, B007  (dev tool: seeded data, constant SQL, CLI output)
"""Performance benchmark of recommendations, decisions and matches on REAL PostgreSQL (DEVELOPMENT ONLY).

    python -m cupid_api.devtools.connections.bench --sizes 1000,10000,100000 --yes [--out /tmp/conn.json]

Needs a dedicated database whose name contains `bench` (`cupid_bench7`, migrated to head). Every stage
REBUILDS the volume (benchmark data, synthetic and labelled in `dev_synthetic_accounts`, dataset
`bench7`) for `size` opportunities and measures:

  * VOLUME (generated with server-side SQL, NEVER used to claim that mutual acceptance works):
    size/2 people, a pair and a `supported` cycle per opportunity, 2 participations (mixed
    states), 8 % matched (with their match), 12 % expired, 10 % declined, 2 % open but overdue,
    5 attribution rows (+ detached evaluations) per opportunity, from a pool of Cupids.
  * PROBES: 600 people (300 compatible couples, indexed through `refresh_candidate`) whose pairs
    are `supported`; their opportunities are created by the REAL generation (lazy for half, a full
    `run_generation` pass for the rest), then driven ONLY through the real application services:
    feed (`build_feed` + `mapping.to_feed`), `decide` (new, replay, match creation),
    `list_matches`, `cupid_impact`, `expire_due`; concurrent decisions on the SAME couple and on
    DIFFERENT couples (exactly one match each, no deadlock).
  * EXPLAIN (ANALYZE, BUFFERS) of the SELECTs those services executed, table/index sizes, CPU.

Application-level timings: no HTTP, JSON or token verification (see the E2E latencies for those).
Guards: refuses APP_ENV staging/production and databases that are not local `cupid*bench*`.
"""

import argparse
import asyncio
import json
import os
import platform
import random
import sys
import time
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.devtools.matchmaking.bench import (
    pg_counters,
    pg_cpu_seconds,
    rss_mb,
    summary,
    vacuum,
)
from cupid_api.devtools.matchmaking.common import (
    GuardError,
    Person,
    check_target,
    index_people,
    insert_people,
    load_settings,
    make_context,
    open_db,
    synthetic_id,
    utcnow,
)
from cupid_api.modules.connections.application import decisions, feed, impact, matches
from cupid_api.modules.connections.application.errors import ConnectionError_
from cupid_api.modules.connections.application.expiry import expire_due
from cupid_api.modules.connections.application.generation import (
    generate_for_account,
    run_generation,
)
from cupid_api.modules.connections.bootstrap import build_context as build_connections
from cupid_api.modules.connections.domain.rules import Decision
from cupid_api.modules.connections.presentation import mapping

DATASET = "bench7"
SEED = 7
MADRID = "28079"
PROBE_COUPLES = 300
LAZY_COUPLES = 150  # sequential measurements; the rest feed the concurrency trials
HOT_COUPLES = 60  # two simultaneous acceptances on the SAME couple
TABLES = (
    "connection_opportunities",
    "connection_participants",
    "matches",
    "connection_evidence",
    "connection_operations",
    "connection_events",
)


def check_bench_database(settings: Settings) -> str:
    label = check_target(settings)
    name = settings.database_url.get_secret_value().rsplit("/", 1)[-1].split("?")[0]
    if "bench" not in name:
        raise GuardError(f"la BD {name!r} no es de benchmark (el nombre debe contener `bench`).")
    return label


def hardware() -> dict[str, Any]:
    cpu = ""
    with open("/proc/cpuinfo") as fh:
        for line in fh:
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    mem = ""
    with open("/proc/meminfo") as fh:
        mem = fh.readline().split(":", 1)[1].strip()
    return {
        "cpus": os.cpu_count(),
        "cpuModel": cpu or platform.processor(),
        "memTotal": mem,
        "python": platform.python_version(),
        "note": "PostgreSQL, la aplicación y el generador de carga comparten esta máquina.",
    }


# ------------------------------------------------------------------------------ people
def _person(n: int, kind: str, today: date) -> Person:
    rng = random.Random(f"{DATASET}|{n}")
    woman = n % 2 == 0
    age = 24 + rng.randrange(0, 20)
    common: dict[str, Any] = {
        "account_id": synthetic_id(DATASET, SEED, n),
        "email": f"{kind}-{n}@example.com",
        "first_name": f"{kind.capitalize()}{n}",
        "birth_date": date(today.year - age, 5, 17),
        "city": MADRID,
    }
    if kind == "cupid":
        return Person(**common, cupid=True, seeking=False, sensitive_consent=True)
    return Person(
        **common,
        cupid=False,
        seeking=True,
        gender="woman" if woman else "man",
        genders=("man",) if woman else ("woman",),
        age_min=22,
        age_max=50,
        km=200,
        interests=("running", "books", "hiking"),
        lifestyle=("regular_exercise",),
        bio="Persona ficticia de benchmark.",
        photos=2,
        sensitive_consent=True,
        preferences=True,
    )


async def ensure_people(
    settings: Settings, sm: async_sessionmaker[AsyncSession], kind: str, start: int, count: int
) -> list[uuid.UUID]:
    """Idempotently create people `start..start+count` of `kind` (deterministic ids)."""
    today = utcnow().date()
    wanted = [_person(start + i, kind, today) for i in range(count)]
    async with sm() as session:
        have = {
            r[0]
            for r in await session.execute(
                sa.text(
                    "SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d AND account_id = ANY(:ids)"
                ),
                {"d": DATASET, "ids": [p.account_id for p in wanted]},
            )
        }
        await session.rollback()
    todo = [p for p in wanted if p.account_id not in have]
    for i in range(0, len(todo), 4000):
        async with sm() as session:
            await insert_people(
                session, todo[i : i + 4000], dataset=DATASET, seed=SEED,
                password_hash="!bench", photos="rows", factory=None, now=utcnow(), rng_seed=DATASET,
            )  # fmt: skip
            await session.commit()
    return [p.account_id for p in wanted]


# ------------------------------------------------------------------------------ volume
async def build_volume(
    sm: async_sessionmaker[AsyncSession], size: int, people: int, cupids: int
) -> dict[str, Any]:
    """Rebuild the benchmark volume with server-side SQL (labelled benchmark data)."""
    t0 = time.perf_counter()
    async with sm() as s:
        await s.execute(sa.text("SET LOCAL synchronous_commit = off"))
        marked = "SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d"
        await s.execute(
            sa.text(f"DELETE FROM matches WHERE account_low IN ({marked})"), {"d": DATASET}
        )
        await s.execute(
            sa.text(f"DELETE FROM connection_operations WHERE account_id IN ({marked})"),
            {"d": DATASET},
        )
        await s.execute(
            sa.text(
                "DELETE FROM matchmaking_pairs WHERE id IN (SELECT mp.id FROM matchmaking_pairs mp "
                "JOIN dev_synthetic_accounts d ON d.account_id = mp.account_low AND d.dataset = :d)"
            ),
            {"d": DATASET},
        )  # cascades cycles, opportunities (SET NULL) ...
        await s.execute(
            sa.text(
                "DELETE FROM connection_opportunities WHERE account_low IN (SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d)"
            ),
            {"d": DATASET},
        )
        await s.execute(
            sa.text(
                "DELETE FROM evaluations WHERE cupid_account_id IN (SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d)"
            ),
            {"d": DATASET},
        )
        await s.execute(sa.text("TRUNCATE connection_events"))
        await s.commit()
    async with sm() as s:
        await s.execute(
            sa.text(
                "CREATE TEMP TABLE bp AS SELECT row_number() OVER (ORDER BY account_id) - 1 AS n, account_id AS id "
                "FROM dev_synthetic_accounts WHERE dataset = :d AND account_id IN "
                "(SELECT account_id FROM profiles WHERE first_name LIKE 'Bulk%')"
            ),
            {"d": DATASET},
        )
        await s.execute(
            sa.text(
                "CREATE TEMP TABLE bc AS SELECT row_number() OVER (ORDER BY account_id) - 1 AS n, account_id AS id "
                "FROM dev_synthetic_accounts WHERE dataset = :d AND account_id IN "
                "(SELECT account_id FROM profiles WHERE first_name LIKE 'Cupid%')"
            ),
            {"d": DATASET},
        )
        await s.execute(
            sa.text(
                "CREATE TEMP TABLE bo AS SELECT k, "
                " LEAST(a.id, b.id) AS lo, GREATEST(a.id, b.id) AS hi, "
                " gen_random_uuid() AS opp_id, gen_random_uuid() AS pair_id, "
                " CASE WHEN k % 100 < 68 THEN 'open' WHEN k % 100 < 70 THEN 'overdue' WHEN k % 100 < 78 THEN 'matched' "
                "      WHEN k % 100 < 90 THEN 'expired' ELSE 'declined' END AS kind "
                "FROM generate_series(0, :v - 1) AS k "
                "JOIN bp a ON a.n = k % :p JOIN bp b ON b.n = (k % :p + 1 + k / :p) % :p"
            ),
            {"v": size, "p": people},
        )
        await s.execute(sa.text("DELETE FROM bo WHERE lo = hi"))
        await s.execute(
            sa.text(
                "INSERT INTO matchmaking_pairs (id, account_low, account_high, status, bucket, score, score_components, engine_version, "
                " low_profile_version, high_profile_version, low_preferences_version, high_preferences_version, evaluation_open, recommendation_lock) "
                "SELECT pair_id, lo, hi, 'active', 'explore', 500, '{}', 'bench', 1, 1, 1, 1, false, "
                " CASE kind WHEN 'matched' THEN 'matched' WHEN 'declined' THEN 'declined' WHEN 'expired' THEN NULL ELSE 'recommended' END FROM bo"
            )
        )
        await s.execute(
            sa.text(
                "INSERT INTO evaluation_pair_cycles (pair_id, cycle, status, support_state, fits, no_fits, valid_count, distinct_cupids, confidence, "
                " supported_at, policy_version, cycle_policy_version) "
                "SELECT pair_id, 1, 'open', 'supported', 5, 0, 5, 5, 800, now() - interval '3 days', 'sup-1', 'bench' FROM bo"
            )
        )
        await s.execute(
            sa.text(
                "INSERT INTO connection_opportunities (id, pair_id, account_low, account_high, cycle, status, close_reason, rules_version, "
                " attribution_version, support_policy_version, support_valid_count, support_fits, supported_at, created_at, available_at, expires_at, closed_at, matched_at) "
                "SELECT opp_id, pair_id, lo, hi, 1, "
                " CASE kind WHEN 'matched' THEN 'matched' WHEN 'expired' THEN 'closed' WHEN 'declined' THEN 'closed' ELSE 'open' END, "
                " CASE kind WHEN 'expired' THEN 'expired' WHEN 'declined' THEN 'declined' END, 'rec-1', 'attr-1', 'sup-1', 5, 5, "
                " now() - interval '3 days', now() - interval '2 days' - (k % 5000) * interval '1 second', now() - interval '2 days' - (k % 5000) * interval '1 second', "
                " CASE kind WHEN 'overdue' THEN now() - interval '1 hour' WHEN 'expired' THEN now() - interval '1 day' ELSE now() + interval '12 days' END, "
                " CASE WHEN kind IN ('expired','declined') THEN now() - interval '1 day' END, CASE WHEN kind = 'matched' THEN now() - interval '1 day' END FROM bo"
            )
        )
        await s.execute(
            sa.text(
                "INSERT INTO connection_participants (id, opportunity_id, account_id, other_account_id, state, delivered_at, decided_at) "
                "SELECT gen_random_uuid(), opp_id, acc, other, st, now() - interval '2 days', CASE WHEN st = 'pending' THEN NULL ELSE now() - interval '1 day' END FROM ("
                " SELECT opp_id, lo AS acc, hi AS other, CASE WHEN kind = 'matched' THEN 'interested' WHEN kind = 'declined' THEN 'declined' "
                "   WHEN kind IN ('expired','overdue') THEN 'pending' ELSE (ARRAY['pending','pending','pending','pending','interested','pending','declined','pending','interested','declined'])[k % 10 + 1] END AS st FROM bo "
                " UNION ALL "
                " SELECT opp_id, hi, lo, CASE WHEN kind = 'matched' THEN 'interested' WHEN kind = 'declined' THEN 'pending' "
                "   WHEN kind IN ('expired','overdue') THEN 'pending' ELSE (ARRAY['pending','pending','pending','pending','pending','interested','pending','declined','declined','declined'])[k % 10 + 1] END FROM bo"
                ") x"
            )
        )
        await s.execute(
            sa.text(
                "INSERT INTO matches (id, account_low, account_high, pair_id, opportunity_id, status, end_reason, ended_at, created_at, rules_version) "
                "SELECT gen_random_uuid(), lo, hi, pair_id, opp_id, CASE WHEN k % 10 = 0 THEN 'ended' ELSE 'active' END, "
                " CASE WHEN k % 10 = 0 THEN 'ended_by_participant' END, CASE WHEN k % 10 = 0 THEN now() END, now() - interval '1 day' + (k % 1000) * interval '1 second', 'rec-1' FROM bo WHERE kind = 'matched'"
            )
        )
        await s.execute(
            sa.text(
                "CREATE TEMP TABLE be AS SELECT bo.opp_id, j, gen_random_uuid() AS ev_id, c.id AS cupid FROM bo "
                "CROSS JOIN generate_series(0, 4) AS j JOIN bc c ON c.n = (bo.k * 5 + j) % :c"
            ),
            {"c": cupids},
        )
        await s.execute(
            sa.text(
                "INSERT INTO evaluations (id, operation_id, cupid_account_id, cycle, decision, policy_version, cycle_policy_version, engine_version) "
                "SELECT ev_id, gen_random_uuid(), cupid, 1, 'fit', 'sup-1', 'bench', 'bench' FROM be"
            )
        )
        await s.execute(
            sa.text(
                "INSERT INTO connection_evidence (opportunity_id, evaluation_id, cupid_account_id, decision) SELECT opp_id, ev_id, cupid, 'fit' FROM be"
            )
        )
        await s.commit()
    return {"buildSeconds": round(time.perf_counter() - t0, 1)}


async def row_counts(sm: async_sessionmaker[AsyncSession]) -> dict[str, int]:
    out: dict[str, int] = {}
    async with sm() as s:
        for t in (*TABLES, "evaluations", "matchmaking_pairs"):
            out[t] = int(await s.scalar(sa.text(f"SELECT count(*) FROM {t}")) or 0)
        await s.rollback()
    return out


# ------------------------------------------------------------------------------ probes
async def make_probes(
    settings: Settings, sm: async_sessionmaker[AsyncSession]
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """300 compatible couples (a woman and a man), indexed through the real candidate refresh,
    with a `supported` pair and cycle (the Cupid votes behind them are not needed to measure)."""
    ids = await ensure_people(settings, sm, "probe", 10_000_000, PROBE_COUPLES * 2)
    async with sm() as s:
        await s.execute(
            sa.text(
                "UPDATE profiles SET first_name = 'Probe' || substr(first_name, 6) WHERE account_id = ANY(:i) AND first_name NOT LIKE 'Probe%'"
            ),
            {"i": ids},
        )
        await s.commit()
    await index_people(sm, make_context(settings), ids, utcnow(), concurrency=4)
    women = ids[0::2]
    men = ids[1::2]
    couples = [(w, m) for w, m in zip(women, men, strict=True)]
    async with sm() as s:
        await s.execute(
            sa.text(
                "DELETE FROM matchmaking_pairs WHERE account_low = ANY(:i) OR account_high = ANY(:i)"
            ),
            {"i": ids},
        )
        for w, m in couples:
            lo, hi = sorted((w, m))
            pid = uuid.uuid4()
            await s.execute(
                sa.text(
                    "INSERT INTO matchmaking_pairs (id, account_low, account_high, status, bucket, score, score_components, engine_version, low_profile_version, "
                    "high_profile_version, low_preferences_version, high_preferences_version, evaluation_open) "
                    "SELECT :id, :lo, :hi, 'active', 'explore', 500, '{}', 'bench', "
                    "(SELECT profile_version FROM matchmaking_candidates WHERE account_id = :lo), (SELECT profile_version FROM matchmaking_candidates WHERE account_id = :hi), "
                    "(SELECT preferences_version FROM matchmaking_candidates WHERE account_id = :lo), (SELECT preferences_version FROM matchmaking_candidates WHERE account_id = :hi), false"
                ),
                {"id": pid, "lo": lo, "hi": hi},
            )
            await s.execute(
                sa.text(
                    "INSERT INTO evaluation_pair_cycles (pair_id, cycle, status, support_state, fits, no_fits, valid_count, distinct_cupids, confidence, supported_at, policy_version, cycle_policy_version) "
                    "VALUES (:id, 1, 'open', 'supported', 5, 0, 5, 5, 800, now() - interval '1 hour', 'sup-1', 'bench')"
                ),
                {"id": pid},
            )
        await s.commit()
    return couples


async def participants_of(
    sm: async_sessionmaker[AsyncSession], couples: list[tuple[uuid.UUID, uuid.UUID]]
) -> dict[uuid.UUID, uuid.UUID]:
    flat = [x for c in couples for x in c]
    async with sm() as s:
        rows = (
            await s.execute(
                sa.text(
                    "SELECT account_id, id FROM connection_participants WHERE account_id = ANY(:a)"
                ),
                {"a": flat},
            )
        ).all()
        await s.rollback()
    return {r[0]: r[1] for r in rows}


# ------------------------------------------------------------------------------ measuring
class Capture:
    """Collects the SELECT statements (with parameters) an operation executes, for EXPLAIN."""

    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine.sync_engine
        self.statements: list[tuple[str, Any]] = []
        self.count = 0
        self.active = False

        @event.listens_for(self.engine, "before_cursor_execute")
        def _record(
            conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
        ) -> None:
            if self.active:
                self.count += 1
                if statement.lstrip().upper().startswith("SELECT"):
                    self.statements.append((statement, parameters))

    def start(self) -> None:
        self.statements.clear()
        self.count = 0
        self.active = True

    def stop(self) -> list[tuple[str, Any]]:
        self.active = False
        return list(self.statements)


async def timed(fn: Any, *args: Any) -> tuple[float, Any, bool]:
    t0 = time.perf_counter()
    ok = True
    result: Any = None
    try:
        result = await fn(*args)
    except ConnectionError_:
        ok = False
    return time.perf_counter() - t0, result, ok


async def explain(
    sm: async_sessionmaker[AsyncSession], statements: list[tuple[str, Any]], label: str
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for statement, params in statements:
        key = statement[:200]
        if key in seen or "FOR UPDATE" in statement.upper():
            continue
        seen.add(key)
        async with sm() as s:
            try:
                conn = await s.connection()
                rows = (
                    await conn.exec_driver_sql(
                        "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + statement, params
                    )
                ).all()
            except Exception as exc:
                await s.rollback()
                out.append({"label": label, "error": type(exc).__name__, "sql": statement[:160]})
                continue
            await s.rollback()
        plan = rows[0][0][0]
        nodes: list[dict[str, Any]] = []

        def walk(node: dict[str, Any]) -> None:
            nodes.append(node)
            for child in node.get("Plans", []):
                walk(child)

        walk(plan["Plan"])
        out.append(
            {
                "label": label,
                "sql": " ".join(statement.split())[:150],
                "executionMs": round(plan.get("Execution Time", 0.0), 2),
                "sharedHit": plan["Plan"].get("Shared Hit Blocks"),
                "sharedRead": plan["Plan"].get("Shared Read Blocks"),
                "nodes": sorted(
                    {
                        f"{n['Node Type']}"
                        + (f"({n['Index Name']})" if n.get("Index Name") else "")
                        for n in nodes
                    }
                ),
                "seqScans": sorted(
                    {
                        n["Relation Name"]
                        for n in nodes
                        if n["Node Type"] == "Seq Scan"
                        and n.get("Rows Removed by Filter", 0) + n.get("Actual Rows", 0) > 1000
                    }
                ),
            }
        )
    return out


async def sizes(sm: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    async with sm() as s:
        for t in TABLES:
            row = (
                await s.execute(
                    sa.text(
                        "SELECT pg_total_relation_size(CAST(:t AS regclass)), pg_relation_size(CAST(:t AS regclass)), pg_indexes_size(CAST(:t AS regclass))"
                    ),
                    {"t": t},
                )
            ).one()
            out[t] = {
                "totalMB": round(row[0] / 2**20, 1),
                "tableMB": round(row[1] / 2**20, 1),
                "indexesMB": round(row[2] / 2**20, 1),
            }
        idx = (
            await s.execute(
                sa.text(
                    "SELECT relname, round(pg_relation_size(indexrelid)/1048576.0, 1) FROM pg_stat_user_indexes "
                    "WHERE relname = ANY(:t) ORDER BY pg_relation_size(indexrelid) DESC LIMIT 8"
                ),
                {"t": list(TABLES)},
            )
        ).all()
        out["largestIndexesMB"] = {r[0]: float(r[1]) for r in idx}
        await s.rollback()
    return out


async def stage(
    settings: Settings, engine: AsyncEngine, sm: async_sessionmaker[AsyncSession], size: int
) -> dict[str, Any]:
    people = max(2000, size // 2)
    cupids = max(500, size // 20)
    result: dict[str, Any] = {"size": size, "people": people, "cupids": cupids}
    t0 = time.perf_counter()
    await ensure_people(settings, sm, "bulk", 0, people)
    await ensure_people(settings, sm, "cupid", 5_000_000, cupids)
    result["peopleLoadSeconds"] = round(time.perf_counter() - t0, 1)
    result["volume"] = await build_volume(sm, size, people, cupids)
    couples = await make_probes(settings, sm)
    await vacuum(
        engine,
        (
            *TABLES,
            "matchmaking_pairs",
            "evaluation_pair_cycles",
            "evaluations",
            "connection_participants",
        ),
    )
    result["rows"] = await row_counts(sm)
    ctx = build_connections(settings, make_context(settings))
    cap = Capture(engine)
    cpu0, pg0 = time.process_time(), pg_cpu_seconds()
    wall0 = time.perf_counter()
    explained: list[dict[str, Any]] = []

    # ---- generation: lazy (first half) and a full pass (the rest, plus every bulk supported pair)
    lazy, batch = couples[:LAZY_COUPLES], couples[LAZY_COUPLES:]
    samples: list[float] = []
    for w, _m in lazy:
        async with sm() as s:
            dt, created, _ok = await timed(generate_for_account, s, ctx, w, utcnow())
        samples.append(dt)
        assert created == 1, "la generación perezosa debía crear la oportunidad"
    result["generateLazy"] = summary(samples)
    t = time.perf_counter()
    report = await run_generation(sm, ctx, utcnow())
    result["generationFullPass"] = {
        "seconds": round(time.perf_counter() - t, 2),
        "scanned": report.scanned,
        "created": report.created,
        "skipped": dict(report.skipped),
        "deferredCaps": report.deferred_caps,
    }
    assert report.created == len(batch), (report.created, len(batch))
    part = await participants_of(sm, couples)

    # ---- feed
    feed_s: list[float] = []
    for i, (w, _m) in enumerate(lazy):
        async with sm() as s:
            if i == 0:
                cap.start()
            t = time.perf_counter()
            res = await feed.build_feed(s, ctx, w, 5, utcnow())
            await mapping.to_feed(s, ctx, res, utcnow())
            feed_s.append(time.perf_counter() - t)
            if i == 0:
                explained += await explain(sm, cap.stop(), "feed")
                result["feedStatements"] = cap.count
    result["feed"] = summary(feed_s)
    heavy = None
    async with sm() as s:
        heavy = (
            await s.execute(
                sa.text(
                    "SELECT cp.account_id FROM connection_participants cp JOIN dev_synthetic_accounts d ON d.account_id = cp.account_id "
                    "WHERE d.dataset = :d AND cp.account_id NOT IN (SELECT account_id FROM profiles WHERE first_name LIKE 'Probe%') "
                    "GROUP BY cp.account_id ORDER BY count(*) DESC LIMIT 200"
                ),
                {"d": DATASET},
            )
        ).all()
        await s.rollback()
    bulk_feed: list[float] = []
    for (acc,) in heavy[:100]:
        async with sm() as s:
            t = time.perf_counter()
            res = await feed.build_feed(s, ctx, acc, 5, utcnow())
            await mapping.to_feed(s, ctx, res, utcnow())
            bulk_feed.append(time.perf_counter() - t)
    result["feedBulkPeopleWithManyParticipations"] = summary(bulk_feed)

    # ---- decisions (sequential on the lazy couples): new, replay, match creation
    new_s, replay_s, match_s, outcome = [], [], [], {"matches": 0, "errors": 0}
    ops: dict[uuid.UUID, uuid.UUID] = {}
    for i, (w, m) in enumerate(lazy):
        ops[w] = uuid.uuid4()
        async with sm() as s:
            if i == 0:
                cap.start()
            dt, _r, ok = await timed(
                decisions.decide, s, ctx, w, part[w], Decision.INTERESTED, ops[w], utcnow()
            )
            if i == 0:
                explained += await explain(sm, cap.stop(), "decide")
                result["decideStatements"] = cap.count
        new_s.append(dt)
        outcome["errors"] += 0 if ok else 1
    for w, _m in lazy:
        async with sm() as s:
            dt, _r, _ok = await timed(
                decisions.decide, s, ctx, w, part[w], Decision.INTERESTED, ops[w], utcnow()
            )
        replay_s.append(dt)
    for _w, m in lazy:
        async with sm() as s:
            dt, res, ok = await timed(
                decisions.decide, s, ctx, m, part[m], Decision.INTERESTED, uuid.uuid4(), utcnow()
            )
        match_s.append(dt)
        if ok and res.match_id is not None:
            outcome["matches"] += 1
        else:
            outcome["errors"] += 1
    result["decideNew"], result["decideReplay"], result["decideCreatesMatch"] = (
        summary(new_s),
        summary(replay_s),
        summary(match_s),
    )
    result["sequentialOutcome"] = outcome

    # ---- match list (probe people with one match; bulk people with several)
    lm: list[float] = []
    for i, (w, _m) in enumerate(lazy):
        async with sm() as s:
            if i == 0:
                cap.start()
            t = time.perf_counter()
            items, _next = await matches.list_matches(s, ctx, w, None, 20, utcnow())
            await mapping.to_match_summaries(s, ctx, items, utcnow())
            lm.append(time.perf_counter() - t)
            if i == 0:
                explained += await explain(sm, cap.stop(), "matches")
    result["matchList"] = summary(lm)
    async with sm() as s:
        rich = (
            await s.execute(
                sa.text(
                    "SELECT account_low, count(*) FROM matches GROUP BY account_low ORDER BY 2 DESC LIMIT 100"
                )
            )
        ).all()
        await s.rollback()
    rl: list[float] = []
    for acc, _n in rich:
        async with sm() as s:
            t = time.perf_counter()
            items, _next = await matches.list_matches(s, ctx, acc, None, 20, utcnow())
            await mapping.to_match_summaries(s, ctx, items, utcnow())
            rl.append(time.perf_counter() - t)
    result["matchListBulkPeople"] = summary(rl)

    # ---- impact (bulk Cupids with evidence)
    async with sm() as s:
        cu = (
            await s.execute(
                sa.text(
                    "SELECT cupid_account_id FROM connection_evidence GROUP BY 1 ORDER BY count(*) DESC LIMIT 200"
                )
            )
        ).all()
        await s.rollback()
    await ensure_cupid_flags(sm, [r[0] for r in cu])
    imp: list[float] = []
    for i, (c,) in enumerate(cu):
        async with sm() as s:
            if i == 0:
                cap.start()
            dt, _r, _ok = await timed(impact.cupid_impact, s, ctx, c, utcnow())
            if i == 0:
                explained += await explain(sm, cap.stop(), "impact")
        imp.append(dt)
    result["impact"] = summary(imp)
    result["impactEvidenceRowsOfHeaviestCupid"] = await scalar(
        sm, "SELECT count(*) FROM connection_evidence WHERE cupid_account_id = :c", c=cu[0][0]
    )

    # ---- expiry of the overdue bulk opportunities
    t = time.perf_counter()
    closed_total, passes = 0, 0
    while True:
        async with sm() as s:
            n = await expire_due(s, ctx, utcnow())
            await s.commit()
        closed_total += n
        passes += 1
        if n == 0 or passes > 400:
            break
    result["expireDue"] = {
        "closed": closed_total,
        "passes": passes,
        "seconds": round(time.perf_counter() - t, 2),
    }

    # ---- concurrency: the SAME couple and DIFFERENT couples
    hot, spread = batch[:HOT_COUPLES], batch[HOT_COUPLES:]
    hot_s: list[float] = []
    hot_errors = 0

    async def one(a: uuid.UUID) -> tuple[float, Any, bool]:
        async with sm() as s:
            return await timed(
                decisions.decide, s, ctx, a, part[a], Decision.INTERESTED, uuid.uuid4(), utcnow()
            )

    for w, m in hot:
        t = time.perf_counter()
        (_da, ra, oka), (_db, rb, okb) = await asyncio.gather(one(w), one(m))
        hot_s.append(time.perf_counter() - t)
        made = [r.match_id for r, ok in ((ra, oka), (rb, okb)) if ok and r.match_id is not None]
        if len(made) != 1 or not (oka and okb):
            hot_errors += 1
    result["hotCouple"] = {**summary(hot_s), "couples": len(hot), "violations": hot_errors}
    t = time.perf_counter()
    res_all = await asyncio.gather(*(one(x) for c in spread for x in c))
    wall = time.perf_counter() - t
    result["parallelCouples"] = {
        "couples": len(spread),
        "concurrentRequests": len(res_all),
        "wallSeconds": round(wall, 2),
        "requestsPerSecond": round(len(res_all) / wall, 1),
        **summary([r[0] for r in res_all]),
        "failures": sum(1 for r in res_all if not r[2]),
    }
    result["matchesCreatedByRaces"] = await scalar(
        sm,
        "SELECT count(*) FROM matches m JOIN dev_synthetic_accounts d ON d.account_id = m.account_low AND d.dataset = :d "
        "WHERE m.account_low = ANY(:ids)",
        d=DATASET,
        ids=[x for c in (*hot, *spread) for x in c],
    )
    result["expectedMatchesFromRaces"] = len(hot) + len(spread)
    result["duplicateMatches"] = await scalar(
        sm,
        "SELECT count(*) FROM (SELECT 1 FROM matches GROUP BY account_low, account_high HAVING count(*) > 1) x",
    )
    result["explain"] = explained
    result["tableSizes"] = await sizes(sm)
    result["cpu"] = {
        "clientSeconds": round(time.process_time() - cpu0, 1),
        "postgresSeconds": round(pg_cpu_seconds() - pg0, 1),
        "wallSeconds": round(time.perf_counter() - wall0, 1),
        "clientRssMB": rss_mb(),
    }
    async with sm() as s:
        result["pgCounters"] = await pg_counters(s)
    return result


async def scalar(sm: async_sessionmaker[AsyncSession], sql: str, **params: Any) -> Any:
    async with sm() as s:
        value = await s.scalar(sa.text(sql), params)
        await s.rollback()
    return value


async def ensure_cupid_flags(sm: async_sessionmaker[AsyncSession], ids: list[uuid.UUID]) -> None:
    async with sm() as s:
        await s.execute(
            sa.text("UPDATE profiles SET is_cupid = true WHERE account_id = ANY(:i)"), {"i": ids}
        )
        await s.commit()


# ------------------------------------------------------------------------------ CLI
async def run(args: argparse.Namespace) -> dict[str, Any]:
    settings = load_settings(args.database_url)
    label = check_bench_database(settings)
    sizes_ = [int(x) for x in args.sizes.split(",")]
    print(f"Base de datos de destino: {label}\nTamaños (oportunidades): {sizes_}")
    out: dict[str, Any] = {
        "database": label,
        "hardware": hardware(),
        "startedAt": datetime.now(UTC).isoformat(),
        "stages": [],
    }
    if not args.yes:
        print("Falta --yes: no se ha hecho nada.")
        return out
    async with open_db(settings) as (engine, sm):
        async with sm() as s:
            out["postgres"] = await s.scalar(sa.text("SHOW server_version"))
            await s.rollback()
        for size in sizes_:
            print(f"== {size} oportunidades ==", flush=True)
            res = await stage(settings, engine, sm, size)
            out["stages"].append(res)
            print(
                json.dumps(
                    {
                        k: res[k]
                        for k in (
                            "size",
                            "feed",
                            "decideNew",
                            "decideCreatesMatch",
                            "matchList",
                            "impact",
                            "generationFullPass",
                            "hotCouple",
                            "parallelCouples",
                        )
                        if k in res
                    },
                    indent=1,
                ),
                flush=True,
            )
    return out


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.connections.bench")
    p.add_argument("--sizes", default="1000,10000,100000")
    p.add_argument("--database-url", default=None)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--yes", action="store_true")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = asyncio.run(run(args))
    except GuardError as exc:
        return int(exc.code or 2)
    if args.out:
        args.out.write_text(json.dumps(result, indent=1, default=str))
        print(f"Resultados en {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
