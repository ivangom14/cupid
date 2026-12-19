"""Operations CLI (`python -m cupid_api.modules.connections.cli`).

Commands: generate, expire, stats, reconcile, purge.
* `generate [--max-batches N]`: one generation pass over the supported pairs.
* `expire`: close the opportunities past their expiry (batches until none is due).
* `stats [--json]`: the funnel (pairs, opportunities, participations, people, days); counts only.
* `reconcile [--fix]`: report (exit 1 on actionable differences) or repair what is safe.
* `purge`: delete operations and events older than their retention.
Uses DATABASE_URL and CONNECTIONS_POLICY_PRESET (settings).
"""

import argparse
import asyncio
import json
import sys
from typing import Any

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.connections.application.expiry import expire_due
from cupid_api.modules.connections.application.generation import run_generation
from cupid_api.modules.connections.application.reconcile import purge, reconcile
from cupid_api.modules.connections.application.stats import collect_stats
from cupid_api.modules.connections.bootstrap import build_context
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.matchmaking.bootstrap import build_context as build_matchmaking


def _print(label: str, payload: dict[str, Any]) -> None:
    sys.stdout.write(f"{label}: {json.dumps(payload, sort_keys=True, default=str)}\n")


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    ctx = build_context(settings, build_matchmaking(settings))
    engine = create_engine(settings)
    sessionmaker = create_sessionmaker(engine)
    try:
        now = ctx.now()
        if args.command == "generate":
            report = await run_generation(sessionmaker, ctx, now, max_batches=args.max_batches)
            _print("generate", {"ran": report.ran, **report.as_counts()})
        elif args.command == "expire":
            total = 0
            while True:
                async with sessionmaker() as session:
                    closed = await expire_due(session, ctx, now)
                    await session.commit()
                total += closed
                if closed < ctx.policy.expiry_batch:
                    break
            _print("expire", {"expired": total})
        elif args.command == "stats":
            async with sessionmaker() as session:
                stats = await collect_stats(session, now)
                await session.rollback()
            if args.json:
                sys.stdout.write(json.dumps(stats, sort_keys=True, indent=2) + "\n")
            else:
                for key, value in stats.items():
                    sys.stdout.write(f"{key}: {json.dumps(value, sort_keys=True)}\n")
        elif args.command == "reconcile":
            result = await reconcile(sessionmaker, ctx, now, fix=args.fix)
            _print("reconcile", result.as_counts())
            for sample in result.samples:
                _print("  difference", sample)
            if not args.fix and not result.clean:
                sys.stdout.write("differences found: run with --fix to correct them\n")
                return 1
        else:
            _print("purge", await purge(sessionmaker, ctx, now))
    finally:
        await engine.dispose()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.connections.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--max-batches", type=int, default=None)
    sub.add_parser("expire")
    stats = sub.add_parser("stats")
    stats.add_argument("--json", action="store_true")
    rec = sub.add_parser("reconcile")
    rec.add_argument("--fix", action="store_true")
    sub.add_parser("purge")
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
