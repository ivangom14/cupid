"""Operations CLI (`python -m cupid_api.modules.safety.cli`).

Commands: stats, reconcile.
* `stats [--json]`: blocks, restrictions in force and events of the last day; counts only.
* `reconcile [--fix] [--blocks N]`: restrictions past their end are marked `expired` and their
  effects restored (candidate index); with `--fix` the effects of the `N` most recent active
  blocks are re-applied (idempotent: closes whatever should have been closed). Without `--fix` it
  only reports and exits 1 when something is due. Expiry itself never needs this command: it is
  evaluated at read time.
Uses DATABASE_URL (settings). Prints no personal data.
"""

import argparse
import asyncio
import json
import sys
from typing import Any

import sqlalchemy as sa

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.matchmaking.application.safety_hooks import MatchmakingSafetyListener
from cupid_api.modules.matchmaking.bootstrap import build_context as build_matchmaking
from cupid_api.modules.safety.application import locks
from cupid_api.modules.safety.application.context import SafetyContext
from cupid_api.modules.safety.application.restrictions import reconcile_expired
from cupid_api.modules.safety.application.stats import collect_stats
from cupid_api.modules.safety.infrastructure.models import UserBlockModel


def _print(label: str, payload: dict[str, Any]) -> None:
    sys.stdout.write(f"{label}: {json.dumps(payload, sort_keys=True, default=str)}\n")


def build_context() -> SafetyContext:
    """The listeners a running API registers (connections first, then matchmaking), without app."""
    from cupid_api.modules.connections.application.safety_hooks import ConnectionsSafetyListener

    settings = get_settings()
    ctx = SafetyContext(settings=settings)
    ctx.listeners.append(ConnectionsSafetyListener())
    ctx.listeners.append(MatchmakingSafetyListener(build_matchmaking(settings)))
    return ctx


async def _run(args: argparse.Namespace) -> int:
    ctx = build_context()
    engine = create_engine(ctx.settings)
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
                for key, value in stats.items():
                    sys.stdout.write(f"{key}: {json.dumps(value, sort_keys=True)}\n")
            return 0
        async with sessionmaker() as session:
            pending = (await collect_stats(session, now))["restrictions"]["expiredPendingReconcile"]
            await session.rollback()
        if not args.fix:
            _print("reconcile", {"expiredPendingReconcile": pending})
            if pending:
                sys.stdout.write("differences found: run with --fix to correct them\n")
                return 1
            return 0
        expired = 0
        while True:
            async with sessionmaker() as session:
                done = await reconcile_expired(session, ctx, now)
                await session.commit()
            expired += done
            if done == 0:
                break
        reapplied = 0
        async with sessionmaker() as session:
            recent = (
                await session.execute(
                    sa.select(UserBlockModel.blocker_id, UserBlockModel.blocked_id)
                    .where(UserBlockModel.status == "active")
                    .order_by(UserBlockModel.created_at.desc())
                    .limit(args.blocks)
                )
            ).all()
            await session.rollback()
        for blocker, blocked in recent:
            async with sessionmaker() as session:
                await locks.lock_interaction(session, blocker, blocked, shared=False)
                for listener in ctx.listeners:
                    await listener.on_block(session, blocker, blocked, now)
                await session.commit()
            reapplied += 1
        _print("reconcile", {"expired": expired, "blocksReapplied": reapplied})
    finally:
        await engine.dispose()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.safety.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    stats = sub.add_parser("stats")
    stats.add_argument("--json", action="store_true")
    rec = sub.add_parser("reconcile")
    rec.add_argument("--fix", action="store_true")
    rec.add_argument("--blocks", type=int, default=500)
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
