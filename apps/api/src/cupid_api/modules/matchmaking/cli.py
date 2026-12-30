"""Operations CLI: `python -m cupid_api.modules.matchmaking.cli generate|stats|reconcile|expire`.

* `generate [--max-seeds N]`: one generation pass (index upkeep + pairs). Prints counts only.
* `stats [--json]`: aggregate counters (never a person's data).
* `reconcile`: re-reads every stale/missing candidate from the source of truth until done.
* `expire`: closes assignments past their expiry (and frees their plazas).
* `quips-backfill [--limit N]`: generates the missing quips of pairs with open assignments (S1).
Uses DATABASE_URL and the engine configuration (MATCHMAKING_CONFIG_PATH).
"""

import argparse
import asyncio
import json
import sys
from typing import Any

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.matchmaking.application.assignment import expire_assignments
from cupid_api.modules.matchmaking.application.generation import (
    GenerationReport,
    run_generation,
)
from cupid_api.modules.matchmaking.application.queries import collect_stats
from cupid_api.modules.matchmaking.application.quip_backfill import backfill_quips
from cupid_api.modules.matchmaking.application.quips import quip_stats
from cupid_api.modules.matchmaking.bootstrap import build_context


def _print(label: str, payload: dict[str, Any]) -> None:
    sys.stdout.write(f"{label}: {json.dumps(payload, sort_keys=True)}\n")


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    ctx = build_context(settings)
    engine = create_engine(settings)
    sessionmaker = create_sessionmaker(engine)
    try:
        now = ctx.now()
        if args.command == "generate":
            report = await run_generation(sessionmaker, ctx, now, max_seeds=args.max_seeds)
            _print("generate", {"ran": report.ran, **report.as_counts()})
        elif args.command == "reconcile":
            total = GenerationReport()
            ctx.reconcile.after = None
            while True:
                batch = await run_generation(sessionmaker, ctx, now, max_seeds=0)
                if not batch.ran:
                    break
                total.refreshed += batch.refreshed
                total.removed += batch.removed
                total.errors += batch.errors
                if ctx.reconcile.after is None and batch.refreshed + batch.removed == 0:
                    break
            _print(
                "reconcile",
                {"refreshed": total.refreshed, "removed": total.removed, "errors": total.errors},
            )
        elif args.command == "expire":
            async with sessionmaker() as session:
                count = await expire_assignments(session, ctx, now)
                await session.commit()
            _print("expire", {"expired": count})
        elif args.command == "quips-backfill":
            backfill = await backfill_quips(sessionmaker, ctx, limit=args.limit)
            _print("quips-backfill", backfill.as_counts())
        elif args.command == "quips-stats":
            async with sessionmaker() as session:
                quips = await quip_stats(session)
                await session.rollback()
            sys.stdout.write(json.dumps(quips, sort_keys=True, indent=2) + "\n")
        else:
            async with sessionmaker() as session:
                stats = await collect_stats(session)
                await session.rollback()
            if args.json:
                sys.stdout.write(json.dumps(stats, sort_keys=True, indent=2) + "\n")
            else:
                for key, value in sorted(stats.items()):
                    sys.stdout.write(f"{key}: {value}\n")
    finally:
        await engine.dispose()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.matchmaking.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--max-seeds", type=int, default=None)
    sub.add_parser("reconcile")
    sub.add_parser("expire")
    backfill = sub.add_parser("quips-backfill")  # S1: counts only (never a text or a pair)
    backfill.add_argument("--limit", type=int, default=None)
    sub.add_parser("quips-stats")  # S1: aggregate quip counters (never a text or a pair)
    stats = sub.add_parser("stats")
    stats.add_argument("--json", action="store_true")
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
