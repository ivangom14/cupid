"""Operations CLI (`python -m cupid_api.modules.notifications.cli`).

* `process`: one pass (capture, processing, send, receipts, chores).
* `stats [--json]`: events and deliveries by status, active devices; no personal data.
* `failures [--hours 24]`: error codes and counts.
* `retry --events|--deliveries [--confirm]`: requeue `failed` work (dry run without `--confirm`);
  never resends what was `sent` or `accepted`.
* `purge`: retention.
"""

import argparse
import asyncio
import json
import sys
from typing import Any

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.matchmaking.infrastructure import models as _mm_models  # noqa: F401
from cupid_api.modules.notifications.application import maintenance, operator, runner
from cupid_api.modules.notifications.bootstrap import build_context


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
            _print("process", await runner.run_once(sm, ctx, now))
        elif args.command == "stats":
            async with sm() as session:
                stats = {
                    "provider": ctx.provider.name if ctx.provider else "disabled",
                    "events": await operator.events_by_status(session),
                    "deliveries": await operator.deliveries_by_status(session),
                    "activeDevices": await operator.active_devices(session),
                    "oldestPendingSeconds": await operator.oldest_pending_seconds(session, now),
                }
            if args.json:
                sys.stdout.write(json.dumps(stats, sort_keys=True, indent=2) + "\n")
            else:
                for key, value in stats.items():
                    sys.stdout.write(f"{key}: {json.dumps(value, sort_keys=True)}\n")
        elif args.command == "failures":
            async with sm() as session:
                _print("deliveries", await operator.failures(session, now, args.hours))
                _print("events", {"failed": await operator.failed_events(session)})
        elif args.command == "retry":
            async with sm() as session:
                action = operator.retry_events if args.events else operator.retry_deliveries
                count = await action(session, now, confirm=args.confirm)
                await session.commit()
            _print("retry", {"found": count, "requeued": count if args.confirm else 0})
            if count and not args.confirm:
                sys.stdout.write("dry run: run with --confirm to requeue\n")
        else:
            _print("purge", await maintenance.purge(sm, ctx, now))
    finally:
        await engine.dispose()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.notifications.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("process")
    stats = sub.add_parser("stats")
    stats.add_argument("--json", action="store_true")
    fail = sub.add_parser("failures")
    fail.add_argument("--hours", type=int, default=24)
    retry = sub.add_parser("retry")
    what = retry.add_mutually_exclusive_group(required=True)
    what.add_argument("--events", action="store_true")
    what.add_argument("--deliveries", action="store_true")
    retry.add_argument("--confirm", action="store_true")
    sub.add_parser("purge")
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
