# ruff: noqa: E501  (dev tool: SQL built from integers and constants)
"""Moderation benchmark (Phase 8, DEVELOPMENT ONLY; database `cupid_bench8`).

    python -m cupid_api.devtools.moderation.bench [--out FILE]

Measures READS over whatever the benchmark database holds (fill it first with `moderation-seed`
over a synthetic dataset; the write path is covered by the tests): admin queue by priority, pending
count, reports of a case and audit tail. Reports p50/p95 of 20 runs. Guards as the other tools.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.devtools.matchmaking.common import GuardError, check_target, load_settings, open_db


async def _time(sm: async_sessionmaker[AsyncSession], sql: str, reps: int = 20) -> dict[str, float]:
    samples: list[float] = []
    for _ in range(reps):
        async with sm() as session:
            t0 = time.perf_counter()
            await session.execute(sa.text(sql))
            samples.append((time.perf_counter() - t0) * 1000)
    samples.sort()
    return {
        "p50_ms": round(statistics.median(samples), 2),
        "p95_ms": round(samples[int(len(samples) * 0.95) - 1], 2),
    }


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    target = check_target(settings)
    if "bench" not in target:
        raise GuardError("el benchmark solo corre en una BD cupid_bench*.")
    print(f"Base de datos de destino: {target}")
    out: dict[str, Any] = {}
    async with open_db(settings) as (_engine, sm):
        existing = 0
        async with sm() as session:
            existing = int(
                await session.scalar(sa.text("SELECT count(*) FROM moderation_cases")) or 0
            )
        out["existingCases"] = existing
        queries = {
            "queue_pending_by_priority": "SELECT id FROM moderation_cases WHERE status IN ('open','in_review','awaiting_info','escalated') ORDER BY priority, created_at, id LIMIT 50",
            "count_pending": "SELECT count(*) FROM moderation_cases WHERE status IN ('open','in_review','awaiting_info','escalated')",
            "reports_of_case": "SELECT id FROM moderation_reports WHERE case_id = (SELECT id FROM moderation_cases LIMIT 1)",
            "audit_tail": "SELECT id FROM moderation_audit_log ORDER BY id DESC LIMIT 50",
        }
        out["timings"] = {name: await _time(sm, sql) for name, sql in queries.items()}
    text = json.dumps(out, indent=2, ensure_ascii=False)
    print(text)
    if args.out:
        await asyncio.to_thread(Path(args.out).write_text, text + "\n", encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.moderation.bench")
    p.add_argument("--database-url", default=None)
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except GuardError as exc:
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
