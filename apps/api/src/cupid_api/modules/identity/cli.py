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
from cupid_api.modules.identity.application import age_support, test_accounts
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


async def _correct_birth_date(args: argparse.Namespace) -> int:
    # The whole app is built so the other modules' change listeners (matching, evaluations) run.
    from cupid_api.main import create_app

    app = create_app(get_settings())
    try:
        async with app.state.sessionmaker() as session:
            try:
                plan = await age_support.correct_birth_date(
                    session,
                    app.state.account_changes,
                    args.account,
                    birth_date_raw=args.date,
                    reason=args.reason,
                    actor=args.actor,
                    unlock_age=args.unlock_age,
                    apply=args.confirm,
                    now=SystemClock().now(),
                )
            except (age_support.CorrectionError, AuthError) as exc:
                await session.rollback()
                detail = exc.detail if isinstance(exc, AuthError) else str(exc)
                sys.stderr.write(f"correct-birth-date: {detail}\n")
                return 1
        mode = "aplicado" if args.confirm else "SIMULACRO (añade --confirm)"
        sys.stdout.write(f"{mode} {args.account}: {plan.describe()}\n")
        return 0
    finally:
        await app.state.engine.dispose()


async def _run(args: argparse.Namespace) -> int:
    if args.command == "correct-birth-date":
        return await _correct_birth_date(args)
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
    cmd = sub.add_parser(
        "correct-birth-date", help="support: correct a birth date / unlock the age declaration"
    )
    cmd.add_argument("--account", type=uuid.UUID, required=True)
    cmd.add_argument("--date", help="YYYY-MM-DD (omit only with --unlock-age)")
    cmd.add_argument(
        "--reason",
        required=True,
        choices=[r.value for r in age_support.CorrectionReason],
    )
    cmd.add_argument("--actor", required=True, help="team member identifier (no emails)")
    cmd.add_argument("--unlock-age", action="store_true", help="clear the under-18 lock")
    cmd.add_argument("--confirm", action="store_true", help="apply (otherwise dry run)")
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
