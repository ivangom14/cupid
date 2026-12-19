# ruff: noqa: S608, E501  (table names are constants of this module, never user input)
"""Selective cleaning of synthetic connections (Phase 7, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.connections.clean --dataset escenario [--dry-run] [--yes]

Deletes ONLY what belongs to opportunities and matches whose TWO members are accounts marked in
`dev_synthetic_accounts` for the dataset: matches, opportunities (their participations and
evidence cascade), the operations of those accounts and the pair locks (`recommendation_lock`)
of the pairs involved, so the pairs go back to the Cupids. Connections that involve an unmarked
(real) account are never touched, and neither are the votes (use `make evaluations-clean`).

Dry-run by default: it only writes with `--yes` (Makefile: `CONFIRM=yes`). Guards: refuses
staging/production and any database that is not a local `cupid*` one.
"""

import argparse
import asyncio
import sys
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.devtools.matchmaking.common import (
    GuardError,
    check_dataset,
    check_target,
    load_settings,
    open_db,
)

_BOTH_MARKED = (
    "account_low IN (SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d) "
    "AND account_high IN (SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d)"
)
_MARKED = "SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d"


async def count_targets(session: AsyncSession, dataset: str) -> dict[str, int]:
    async def n(sql: str) -> int:
        return int(await session.scalar(sa.text(sql), {"d": dataset}) or 0)

    return {
        "opportunities": await n(
            f"SELECT count(*) FROM connection_opportunities WHERE {_BOTH_MARKED}"
        ),
        "matches": await n(f"SELECT count(*) FROM matches WHERE {_BOTH_MARKED}"),
        "operations": await n(
            f"SELECT count(*) FROM connection_operations WHERE account_id IN ({_MARKED})"
        ),
        "connectionsKeptWithRealAccounts": await n(
            "SELECT count(*) FROM connection_opportunities WHERE NOT (" + _BOTH_MARKED + ") AND ("
            f"account_low IN ({_MARKED}) OR account_high IN ({_MARKED}))"
        ),
    }


async def clean_connections(
    sm: async_sessionmaker[AsyncSession], dataset: str, *, apply: bool
) -> dict[str, Any]:
    async with sm() as session:
        totals: dict[str, Any] = await count_targets(session, dataset)
        await session.rollback()
    if not apply:
        return totals
    async with sm() as session:
        params = {"d": dataset}
        # Locks first (the pairs of the opportunities we are about to delete), then the rows.
        freed = await session.execute(
            sa.text(
                "UPDATE matchmaking_pairs SET recommendation_lock = NULL WHERE id IN ("
                f"SELECT pair_id FROM connection_opportunities WHERE pair_id IS NOT NULL AND {_BOTH_MARKED}) "
                "OR (recommendation_lock IS NOT NULL AND account_low IN (" + _MARKED + ") "
                "AND account_high IN (" + _MARKED + "))"
            ),
            params,
        )
        matches = await session.execute(
            sa.text(f"DELETE FROM matches WHERE {_BOTH_MARKED}"), params
        )
        opps = await session.execute(
            sa.text(f"DELETE FROM connection_opportunities WHERE {_BOTH_MARKED}"), params
        )
        ops = await session.execute(
            sa.text(f"DELETE FROM connection_operations WHERE account_id IN ({_MARKED})"), params
        )
        await session.commit()
    return {
        **totals,
        "deleted": {
            "matches": int(matches.rowcount or 0),  # type: ignore[attr-defined]
            "opportunities": int(opps.rowcount or 0),  # type: ignore[attr-defined]
            "operations": int(ops.rowcount or 0),  # type: ignore[attr-defined]
            "pairLocksReleased": int(freed.rowcount or 0),  # type: ignore[attr-defined]
        },
    }


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    target = check_target(settings)
    dataset = check_dataset(args.dataset)
    print(f"Base de datos de destino: {target}")
    async with open_db(settings) as (_engine, sm):
        if args.dry_run or not args.yes:
            print(
                f"Borraría del dataset {dataset!r}: {await clean_connections(sm, dataset, apply=False)}"
            )
            print(
                "DRY-RUN: no se ha borrado nada."
                if args.dry_run
                else "Falta --yes (CONFIRM=yes): no se ha borrado nada."
            )
            return 0 if args.dry_run else 2
        print(
            f"Borrado del dataset {dataset!r}: {await clean_connections(sm, dataset, apply=True)}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.connections.clean")
    p.add_argument("--dataset", default="escenario")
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
