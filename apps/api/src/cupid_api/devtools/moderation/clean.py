# ruff: noqa: S608  (table names are constants of this module, never user input)
"""Selective cleaning of synthetic moderation data (Phase 8, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.moderation.clean [--yes]

Deletes ONLY rows flagged `synthetic = true`: their reports, the cases left without any report
(their events, notes and evidence cascade), and the synthetic actions (appeals cascade). Real
rows, the append-only audit log and the restrictions of the safety module are never touched.
Simulation by default: it only writes with `--yes` (Makefile: `CONFIRM=yes`). Guards: refuses
staging/production and any database that is not a local `cupid*` one.
"""

import argparse
import asyncio
import sys
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.devtools.matchmaking.common import GuardError, check_target, load_settings, open_db

_ORPHAN_CASES = (
    "FROM moderation_cases c WHERE c.synthetic AND NOT EXISTS ("
    "SELECT 1 FROM moderation_reports r WHERE r.case_id = c.id AND NOT r.synthetic)"
)


async def count_targets(session: AsyncSession) -> dict[str, int]:
    async def n(sql: str) -> int:
        return int(await session.scalar(sa.text(sql)) or 0)

    return {
        "reports": await n("SELECT count(*) FROM moderation_reports WHERE synthetic"),
        "cases": await n(f"SELECT count(*) {_ORPHAN_CASES}"),
        "actions": await n("SELECT count(*) FROM moderation_actions WHERE synthetic"),
        "realReportsKept": await n("SELECT count(*) FROM moderation_reports WHERE NOT synthetic"),
    }


async def clean_moderation(sm: async_sessionmaker[AsyncSession], *, apply: bool) -> dict[str, Any]:
    async with sm() as session:
        totals: dict[str, Any] = await count_targets(session)
        await session.rollback()
    if not apply:
        return totals
    async with sm() as session:
        reports = await session.execute(sa.text("DELETE FROM moderation_reports WHERE synthetic"))
        cases = await session.execute(
            sa.text(f"DELETE FROM moderation_cases WHERE id IN (SELECT c.id {_ORPHAN_CASES})")
        )
        actions = await session.execute(sa.text("DELETE FROM moderation_actions WHERE synthetic"))
        await session.commit()
    return {
        **totals,
        "deleted": {
            "reports": int(reports.rowcount or 0),  # type: ignore[attr-defined]
            "cases": int(cases.rowcount or 0),  # type: ignore[attr-defined]
            "actions": int(actions.rowcount or 0),  # type: ignore[attr-defined]
        },
    }


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    print(f"Base de datos de destino: {check_target(settings)}")
    async with open_db(settings) as (_engine, sm):
        if not args.yes:
            print(f"Borraría: {await clean_moderation(sm, apply=False)}")
            print("Simulacro: falta --yes (CONFIRM=yes); no se ha borrado nada.")
            return 0
        print(f"Borrado: {await clean_moderation(sm, apply=True)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.moderation.clean")
    p.add_argument("--database-url", default=None)
    p.add_argument("--yes", action="store_true", help="obligatorio para borrar")
    args = p.parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except GuardError as exc:
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
