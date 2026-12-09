"""Operations CLI: `python -m cupid_api.modules.identity.cli disable|enable <account_id> | purge`.

Uses the configured DATABASE_URL. Prints only ids and counts (never emails).
"""

import argparse
import asyncio
import sys
import uuid

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity import maintenance
from cupid_api.modules.identity.infrastructure.clock import SystemClock


async def _run(args: argparse.Namespace) -> int:
    engine = create_engine(get_settings())
    sessionmaker = create_sessionmaker(engine)
    now = SystemClock().now()
    try:
        async with sessionmaker() as session:
            if args.command == "purge":
                counts = await maintenance.purge(session, now)
                sys.stdout.write(
                    "purged: " + ", ".join(f"{k}={v}" for k, v in counts.items()) + "\n"
                )
                return 0
            action = (
                maintenance.disable_account
                if args.command == "disable"
                else maintenance.enable_account
            )
            ok = await action(session, args.account_id, now)
            sys.stdout.write(
                f"{args.command} {args.account_id}: {'ok' if ok else 'nothing to do'}\n"
            )
            return 0 if ok else 1
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.identity.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("disable", "enable"):
        cmd = sub.add_parser(name, help=f"{name} an account (disable also revokes its sessions)")
        cmd.add_argument("account_id", type=uuid.UUID)
    sub.add_parser("purge", help="delete expired challenges/nonces/tokens, stale data")
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
