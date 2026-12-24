"""Operations CLI (`python -m cupid_api.modules.reputation.cli`).

Commands: process, reprocess, ranking, stats, anomalies, dismiss-anomaly, revoke-badge, purge,
rewards-stats, rewards-revoke, spotlight.
* `process`: one pass (capture, sweep, queue, ranking, reward expiry, «Descubrir Cupidos»).
* `reprocess --cupid ID | --all`: recalculate from the source facts.
* `ranking`: rebuild the ranking now.
* `stats [--json]`: aggregates by level, eligible, open anomalies; no personal data.
* `anomalies` / `dismiss-anomaly --id N --actor TEXT`.
* `revoke-badge --cupid ID --badge B --reason R --actor TEXT [--confirm]`: dry run without it.
* `purge`: retention of ledger, history and old ranking runs.
* `rewards-stats [--json]`: grants per reward and state, running windows, exposure histogram.
* `rewards-revoke --cupid ID --reward R [--occurrence O] --reason X --actor TEXT [--confirm]`:
  dry run without it.
* `spotlight`: rebuild «Descubrir Cupidos» now.
"""

import argparse
import asyncio
import json
import sys
import uuid
from typing import Any

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.matchmaking.infrastructure import models as _mm_models  # noqa: F401
from cupid_api.modules.reputation.application import operator, processing
from cupid_api.modules.reputation.bootstrap import build_context


def _print(label: str, payload: Any) -> None:
    sys.stdout.write(f"{label}: {json.dumps(payload, sort_keys=True, default=str)}\n")


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    ctx = build_context(settings)
    engine = create_engine(settings)
    sm = create_sessionmaker(engine)
    try:
        now = ctx.now()
        if args.command == "process":
            _print("process", await processing.run_once(sm, ctx, now))
        elif args.command == "reprocess":
            done = await operator.reprocess(
                sm, ctx, now, account_id=args.cupid, everyone=args.all, actor=args.actor
            )
            _print("reprocess", {"cupids": done})
        elif args.command == "ranking":
            await processing.refresh_ranking(sm, ctx, now, force=True)
            async with sm() as session:
                stats = await operator.collect_stats(session)
            _print(
                "ranking",
                {"eligible": stats["eligibleLastRun"], "available": stats["rankingAvailable"]},
            )
        elif args.command == "stats":
            async with sm() as session:
                stats = await operator.collect_stats(session)
            if args.json:
                sys.stdout.write(json.dumps(stats, sort_keys=True, indent=2) + "\n")
            else:
                for key, value in stats.items():
                    sys.stdout.write(f"{key}: {json.dumps(value, sort_keys=True)}\n")
        elif args.command == "anomalies":
            async with sm() as session:
                for item in await operator.open_anomalies(session):
                    _print("anomaly", item)
        elif args.command == "dismiss-anomaly":
            done_one = await operator.dismiss_anomaly(sm, ctx, args.id, args.actor, now)
            _print("dismiss-anomaly", {"dismissed": done_one})
            return 0 if done_one else 1
        elif args.command == "revoke-badge":
            found = await operator.revoke_badge(
                sm,
                ctx,
                args.cupid,
                args.badge,
                args.reason,
                args.actor,
                now,
                confirm=args.confirm,
            )
            _print("revoke-badge", {"found": found, "applied": found and args.confirm})
            if found and not args.confirm:
                sys.stdout.write("dry run: run with --confirm to revoke\n")
            return 0 if found else 1
        elif args.command == "rewards-stats":
            async with sm() as session:
                stats = await operator.reward_stats(session, now)
            if args.json:
                sys.stdout.write(json.dumps(stats, sort_keys=True, indent=2) + "\n")
            else:
                for key, value in stats.items():
                    sys.stdout.write(f"{key}: {json.dumps(value, sort_keys=True)}\n")
        elif args.command == "rewards-revoke":
            count = await operator.revoke_reward(
                sm,
                ctx,
                args.cupid,
                args.reward,
                args.occurrence,
                args.reason,
                args.actor,
                now,
                confirm=args.confirm,
            )
            _print("rewards-revoke", {"found": count, "applied": count if args.confirm else 0})
            if count and not args.confirm:
                sys.stdout.write("dry run: run with --confirm to revoke\n")
            return 0 if count else 1
        elif args.command == "spotlight":
            await processing.refresh_spotlight(sm, ctx, now, force=True)
            async with sm() as session:
                stats = await operator.reward_stats(session, now)
            _print("spotlight", {"runs": stats["spotlightRuns"]})
        else:
            _print("purge", await processing.purge(sm, ctx, now))
    except ValueError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    finally:
        await engine.dispose()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.reputation.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("process")
    rep = sub.add_parser("reprocess")
    who = rep.add_mutually_exclusive_group(required=True)
    who.add_argument("--cupid", type=uuid.UUID)
    who.add_argument("--all", action="store_true")
    rep.add_argument("--actor", default="operator")
    sub.add_parser("ranking")
    stats = sub.add_parser("stats")
    stats.add_argument("--json", action="store_true")
    sub.add_parser("anomalies")
    dismiss = sub.add_parser("dismiss-anomaly")
    dismiss.add_argument("--id", type=int, required=True)
    dismiss.add_argument("--actor", required=True)
    revoke = sub.add_parser("revoke-badge")
    revoke.add_argument("--cupid", type=uuid.UUID, required=True)
    revoke.add_argument("--badge", required=True)
    revoke.add_argument("--reason", required=True)
    revoke.add_argument("--actor", required=True)
    revoke.add_argument("--confirm", action="store_true")
    sub.add_parser("purge")
    rstats = sub.add_parser("rewards-stats")
    rstats.add_argument("--json", action="store_true")
    rrevoke = sub.add_parser("rewards-revoke")
    rrevoke.add_argument("--cupid", type=uuid.UUID, required=True)
    rrevoke.add_argument("--reward", required=True)
    rrevoke.add_argument("--occurrence")
    rrevoke.add_argument("--reason", required=True)
    rrevoke.add_argument("--actor", required=True)
    rrevoke.add_argument("--confirm", action="store_true")
    sub.add_parser("spotlight")
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
