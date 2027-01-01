"""Operations CLI (`python -m cupid_api.modules.moderation.cli`). Local to the server: it needs
shell access and DATABASE_URL, which is exactly why role grants live here and nowhere in the API.

Commands:
* `grant ACCOUNT_ID ROLE [--note TEXT]` / `revoke ACCOUNT_ID ROLE [--note TEXT]`: roles
  `moderator|supervisor|admin`. Audited as `actor_kind='cli'`. A revocation cuts access on the
  next request. Prints ids and roles only (never e-mails or tokens).
* `list`: roles in force.   * `stats [--days N] [--include-synthetic] [--json]`: aggregates.
* `reconcile`: bookkeeping of measures that ended by time (then run `safety.cli reconcile`).
* `purge`: evidence/notes/descriptions past retention and audit entries past theirs.
* `mfa-enroll --account ID`: new TOTP factor (`pending`) for an account with a role; prints the
  otpauth URI, the secret and the recovery codes ONCE. `mfa-reset --account ID --confirm` deletes
  factor, codes and elevated sessions. `mfa-status [--account ID]` (no secrets).
* `audit-verify`: recompute the SHA-256 chain (exit 1 when it is broken).
"""

import argparse
import asyncio
import json
import sys
import uuid
from typing import Any

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity.application.ports import Clock
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.moderation.application import audit, grants, mfa, retention, stats
from cupid_api.modules.moderation.domain.vocabulary import AdminRole


def _print(label: str, payload: dict[str, Any]) -> None:
    sys.stdout.write(f"{label}: {json.dumps(payload, sort_keys=True, default=str)}\n")


async def _run(args: argparse.Namespace, clock: Clock) -> int:
    settings = get_settings()
    engine = create_engine(settings)
    sessionmaker = create_sessionmaker(engine)
    now = clock.now()
    try:
        async with sessionmaker() as session:
            if args.command in ("grant", "revoke"):
                account_id = uuid.UUID(args.account_id)
                role = AdminRole(args.role)
                if args.command == "grant":
                    try:
                        done = await grants.grant(session, account_id, role, now, note=args.note)
                    except ValueError as exc:
                        sys.stderr.write(f"error: {exc}\n")
                        return 2
                else:
                    done = await grants.revoke(session, account_id, role, now, note=args.note)
                await session.commit()
                _print(
                    args.command, {"account": str(account_id), "role": role.value, "changed": done}
                )
            elif args.command == "list":
                for g in await grants.list_grants(session):
                    _print(
                        "grant",
                        {
                            "account": str(g.account_id),
                            "role": g.role,
                            "since": g.granted_at.isoformat(),
                        },
                    )
                await session.rollback()
            elif args.command == "stats":
                data = await stats.collect(
                    session, now, days=args.days, include_synthetic=args.include_synthetic
                )
                await session.rollback()
                if args.json:
                    sys.stdout.write(json.dumps(data, sort_keys=True, indent=2) + "\n")
                else:
                    for key, value in data.items():
                        sys.stdout.write(f"{key}: {json.dumps(value, sort_keys=True)}\n")
            elif args.command == "mfa-enroll":
                account_id = uuid.UUID(args.account)
                try:
                    enrolment = await mfa.enroll(session, settings, account_id, now)
                except ValueError as exc:
                    sys.stderr.write(f"error: {exc}\n")
                    return 2
                await session.commit()
                # Shown ONCE on stdout (never through logging): store them safely.
                sys.stdout.write(f"otpauth-uri: {enrolment.uri}\n")
                sys.stdout.write(f"secret-base32: {enrolment.secret_base32}\n")
                sys.stdout.write("recovery-codes (one use each):\n")
                for code in enrolment.recovery_codes:
                    sys.stdout.write(f"  {code}\n")
                sys.stdout.write("The factor stays pending until the first code is verified.\n")
            elif args.command == "mfa-reset":
                if not args.confirm:
                    sys.stderr.write("error: mfa-reset needs --confirm\n")
                    return 2
                account_id = uuid.UUID(args.account)
                done = await mfa.reset(session, account_id, now)
                await session.commit()
                _print("mfa-reset", {"account": str(account_id), "changed": done})
            elif args.command == "mfa-status":
                wanted = uuid.UUID(args.account) if args.account else None
                found = await mfa.factors(session, now, wanted)
                await session.commit()
                for f in found:
                    _print(
                        "mfa",
                        {
                            "account": str(f.account_id),
                            "enrolled": True,
                            "active": f.status == "active",
                            "locked": f.locked,
                        },
                    )
                if wanted is not None and not found:
                    _print("mfa", {"account": str(wanted), "enrolled": False})
            elif args.command == "reconcile":
                _print("reconcile", await retention.reconcile(session, now))
                await session.commit()
            elif args.command == "purge":
                result = await retention.purge_evidence(session, now)
                result.update(await retention.purge_audit(session, now))
                await session.commit()
                _print("purge", result)
            else:  # audit-verify
                report = await audit.verify_chain(session)
                await session.rollback()
                _print(
                    "audit-verify",
                    {
                        "entries": report.entries,
                        "ok": report.ok,
                        "firstBadId": report.first_bad_id,
                        "detail": report.detail,
                    },
                )
                return 0 if report.ok else 1
    finally:
        await engine.dispose()
    return 0


def main(argv: list[str] | None = None, clock: Clock | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.moderation.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("grant", "revoke"):
        p = sub.add_parser(name)
        p.add_argument("account_id")
        p.add_argument("role", choices=[r.value for r in AdminRole])
        p.add_argument("--note", default=None, help="short reason (≤ 200 characters)")
    sub.add_parser("list")
    st = sub.add_parser("stats")
    st.add_argument("--days", type=int, default=30)
    st.add_argument("--include-synthetic", action="store_true")
    st.add_argument("--json", action="store_true")
    for name in ("mfa-enroll", "mfa-reset"):
        p = sub.add_parser(name)
        p.add_argument("--account", required=True)
        if name == "mfa-reset":
            p.add_argument("--confirm", action="store_true")
    ms = sub.add_parser("mfa-status")
    ms.add_argument("--account", default=None)
    sub.add_parser("reconcile")
    sub.add_parser("purge")
    sub.add_parser("audit-verify")
    args = parser.parse_args(argv)
    try:
        return asyncio.run(_run(args, clock or SystemClock()))
    except ValueError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
