# ruff: noqa: E501, S608, SIM105, SIM115, S311, UP031  (dev tool: SQL from integers; seeded RNG; long lines)
"""Rendimiento de seguridad y moderación (Fase 8) con PostgreSQL REAL en `cupid_bench8`.

Para cada tamaño N (bloqueos) reconstruye un volumen sintético con SQL (solo BD de pruebas):
  · 2N cuentas (mín. 2000), N bloqueos (12 % levantados; la mitad dentro del enfriamiento de 90 días),
  · restricciones (5 % de las cuentas; mezcla de tipos, caducadas y suspensiones),
  · N/10 casos (mín. 200), 2 denuncias por caso, N/50 medidas y N/10 entradas de auditoría.
y mide, con las FUNCIONES REALES de la aplicación (p50/p95/p99 en ms), la comprobación de bloqueos
(`authorize_pairs`, `blocked_pairs`, `is_blocked`), las restricciones (`safety_of_many`), la
exclusión en SQL de la búsqueda de parejas (`not_blocked` + `restricted_accounts`), el alta y la
retirada de un bloqueo, y las consultas del panel (cola de casos, detalle con auditoría). Además
captura el SQL real de cada operación y ejecuta `EXPLAIN (ANALYZE, BUFFERS)` para localizar
`Seq Scan` sobre tablas grandes. Los benchmarks de feed, decisión, matches, `top_up` y voto se
ejecutan con los de las Fases 7 y 6 (`devtools.connections.bench`, `devtools.evaluations.bench`).

Guardas: solo una BD cuyo nombre contenga `bench`. Uso (desde apps/api):
    DATABASE_URL=postgresql+psycopg://cupid:…@127.0.0.1:5432/cupid_bench8 \
      uv run python ../../infra/e2e/phase8_bench.py --sizes 1000,10000,100000 --out resultados.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import random
import statistics
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.moderation.application import cases
from cupid_api.modules.moderation.application.actor import AdminActor
from cupid_api.modules.moderation.application.context import ModerationContext
from cupid_api.modules.moderation.domain.permissions import ROLE_PERMISSIONS
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from cupid_api.modules.safety.application import blocks
from cupid_api.modules.safety.application.context import SafetyContext
from cupid_api.modules.safety.application.policy import (
    authorize_cupid_members,
    authorize_pairs,
    blocked_pairs,
    is_blocked,
    not_blocked,
    restricted_accounts,
    safety_of_many,
)
from cupid_api.modules.safety.domain.vocabulary import BlockSource, Capability, InteractionContext

BIG = 1000  # a Seq Scan over more rows than this on a non-trivial table is reported


def hardware() -> dict[str, Any]:
    mem = ""
    try:
        mem = (
            next(line for line in open("/proc/meminfo") if line.startswith("MemTotal"))
            .split(":")[1]
            .strip()
        )
    except OSError:
        pass
    cpu = ""
    try:
        cpu = (
            next(line for line in open("/proc/cpuinfo") if line.startswith("model name"))
            .split(":")[1]
            .strip()
        )
    except (OSError, StopIteration):
        pass
    return {
        "nproc": os.cpu_count(),
        "memTotal": mem,
        "cpu": cpu,
        "python": platform.python_version(),
    }


def pct(samples: list[float]) -> dict[str, float]:
    s = sorted(samples)

    def at(q: float) -> float:
        return round(s[min(len(s) - 1, int(len(s) * q))], 2)

    return {"n": len(s), "p50": round(statistics.median(s), 2), "p95": at(0.95), "p99": at(0.99)}


def load(url: str, n_blocks: int) -> dict[str, int]:
    """Rebuild the synthetic volume with set-based SQL (a bench database only)."""
    accounts = max(2 * n_blocks, 2000)
    cases_n = max(200, n_blocks // 10)
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute(
            "TRUNCATE accounts, moderation_audit_log, safety_events RESTART IDENTITY CASCADE"
        )
        cur.execute("DROP TABLE IF EXISTS b8_acc")
        cur.execute(
            "CREATE TABLE b8_acc AS SELECT n, gen_random_uuid() AS id FROM generate_series(1, %s) n",
            (accounts,),
        )
        cur.execute("CREATE UNIQUE INDEX ON b8_acc (n)")
        cur.execute(
            "INSERT INTO accounts (id, email, status, age_status, created_at) SELECT id, 'b8-' || n || '@example.com', 'active', 'declared', now() - interval '10 days' FROM b8_acc"
        )
        # blocks: account n blocks account ((n + k) mod A) + 1 (never itself, one active row per blocker)
        cur.execute(
            "INSERT INTO user_blocks (id, blocker_id, blocked_id, status, source, created_at, lifted_at, policy_version) "
            "SELECT gen_random_uuid(), a.id, b.id, CASE WHEN a.n % 8 = 0 THEN 'lifted' ELSE 'active' END, 'profile', "
            "now() - interval '120 days', CASE WHEN a.n % 8 = 0 THEN (CASE WHEN a.n % 16 = 0 THEN now() - interval '30 days' ELSE now() - interval '100 days' END) END, 'saf-1' "
            f"FROM b8_acc a JOIN b8_acc b ON b.n = ((a.n + 6 * (a.n % 11) + 6) % {accounts}) + 1 WHERE a.n <= {n_blocks} AND a.id <> b.id"
        )
        cur.execute(
            "INSERT INTO account_restrictions (id, account_id, kind, status, starts_at, ends_at, policy_version, created_at) "
            "SELECT gen_random_uuid(), id, (ARRAY['publish','evaluate','discover','contact','suspension'])[1 + n % 5], 'active', "
            "now() - interval '5 days', CASE WHEN n % 3 = 0 THEN now() - interval '1 day' WHEN n % 3 = 1 THEN now() + interval '10 days' END, 'saf-1', now() - interval '5 days' "
            "FROM b8_acc WHERE n % 20 = 0"
        )
        cur.execute(
            "INSERT INTO moderation_cases (id, subject_account_id, subject_kind, category, family, priority, status, restricted, report_count, version, synthetic, created_at, updated_at) "
            "SELECT gen_random_uuid(), a.id, 'account', (ARRAY['harassment','spam','scam','threats','fake_profile'])[1 + a.n % 5], "
            "'fam' || (a.n % 7), a.n % 4, (ARRAY['open','open','in_review','resolved_actioned','closed'])[1 + a.n % 5], a.n % 50 = 0, 2, 1, true, "
            f"now() - (a.n || ' minutes')::interval, now() FROM b8_acc a WHERE a.n <= {cases_n}"
        )
        cur.execute(
            "INSERT INTO moderation_reports (id, reporter_id, reported_account_id, operation_id, target_kind, category, priority, case_id, status, synthetic, created_at) "
            "SELECT gen_random_uuid(), r.id, c.subject_account_id, gen_random_uuid(), 'recommendation', c.category, c.priority, c.id, 'received', true, c.created_at "
            "FROM moderation_cases c JOIN b8_acc r ON r.n = c.priority + 1 + (SELECT count(*) FROM moderation_cases) / 2, generate_series(1, 2) g"
        )
        cur.execute(
            "INSERT INTO moderation_actions (id, case_id, account_id, kind, reason_code, status, applied_by, starts_at, policy_version, version, synthetic, created_at) "
            "SELECT gen_random_uuid(), c.id, c.subject_account_id, 'warning', c.category, 'completed', c.subject_account_id, c.created_at, 'mod-1', 1, true, c.created_at "
            "FROM moderation_cases c WHERE c.priority = 0"
        )
        cur.execute(
            "INSERT INTO moderation_audit_log (occurred_at, operation_id, actor_kind, action, resource_kind, resource_id, case_id, result, prev_hash, entry_hash) "
            "SELECT now() - (n || ' seconds')::interval, gen_random_uuid(), 'system', 'report.created', 'report', n::text, NULL, 'ok', NULL, md5(n::text) "
            "FROM generate_series(1, %s) n",
            (cases_n,),
        )
        cur.execute("ANALYZE")
        conn.commit()
        counts = {}
        for table in (
            "accounts",
            "user_blocks",
            "account_restrictions",
            "moderation_cases",
            "moderation_reports",
            "moderation_actions",
            "moderation_audit_log",
        ):
            cur.execute(f"SELECT count(*) FROM {table}")
            counts[table] = int(cur.fetchone()[0])  # type: ignore[index]
        return counts


class Recorder:
    """Captures the SELECTs of the first execution of an operation, to EXPLAIN them afterwards."""

    def __init__(self, engine: Any) -> None:
        self.captured: list[tuple[str, Any]] = []
        self.on = False
        event.listen(engine.sync_engine, "before_cursor_execute", self._hook)

    def _hook(
        self, _c: Any, _cur: Any, statement: str, parameters: Any, _ctx: Any, _many: bool
    ) -> None:
        if self.on and statement.lstrip().upper().startswith("SELECT"):
            self.captured.append((statement, parameters))


def walk(plan: dict[str, Any], out: list[dict[str, Any]]) -> None:
    out.append(plan)
    for child in plan.get("Plans", []):
        walk(child, out)


async def explain(session: AsyncSession, statement: str, params: Any) -> dict[str, Any]:
    raw = await session.connection()
    res = await raw.exec_driver_sql(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {statement}", params)
    doc = res.scalar_one()
    plan = doc[0]["Plan"] if isinstance(doc, list) else json.loads(doc)[0]["Plan"]
    nodes: list[dict[str, Any]] = []
    walk(plan, nodes)
    seq = [
        {
            "relation": n.get("Relation Name"),
            "rows": int(n.get("Actual Rows", 0)) * int(n.get("Actual Loops", 1)),
        }
        for n in nodes
        if n["Node Type"] == "Seq Scan"
    ]
    return {
        "executionMs": round(float(doc[0].get("Execution Time", 0)), 3),
        "seqScans": seq,
        "bigSeqScans": [s for s in seq if s["rows"] > BIG],
        "indexes": sorted({n["Index Name"] for n in nodes if "Index Name" in n}),
    }


async def timed(
    sm: async_sessionmaker[AsyncSession],
    fn: Any,
    reps: int,
    rec: Recorder,
    plans: dict[str, Any],
    name: str,
    *,
    commit: bool = False,
) -> dict[str, float]:
    samples: list[float] = []
    for i in range(reps):
        async with sm() as session:
            if i == 0:
                rec.captured.clear()
                rec.on = True
            t0 = time.perf_counter()
            await fn(session, i)
            if commit:
                await session.commit()
            samples.append((time.perf_counter() - t0) * 1000)
            rec.on = False
        if i == 0 and rec.captured:
            seen: dict[str, Any] = {}
            async with sm() as session:
                for stmt, params in rec.captured:
                    key = " ".join(stmt.split())[:120]
                    if key in seen:
                        continue
                    try:
                        seen[key] = await explain(session, stmt, params)
                    except Exception as exc:
                        seen[key] = {"error": str(exc)[:120]}
                    await session.rollback()
            plans[name] = seen
    return pct(samples)


async def measure(url: str, n_blocks: int, counts: dict[str, int]) -> dict[str, Any]:
    settings = get_settings()
    engine = create_engine(settings)
    sm = create_sessionmaker(engine)
    rec = Recorder(engine)
    rng = random.Random(7)
    now = datetime.now(UTC)
    accounts = counts["accounts"]
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM b8_acc ORDER BY n")
        ids: list[uuid.UUID] = [r[0] for r in cur.fetchall()]
        cur.execute(
            "SELECT blocker_id, blocked_id FROM user_blocks WHERE status = 'active' LIMIT 5000"
        )
        blocked: list[tuple[uuid.UUID, uuid.UUID]] = [(r[0], r[1]) for r in cur.fetchall()]
        cur.execute(
            "SELECT id FROM moderation_cases WHERE restricted IS FALSE ORDER BY priority, created_at, id LIMIT 2000"
        )
        case_ids: list[uuid.UUID] = [r[0] for r in cur.fetchall()]

    def pairs50() -> list[tuple[uuid.UUID, uuid.UUID]]:
        known = [rng.choice(blocked) for _ in range(12)]
        rest = [(rng.choice(ids), rng.choice(ids)) for _ in range(38)]
        return [*known, *rest]

    supervisor = AdminActor(
        uuid.uuid4(), frozenset({"supervisor"}), ROLE_PERMISSIONS[AdminRole.SUPERVISOR], now
    )
    ctx = ModerationContext(settings=settings, safety=SafetyContext(settings))
    plans: dict[str, Any] = {}
    out: dict[str, Any] = {}

    async def op_authorize(s: AsyncSession, _i: int) -> None:
        await authorize_pairs(s, pairs50(), InteractionContext.RECOMMENDATION, now)

    async def op_decision(s: AsyncSession, _i: int) -> None:
        await authorize_pairs(s, pairs50()[:2], InteractionContext.DECISION, now)

    async def op_blocked(s: AsyncSession, _i: int) -> None:
        await blocked_pairs(s, pairs50(), now, context=InteractionContext.PAIR_GENERATION)

    async def op_is_blocked(s: AsyncSession, _i: int) -> None:
        a, b = rng.choice(blocked)
        await is_blocked(s, a, b, now)

    async def op_safety(s: AsyncSession, _i: int) -> None:
        await safety_of_many(s, [rng.choice(ids) for _ in range(50)], now)

    async def op_cupid(s: AsyncSession, _i: int) -> None:
        await authorize_cupid_members(s, rng.choice(ids), [rng.choice(ids) for _ in range(20)], now)

    async def op_search(s: AsyncSession, _i: int) -> None:
        me = rng.choice(ids)
        acc = sa.table("accounts", sa.column("id", sa.Uuid))
        stmt = (
            sa.select(acc.c.id)
            .where(
                acc.c.id != me,
                not_blocked(
                    sa.literal(me, sa.Uuid),
                    acc.c.id,
                    now,
                    context=InteractionContext.PAIR_GENERATION,
                ),
            )
            .where(acc.c.id.not_in(restricted_accounts(Capability.DISCOVER, now)))
            .limit(200)
        )
        await s.execute(stmt)

    async def op_block(s: AsyncSession, i: int) -> None:
        await blocks.block_account(
            s, SafetyContext(settings), ids[i], ids[accounts - 1 - i], BlockSource.PROFILE, now
        )

    async def op_queue(s: AsyncSession, _i: int) -> None:
        await cases.list_cases(s, supervisor, cases.CaseFilters(), None, 50)

    async def op_queue_filtered(s: AsyncSession, _i: int) -> None:
        await cases.list_cases(
            s,
            supervisor,
            cases.CaseFilters(status="open_queue", priority=0, category="threats"),
            None,
            50,
        )

    async def op_overview(s: AsyncSession, _i: int) -> None:
        await cases.overview(s, supervisor)

    async def op_detail(s: AsyncSession, _i: int) -> None:
        await cases.case_detail(s, ctx, supervisor, rng.choice(case_ids), now)

    for name, fn, reps, commit in (
        ("authorize_pairs (50 pares, recomendación)", op_authorize, 200, False),
        ("authorize_pairs (decisión, 2 pares)", op_decision, 300, False),
        ("blocked_pairs (50 pares, generación con enfriamiento)", op_blocked, 200, False),
        ("is_blocked (1 par)", op_is_blocked, 300, False),
        ("safety_of_many (50 cuentas)", op_safety, 300, False),
        ("authorize_cupid_members (Cupido + 20)", op_cupid, 200, False),
        ("búsqueda: not_blocked + sin DISCOVER (200 candidatas)", op_search, 100, False),
        ("block_account (alta, sin oyentes)", op_block, 100, True),
        ("panel: cola de casos (50, supervisor)", op_queue, 100, False),
        ("panel: cola filtrada (abierta, prioridad 0, categoría)", op_queue_filtered, 100, False),
        ("panel: resumen (overview)", op_overview, 60, False),
        ("panel: detalle de caso (con auditoría y commit)", op_detail, 60, True),
    ):
        out[name] = await timed(sm, fn, reps, rec, plans, name, commit=commit)
        print(f"  {name}: {out[name]}", flush=True)
    await engine.dispose()
    return {"timings": out, "explain": plans}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="1000,10000,100000")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    url = os.environ.get("DATABASE_URL", "")
    if "bench" not in url.rsplit("/", 1)[-1]:
        print("RECHAZADO: DATABASE_URL debe apuntar a una BD cupid_bench*.")
        return 2
    psyurl = url.replace("+psycopg", "")
    result: dict[str, Any] = {
        "hardware": hardware(),
        "database": url.rsplit("/", 1)[-1],
        "sizes": {},
    }
    for n in [int(x) for x in args.sizes.split(",")]:
        print(f"== {n} bloqueos ==", flush=True)
        t0 = time.perf_counter()
        counts = load(psyurl, n)
        print(f"  carga: {time.perf_counter() - t0:.1f} s; filas: {counts}", flush=True)
        measured = asyncio.run(measure(psyurl, n, counts))
        sizes: dict[str, Any] = {}
        with psycopg.connect(psyurl) as conn, conn.cursor() as cur:
            for table in (
                "user_blocks",
                "account_restrictions",
                "moderation_cases",
                "moderation_reports",
                "moderation_actions",
                "moderation_audit_log",
                "accounts",
            ):
                cur.execute("SELECT pg_total_relation_size(%s::regclass) / 1048576.0", (table,))
                sizes[table] = round(float(cur.fetchone()[0]), 1)  # type: ignore[index]
        result["sizes"][str(n)] = {
            "loadSeconds": round(time.perf_counter() - t0, 1),
            "rows": counts,
            "tableMB": sizes,
            **measured,
        }
    text = json.dumps(result, indent=1, ensure_ascii=False, default=str)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    big = {
        n: {
            q: [
                (s["relation"], s["rows"])
                for stmt in v.values()
                if "bigSeqScans" in stmt
                for s in stmt["bigSeqScans"]
            ]
            for q, v in d["explain"].items()
        }
        for n, d in result["sizes"].items()
    }
    print(
        "Seq Scan > %d filas por tamaño:" % BIG,
        json.dumps(
            {n: {q: x for q, x in d.items() if x} for n, d in big.items()}, ensure_ascii=False
        ),
    )
    _ = timedelta
    return 0


if __name__ == "__main__":
    sys.exit(main())
