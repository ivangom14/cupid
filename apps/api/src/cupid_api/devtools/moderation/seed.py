# ruff: noqa: E501  (dev tool: long SQL lines, CLI output)
"""Synthetic reports through the REAL service (Phase 8, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.moderation.seed --dataset escenario --yes [--dry-run] [--scenario A,B,C]

Builds on the Phase 7 scenario (open recommendations between accounts marked in
`dev_synthetic_accounts`): each synthetic person files reports about the other through
`moderation.application.reports.create_report` (nothing is inserted by hand, nothing is sanctioned
automatically: a report is not an infraction). Rows carry `synthetic = true`.

Scenarios: A one report (`spam`) · B three reporters of `harassment` (on the iPhone dataset each
has a different subject, so three cases) · C restricted category (`underage`, supervisors only) ·
D `fake_profile` · E the subject of A again in `scam` (same family as `spam`: it JOINS A's case)
and in `harassment` (another family: a separate case).
Operation ids derive from (dataset, reporter, scenario), so repeating is idempotent.
Guards: refuses staging/production and any database that is not a local `cupid*` one.
"""

import argparse
import asyncio
import sys
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.devtools.matchmaking.common import (
    GuardError,
    check_dataset,
    check_target,
    load_settings,
    open_db,
    utcnow,
)
from cupid_api.main import create_app
from cupid_api.modules.moderation.application import reports
from cupid_api.modules.moderation.application.context import ModerationContext
from cupid_api.modules.moderation.domain.errors import ModerationError
from cupid_api.modules.safety.application.ports import TargetRef
from cupid_api.modules.safety.domain.vocabulary import TargetKind

_NS = uuid.UUID("0a8c1b52-6a4e-4d0e-9d3b-5d1f4b9c0e08")
SCENARIOS = ("A", "B", "C", "D", "E")

# scenario -> list of (participant index, kind, category)
_PLAN: dict[str, list[tuple[int, TargetKind, str]]] = {
    "A": [(0, TargetKind.RECOMMENDATION, "spam")],
    "B": [
        (1, TargetKind.RECOMMENDATION, "harassment"),
        (2, TargetKind.RECOMMENDATION, "harassment"),
        (3, TargetKind.RECOMMENDATION, "harassment"),
    ],
    "C": [(4, TargetKind.RECOMMENDATION, "underage")],
    "D": [(5, TargetKind.RECOMMENDATION, "fake_profile")],
    # E reuses participant 0 (the iPhone scenario has 6 participants): the same subject as A, in
    # two more families => two more cases, never merged with A's `spam` case.
    "E": [
        (0, TargetKind.RECOMMENDATION, "scam"),
        (0, TargetKind.RECOMMENDATION, "harassment"),
    ],
}


async def _participants(
    session: AsyncSession, dataset: str
) -> list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]]:
    rows = await session.execute(
        sa.text(
            "SELECT p.id, p.account_id, p.other_account_id FROM connection_participants p "
            "WHERE p.account_id IN (SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d) "
            "AND p.other_account_id IN (SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d) "
            "ORDER BY p.created_at, p.id"
        ),
        {"d": dataset},
    )
    return [(r[0], r[1], r[2]) for r in rows]


async def seed_reports(
    sm: async_sessionmaker[AsyncSession],
    ctx: ModerationContext,
    dataset: str,
    scenarios: list[str],
    *,
    apply: bool,
) -> dict[str, Any]:
    result: dict[str, Any] = {"filed": 0, "alreadyFiled": 0, "skipped": [], "planned": 0}
    async with sm() as session:
        people = await _participants(session, dataset)
        await session.rollback()
    if not people:
        result["skipped"].append(
            "no hay recomendaciones sintéticas: ejecuta `make connections-scenario`"
        )
        return result
    for name in scenarios:
        for index, kind, category in _PLAN[name]:
            result["planned"] += 1
            if index >= len(people):
                result["skipped"].append(f"{name}: faltan participantes (índice {index})")
                continue
            pid, reporter, _other = people[index]
            if not apply:
                continue
            op = uuid.uuid5(_NS, f"{dataset}:{name}:{reporter}:{category}")
            async with sm() as session:
                try:
                    receipt = await reports.create_report(
                        session,
                        ctx,
                        reporter,
                        TargetRef(kind=kind, id=pid),
                        category,
                        "Informe sintético de pruebas.",
                        op,
                        utcnow(),
                        synthetic=True,
                    )
                    await session.commit()
                except ModerationError as exc:
                    await session.rollback()
                    result["skipped"].append(f"{name}: {exc.code}")
                    continue
            result["filed" if receipt.created else "alreadyFiled"] += 1
    return result


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    target = check_target(settings)
    dataset = check_dataset(args.dataset)
    scenarios = [s.strip().upper() for s in args.scenario.split(",") if s.strip()]
    if any(s not in SCENARIOS for s in scenarios):
        raise GuardError(f"--scenario: valores {SCENARIOS}.")
    print(f"Base de datos de destino: {target}")
    apply = args.yes and not args.dry_run
    ctx: ModerationContext = create_app(settings).state.moderation
    async with open_db(settings) as (_engine, sm):
        print(await seed_reports(sm, ctx, dataset, scenarios, apply=apply))
    if not apply:
        print("DRY-RUN / falta --yes: no se ha escrito nada.")
    return 0 if (apply or args.dry_run) else 2


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.moderation.seed")
    p.add_argument("--dataset", default="escenario")
    p.add_argument("--scenario", default=",".join(SCENARIOS))
    p.add_argument("--database-url", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--yes", action="store_true")
    args = p.parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except GuardError as exc:
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
