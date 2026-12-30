"""Operations CLI: `python -m cupid_api.modules.identity.cli disable|enable <account_id> | purge`
and the controlled test accounts (Phase 14, ADR 0032): `test-account <email>…`,
`test-account-password <email>…`, `test-accounts`.

Uses the configured DATABASE_URL. Prints only ids and counts (never emails), except for the
controlled test addresses (`*full@example.com`, reserved domain: never a real person's data).
"""

import argparse
import asyncio
import sys
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity import maintenance
from cupid_api.modules.identity.application import test_accounts
from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.identity.infrastructure.hasher import Argon2PasswordHasher


async def _test_accounts(args: argparse.Namespace, session: AsyncSession) -> int:
    settings = get_settings()
    now = SystemClock().now()
    hasher = Argon2PasswordHasher(
        time_cost=settings.password_hash_time_cost,
        memory_cost_kib=settings.password_hash_memory_cost_kib,
        parallelism=settings.password_hash_parallelism,
    )
    if args.command == "test-accounts":
        rows = await test_accounts.list_test_accounts(session)
        for r in rows:
            sys.stdout.write(
                f"{r.email or '(eliminada)'}\t{r.status}\t"
                f"{'verificada' if r.verified else 'sin verificar'}\t"
                f"{'con contraseña' if r.has_password else 'sin contraseña'}\t{r.account_id}\n"
            )
        sys.stdout.write(f"{len(rows)} cuentas de prueba controladas\n")
        return 0
    failures = 0
    for email in args.emails:
        try:
            if args.command == "test-account":
                account_id, created = await test_accounts.ensure_test_account(
                    session, settings, hasher, email, now
                )
                verb = "creada" if created else "actualizada"
            else:
                account_id = await test_accounts.reset_test_account_password(
                    session, settings, hasher, email, now
                )
                verb = "contraseña restablecida"
        except (test_accounts.TestAccountError, AuthError) as exc:
            await session.rollback()
            failures += 1
            sys.stderr.write(f"{email}: {exc}\n")
            continue
        sys.stdout.write(f"{email}: {verb} ({account_id})\n")
    return 1 if failures else 0


async def _run(args: argparse.Namespace) -> int:
    engine = create_engine(get_settings())
    sessionmaker = create_sessionmaker(engine)
    now = SystemClock().now()
    try:
        async with sessionmaker() as session:
            if args.command in ("test-account", "test-account-password", "test-accounts"):
                return await _test_accounts(args, session)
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
    for name, text in (
        ("test-account", "create or adopt controlled test accounts (*full@example.com)"),
        ("test-account-password", "reset the password of controlled test accounts"),
    ):
        cmd = sub.add_parser(name, help=text)
        cmd.add_argument("emails", nargs="+")
    sub.add_parser("test-accounts", help="list the controlled test accounts")
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
