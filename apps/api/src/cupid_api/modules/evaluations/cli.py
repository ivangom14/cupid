"""Operations CLI (python -m cupid_api.modules.evaluations.cli): stats, reconcile, cycles, ...

* `stats [--json]`: aggregates (votes, cycles, signals); never a person's data.
* `reconcile [--fix]`: rebuild aggregates from the votes and compare; report only without `--fix`.
* `cycles`: one sweep that opens the cycles that are due.
* `invalidate --evaluation ID | --cupid ID --reason fraud_confirmed|technical_error --actor TEXT
  [--confirm]`: dry-run unless `--confirm`; audited.
* `policy`: the active policy, its fingerprint and the history of recorded versions.
Uses DATABASE_URL, EVALUATIONS_POLICY_FILE / EVALUATIONS_POLICY_PRESET and the matchmaking config.
"""

import argparse
import asyncio
import json
import sys
import uuid
from typing import Any

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.evaluations.application.cycles import sweep_cycles
from cupid_api.modules.evaluations.application.invalidation import REASONS, invalidate
from cupid_api.modules.evaluations.application.policy import register_policy
from cupid_api.modules.evaluations.application.queries import collect_stats, policy_history
from cupid_api.modules.evaluations.application.reconcile import reconcile
from cupid_api.modules.evaluations.bootstrap import build_context
from cupid_api.modules.evaluations.domain.policy import policy_fingerprint
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.matchmaking.bootstrap import build_context as build_matchmaking


def _print(label: str, payload: dict[str, Any]) -> None:
    sys.stdout.write(f"{label}: {json.dumps(payload, sort_keys=True, default=str)}\n")


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    matchmaking = build_matchmaking(settings)
    ctx = build_context(settings, matchmaking)
    engine = create_engine(settings)
    sessionmaker = create_sessionmaker(engine)
    try:
        now = ctx.now()
        if args.command == "stats":
            async with sessionmaker() as session:
                stats = await collect_stats(session, now)
                await session.rollback()
            if args.json:
                sys.stdout.write(json.dumps(stats, sort_keys=True, indent=2) + "\n")
            else:
                for key, value in sorted(stats.items()):
                    sys.stdout.write(f"{key}: {json.dumps(value, sort_keys=True)}\n")
        elif args.command == "reconcile":
            report = await reconcile(sessionmaker, ctx, now, fix=args.fix)
            _print("reconcile", report.as_counts())
            for sample in report.samples:
                _print("  difference", sample)
            if not args.fix and not report.clean:
                sys.stdout.write("differences found: run with --fix to correct them\n")
                return 1
        elif args.command == "cycles":
            sweep = await sweep_cycles(sessionmaker, ctx, now)
            _print("cycles", sweep.as_counts())
        elif args.command == "invalidate":
            result = await invalidate(
                sessionmaker,
                ctx,
                evaluation_id=args.evaluation,
                cupid_id=args.cupid,
                reason=args.reason,
                actor=args.actor,
                now=now,
                confirm=args.confirm,
            )
            _print(
                "invalidate" if args.confirm else "invalidate (dry-run: add --confirm to apply)",
                {
                    "votes": result.votes,
                    "cycles": len(result.cycles),
                    "evaluationIds": [str(i) for i in result.evaluation_ids[:20]],
                },
            )
        else:
            sha, body = policy_fingerprint(ctx.policy)
            _print(
                "active policy",
                {"preset": ctx.policy.preset, "sha256": sha, **body},
            )
            if args.register:
                first = await register_policy(sessionmaker, ctx.policy, now)
                _print("registered", {"newVersions": first})
            async with sessionmaker() as session:
                history = await policy_history(session)
                await session.rollback()
            _print("history", history)
    finally:
        await engine.dispose()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.evaluations.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    stats = sub.add_parser("stats")
    stats.add_argument("--json", action="store_true")
    rec = sub.add_parser("reconcile")
    rec.add_argument("--fix", action="store_true")
    sub.add_parser("cycles")
    inv = sub.add_parser("invalidate")
    target = inv.add_mutually_exclusive_group(required=True)
    target.add_argument("--evaluation", type=uuid.UUID)
    target.add_argument("--cupid", type=uuid.UUID)
    inv.add_argument("--reason", choices=REASONS, required=True)
    inv.add_argument("--actor", required=True)
    inv.add_argument("--confirm", action="store_true")
    pol = sub.add_parser("policy")
    pol.add_argument("--register", action="store_true", help="record the active policy now")
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
