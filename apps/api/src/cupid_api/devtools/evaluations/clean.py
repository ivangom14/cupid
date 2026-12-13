# ruff: noqa: S608  (table names are constants of this module, never user input)
"""Selective cleaning of synthetic evaluations (Phase 6, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.evaluations.clean --dataset escenario [--dry-run] [--yes]

Deletes ONLY the votes cast by Cupid accounts marked in `dev_synthetic_accounts` for the dataset,
their daily activity and their anti-abuse signals; then reconciles (`reconcile --fix`) so the pair
aggregates and states follow the votes that remain (votes of unmarked accounts are never touched
and keep counting). Assignments stay `completed` (a Cupid does not get the same pair again in the
cycle); use `matchmaking-scenario-reset` to start the scenario over.

Dry-run by default: it only writes with `--yes` (Makefile: `CONFIRM=yes`). Guards: refuses
staging/production and any database that is not a local `cupid*` one.
"""

import argparse
import asyncio
import sys
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.devtools.matchmaking.common import (
    CHUNK,
    GuardError,
    check_dataset,
    check_target,
    load_settings,
    make_context,
    open_db,
    utcnow,
)
from cupid_api.modules.evaluations.application.reconcile import reconcile
from cupid_api.modules.evaluations.bootstrap import build_context as build_evaluations

_MARKED = "SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d"


async def count_targets(session: AsyncSession, dataset: str) -> dict[str, int]:
    """What belongs to the dataset's synthetic Cupids (and what stays: foreign votes)."""

    async def n(table: str, column: str) -> int:  # constants only, never user input
        stmt = sa.text(f"SELECT count(*) FROM {table} WHERE {column} IN ({_MARKED})")
        return int(await session.scalar(stmt, {"d": dataset}) or 0)

    out = {
        "votes": await n("evaluations", "cupid_account_id"),
        "daily": await n("evaluation_cupid_daily", "cupid_account_id"),
        "signals": await n("evaluation_signals", "cupid_account_id"),
    }
    out["votesOfOthersKept"] = int(
        await session.scalar(
            sa.text(
                f"SELECT count(*) FROM evaluations WHERE cupid_account_id IS NOT NULL "
                f"AND cupid_account_id NOT IN ({_MARKED})"
            ),
            {"d": dataset},
        )
        or 0
    )
    return out


async def clean_evaluations(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    dataset: str,
    *,
    apply: bool,
) -> dict[str, Any]:
    """Count (and, with `apply`, delete) the dataset's synthetic votes; reconcile afterwards."""
    async with sm() as session:
        totals: dict[str, Any] = await count_targets(session, dataset)
        ids: list[uuid.UUID] = [
            r[0] for r in await session.execute(sa.text(_MARKED + " ORDER BY 1"), {"d": dataset})
        ]
        await session.rollback()
    if not apply:
        return totals
    deleted = {"votes": 0, "daily": 0, "signals": 0}
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start : start + CHUNK]
        async with sm() as session:
            # Each DELETE re-checks the mark: an id outside the dataset can never match.
            for key, table in (
                ("signals", "evaluation_signals"),
                ("votes", "evaluations"),
                ("daily", "evaluation_cupid_daily"),
            ):
                result = await session.execute(
                    sa.text(
                        f"DELETE FROM {table} WHERE cupid_account_id = ANY(:ids) "
                        f"AND cupid_account_id IN ({_MARKED})"
                    ),
                    {"ids": chunk, "d": dataset},
                )
                deleted[key] += int(result.rowcount or 0)  # type: ignore[attr-defined]
            await session.commit()
    ev = build_evaluations(settings, make_context(settings))
    report = await reconcile(sm, ev, utcnow(), fix=True)
    return {**totals, "deleted": deleted, "reconcile": report.as_counts()}


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    target = check_target(settings)
    dataset = check_dataset(args.dataset)
    print(f"Base de datos de destino: {target}")
    async with open_db(settings) as (_engine, sm):
        if args.dry_run or not args.yes:
            totals = await clean_evaluations(settings, sm, dataset, apply=False)
            print(f"Borraría del dataset {dataset!r}: {totals}")
            print(
                "DRY-RUN: no se ha borrado nada."
                if args.dry_run
                else "Falta --yes (CONFIRM=yes): no se ha borrado nada."
            )
            return 0 if args.dry_run else 2
        totals = await clean_evaluations(settings, sm, dataset, apply=True)
    print(f"Borrado del dataset {dataset!r}: {totals}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.evaluations.clean")
    p.add_argument("--dataset", required=True)
    p.add_argument("--database-url", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--yes", action="store_true", help="obligatorio para borrar")
    args = p.parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except GuardError as exc:
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
