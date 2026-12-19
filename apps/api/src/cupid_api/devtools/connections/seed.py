# ruff: noqa: E501  (dev tool: long SQL lines, CLI output)
"""Synthetic recommendations and decisions through the REAL services (Phase 7, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.connections.seed --dataset escenario --yes [--dry-run]
        [--target Lucía:Hugo --target Nuria:Diego ...] [--pre-accept Lucía] [--pre-decline Nuria]

Three steps, each one a real production path (nothing is ever inserted by hand: no match, no
opportunity, no participation, no evidence):

1. **Support**: the synthetic Cupid accounts of the dataset vote «¡Flechazo!» on every `--target`
   pair through `top_up` + `record_evaluation` until the pair reaches `supported`.
2. **Opportunity**: `connections.application.generation.generate_for_account` (the lazy path the
   app uses when «Para ti» opens) creates the bilateral opportunity of each backed pair.
3. **Decisions** (optional): `--pre-accept` / `--pre-decline` make a synthetic person decide
   through `connections.application.decisions.decide`, so that the human tester (logged in as the
   other person) is the one who completes — or refuses — the mutual acceptance.

Only accounts marked in `dev_synthetic_accounts` are touched. Guards: refuses APP_ENV
staging/production and any database that is not a local `cupid*` one; needs `--yes` to write.
Reproducible: votes and operation ids derive from `(dataset, seed, cupid, pair)`.
"""

import argparse
import asyncio
import sys
import uuid
from dataclasses import dataclass, field
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.devtools.evaluations.seed import EvalPlan, operation_id
from cupid_api.devtools.matchmaking.common import (
    GuardError,
    check_dataset,
    check_target,
    load_settings,
    make_context,
    open_db,
    utcnow,
)
from cupid_api.modules.connections.application import decisions
from cupid_api.modules.connections.application.generation import generate_for_account
from cupid_api.modules.connections.bootstrap import build_context as build_connections
from cupid_api.modules.connections.domain.rules import Decision as ConnectionDecision
from cupid_api.modules.evaluations.application.record import record_evaluation
from cupid_api.modules.evaluations.bootstrap import build_context as build_evaluations
from cupid_api.modules.evaluations.domain.model import Decision
from cupid_api.modules.matchmaking.application.assignment import top_up
from cupid_api.modules.matchmaking.application.errors import AssignmentError

DEFAULT_TARGETS = (("Lucía", "Hugo"), ("Nuria", "Diego"), ("Sara", "Marcos"))
MAX_ROUNDS = 60  # `top_up` calls per Cupid while looking for a target pair


@dataclass
class ConnSeedResult:
    backed: dict[str, str] = field(default_factory=dict)
    opportunities: int = 0
    decisions: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "backedPairs": self.backed,
            "opportunitiesCreated": self.opportunities,
            "decisions": self.decisions,
            "notes": self.notes,
        }


def parse_targets(raw: list[str]) -> tuple[tuple[str, str], ...]:
    if not raw:
        return DEFAULT_TARGETS
    out = []
    for item in raw:
        a, _, b = item.partition(":")
        if not a or not b:
            raise GuardError(f"--target debe ser «Nombre:Nombre», no {item!r}.")
        out.append((a, b))
    return tuple(out)


async def _marked_ids_by_name(session: AsyncSession, dataset: str) -> dict[str, uuid.UUID]:
    rows = await session.execute(
        sa.text(
            "SELECT p.first_name, p.account_id FROM profiles p JOIN dev_synthetic_accounts d "
            "ON d.account_id = p.account_id WHERE d.dataset = :d ORDER BY 1"
        ),
        {"d": dataset},
    )
    return {r[0]: r[1] for r in rows.all()}


async def _pair_of(session: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> Any:
    low, high = sorted((a, b))
    return (
        await session.execute(
            sa.text(
                "SELECT mp.id, mp.status, mp.evaluation_cycle, mp.recommendation_lock, "
                "coalesce(c.support_state, 'pending') AS support FROM matchmaking_pairs mp "
                "LEFT JOIN evaluation_pair_cycles c ON c.pair_id = mp.id AND c.cycle = mp.evaluation_cycle "
                "WHERE mp.account_low = :l AND mp.account_high = :h"
            ),
            {"l": low, "h": high},
        )
    ).first()


async def back_pairs(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    dataset: str,
    targets: tuple[tuple[str, str], ...],
    seed: int,
    result: ConnSeedResult,
) -> None:
    """The dataset's synthetic Cupids vote `fit` on each target pair until it is `supported`."""
    mm = make_context(settings)
    ev = build_evaluations(settings, mm)
    plan = EvalPlan(dataset, seed)
    async with sm() as session:
        names = await _marked_ids_by_name(session, dataset)
        cupids = [
            r[0]
            for r in await session.execute(
                sa.text(
                    "SELECT d.account_id FROM dev_synthetic_accounts d JOIN profiles p ON p.account_id = d.account_id "
                    "AND p.is_cupid WHERE d.dataset = :d AND p.first_name LIKE 'Cupido%' ORDER BY p.first_name"
                ),
                {"d": dataset},
            )
        ]
        await session.rollback()
    if len(cupids) < 5:
        result.notes.append(
            f"Hay {len(cupids)} Cupidos «CupidoN» sintéticos; el respaldo exige 5 votos válidos "
            "(make connections-scenario crea los necesarios)."
        )
    wanted: dict[uuid.UUID, tuple[str, str]] = {}
    for a, b in targets:
        if a not in names or b not in names:
            result.notes.append(f"{a} o {b} no existe en el dataset {dataset!r}.")
            continue
        async with sm() as session:
            row = await _pair_of(session, names[a], names[b])
            await session.rollback()
        if row is None or row.status != "active":
            result.notes.append(f"{a}-{b}: no hay una pareja activa (no son compatibles).")
            continue
        wanted[row.id] = (a, b)
    for cupid_id in cupids:
        for _round in range(MAX_ROUNDS):
            async with sm() as session:
                pending = {
                    pid
                    for pid in wanted
                    if (await _support(session, pid)) not in ("supported", "not_supported")
                }
                await session.rollback()
            if not pending:
                break
            async with sm() as session:
                got = await top_up(sm, session, mm, cupid_id, 3, utcnow())
            if not got.items:
                break
            for item in got.items:
                pair_id = item.pair.id
                decision = Decision.FIT if pair_id in wanted else Decision.NO_FIT
                try:
                    async with sm() as session:
                        await record_evaluation(
                            session, ev, cupid_id, item.assignment.id, decision,
                            operation_id(plan, cupid_id, pair_id), utcnow(),
                        )  # fmt: skip
                except AssignmentError as exc:
                    result.notes.append(f"voto rechazado: {exc.code.value}")
    async with sm() as session:
        for pair_id, (a, b) in wanted.items():
            result.backed[f"{a}-{b}"] = await _support(session, pair_id)
        await session.rollback()


async def _support(session: AsyncSession, pair_id: uuid.UUID) -> str:
    state = await session.scalar(
        sa.text(
            "SELECT coalesce(c.support_state, 'pending') FROM matchmaking_pairs mp "
            "LEFT JOIN evaluation_pair_cycles c ON c.pair_id = mp.id AND c.cycle = mp.evaluation_cycle "
            "WHERE mp.id = :p"
        ),
        {"p": pair_id},
    )
    return str(state or "pending")


async def open_opportunities(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    dataset: str,
    result: ConnSeedResult,
) -> None:
    """The lazy generation path for every synthetic seeker (never an opportunity by hand)."""
    ctx = build_connections(settings, make_context(settings))
    async with sm() as session:
        seekers = [
            r[0]
            for r in await session.execute(
                sa.text(
                    "SELECT d.account_id FROM dev_synthetic_accounts d JOIN profiles p ON p.account_id = d.account_id "
                    "WHERE d.dataset = :d AND p.is_seeking ORDER BY p.first_name"
                ),
                {"d": dataset},
            )
        ]
        await session.rollback()
    for account_id in seekers:
        async with sm() as session:
            result.opportunities += await generate_for_account(session, ctx, account_id, utcnow())


async def decide_as(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    dataset: str,
    who: str,
    decision: ConnectionDecision,
    result: ConnSeedResult,
) -> None:
    """A synthetic person decides on their open recommendation(s) through `decisions.decide`."""
    ctx = build_connections(settings, make_context(settings))
    async with sm() as session:
        names = await _marked_ids_by_name(session, dataset)
        if who not in names:
            result.notes.append(f"{who} no existe en el dataset.")
            return
        rows = (
            await session.execute(
                sa.text(
                    "SELECT cp.id FROM connection_participants cp JOIN connection_opportunities o ON o.id = cp.opportunity_id "
                    "WHERE cp.account_id = :a AND o.status = 'open' AND cp.state = 'pending' ORDER BY cp.created_at"
                ),
                {"a": names[who]},
            )
        ).all()
        await session.rollback()
    if not rows:
        result.notes.append(f"{who} no tiene recomendaciones pendientes.")
    for (rec_id,) in rows:
        op = uuid.uuid5(uuid.NAMESPACE_URL, f"cupii-dev:{dataset}:{who}:{decision.value}:{rec_id}")
        async with sm() as session:
            receipt = await decisions.decide(
                session, ctx, names[who], rec_id, decision, op, utcnow()
            )
        result.decisions[f"{who}:{str(rec_id)[:8]}"] = (
            f"{receipt.state}{' (replay)' if receipt.replayed else ''}"
        )


async def seed_connections(
    settings: Settings,
    dataset: str,
    targets: tuple[tuple[str, str], ...],
    *,
    seed: int = 1,
    pre_accept: tuple[str, ...] = (),
    pre_decline: tuple[str, ...] = (),
) -> ConnSeedResult:
    result = ConnSeedResult()
    async with open_db(settings) as (_engine, sm):
        await back_pairs(settings, sm, dataset, targets, seed, result)
        await open_opportunities(settings, sm, dataset, result)
        for who in pre_accept:
            await decide_as(settings, sm, dataset, who, ConnectionDecision.INTERESTED, result)
        for who in pre_decline:
            await decide_as(settings, sm, dataset, who, ConnectionDecision.DECLINED, result)
    return result


# ------------------------------------------------------------------------------------- CLI
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="cupid_api.devtools.connections.seed",
        description="Recomendaciones sintéticas con los servicios reales (solo desarrollo).",
    )
    p.add_argument("--dataset", default="escenario")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--target", action="append", default=[], help="«Nombre:Nombre» (repetible)")
    p.add_argument("--pre-accept", action="append", default=[], help="persona sintética que acepta")
    p.add_argument("--pre-decline", action="append", default=[], help="persona que descarta")
    p.add_argument("--database-url", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--yes", action="store_true", help="obligatorio para escribir")
    return p.parse_args(argv)


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    print(f"Base de datos de destino: {check_target(settings)}")
    dataset = check_dataset(args.dataset)
    targets = parse_targets(args.target)
    print(f"Plan: dataset={dataset!r} parejas={['-'.join(t) for t in targets]} ")
    print(f"      acepta={args.pre_accept or '-'} descarta={args.pre_decline or '-'}")
    if args.dry_run or not args.yes:
        print(
            "DRY-RUN: no se ha escrito nada."
            if args.dry_run
            else "Falta --yes: no se ha escrito nada."
        )
        return 0 if args.dry_run else 2
    result = await seed_connections(
        settings,
        dataset,
        targets,
        seed=args.seed,
        pre_accept=tuple(args.pre_accept),
        pre_decline=tuple(args.pre_decline),
    )
    print(f"Hecho: {result.as_dict()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return asyncio.run(_run(parse_args(argv)))
    except GuardError as exc:
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
