# ruff: noqa: E501  (dev tool: long SQL lines, CLI output)
"""Synthetic community evaluations (Phase 6, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.evaluations.seed --dataset escenario --cupids 8 \
        --votes-per-cupid 10 --yes [--dry-run] [--fit-rate 0.6] [--seed 1]

Makes the synthetic Cupid accounts of a dataset (marked in `dev_synthetic_accounts`) VOTE on the
pairs the REAL services hand them: `top_up` creates the assignments and `record_evaluation` stores
the vote, the aggregate, the pair state and the daily activity, exactly as the API does. Nothing
is ever inserted by hand into the aggregates, and unmarked accounts are never touched (the Cupids
come from the dataset's marks, nothing else).

Reproducible: the decision of a Cupid on a pair is a function of `(seed, cupid, pair)` through
SHA-256 (a latent «affinity» of the pair drawn from the seed, plus per-Cupid noise), and the
operation id is a UUIDv5 of `(dataset, seed, cupid, pair)`, so running it again replays instead of
duplicating. The pairs a Cupid receives depend on the engine and on what was assigned before.

Guards: refuses `APP_ENV` staging/production and any database that is not a local `cupid*` one
(the matchmaking tools' `check_target`), always prints the target and needs `--yes` to write.
"""

import argparse
import asyncio
import hashlib
import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.devtools.matchmaking.common import (
    GuardError,
    check_dataset,
    check_target,
    load_settings,
    make_context,
    open_db,
    utcnow,
)
from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.application.record import record_evaluation
from cupid_api.modules.evaluations.bootstrap import build_context as build_evaluations
from cupid_api.modules.evaluations.domain.model import Decision
from cupid_api.modules.matchmaking.application.assignment import top_up
from cupid_api.modules.matchmaking.application.errors import AssignmentError

OP_NAMESPACE = uuid.UUID("5e1f0c2a-7a3b-4d6e-9f10-0c0a11e0e5ed")  # fixed: reproducible op ids


@dataclass(frozen=True)
class EvalPlan:
    dataset: str
    seed: int = 1
    cupids: int = 8  # how many synthetic Cupids vote (0 = all of the dataset)
    votes_per_cupid: int = 10
    fit_rate: float = 0.6  # mean probability of «fit» over the pairs
    concurrency: int = 2
    only_cupids: tuple[uuid.UUID, ...] = ()  # restrict to these (still must be marked)


@dataclass
class EvalResult:
    cupids: int = 0
    votes: int = 0
    fits: int = 0
    no_fits: int = 0
    replays: int = 0
    refused: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "cupids": self.cupids,
            "votes": self.votes,
            "fits": self.fits,
            "noFits": self.no_fits,
            "replays": self.replays,
            "refused": dict(self.refused),
        }


def _unit(*parts: object) -> float:
    """Deterministic number in [0, 1) from the parts (SHA-256; no PRNG state)."""
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def decide_vote(plan: EvalPlan, cupid_id: uuid.UUID, pair_id: uuid.UUID) -> Decision:
    """`fit` with the probability of the pair's latent affinity (mean `fit_rate`), per Cupid noise.

    The latent affinity of a pair is `fit_rate ± 0.35` (uniform), so some pairs are liked by almost
    everybody, others by almost nobody: that is what makes the support state interesting."""
    affinity = min(0.98, max(0.02, plan.fit_rate + (_unit(plan.seed, "pair", pair_id) - 0.5) * 0.7))
    return (
        Decision.FIT if _unit(plan.seed, "vote", cupid_id, pair_id) < affinity else Decision.NO_FIT
    )


def operation_id(plan: EvalPlan, cupid_id: uuid.UUID, pair_id: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(OP_NAMESPACE, f"{plan.dataset}:{plan.seed}:{cupid_id}:{pair_id}")


async def synthetic_cupids(
    session: AsyncSession, dataset: str, limit: int, only: Sequence[uuid.UUID] = ()
) -> list[uuid.UUID]:
    """Cupid-role accounts MARKED as synthetic in `dataset` (stable, pseudo-random order)."""
    rows = await session.execute(
        sa.text(
            "SELECT d.account_id FROM dev_synthetic_accounts d "
            "JOIN profiles p ON p.account_id = d.account_id AND p.is_cupid "
            "WHERE d.dataset = :d AND (cardinality(CAST(:only AS uuid[])) = 0 OR d.account_id = ANY(CAST(:only AS uuid[]))) "
            "ORDER BY md5(d.account_id::text) LIMIT :n"
        ),
        {"d": dataset, "n": limit if limit > 0 else 10**9, "only": list(only)},
    )
    return [r[0] for r in rows.all()]


async def _vote_cupid(
    sm: async_sessionmaker[AsyncSession],
    mm: Any,
    ev: EvaluationsContext,
    plan: EvalPlan,
    cupid_id: uuid.UUID,
    result: EvalResult,
) -> None:
    done = 0
    while done < plan.votes_per_cupid:
        async with sm() as session:
            batch = await top_up(
                sm, session, mm, cupid_id, min(3, plan.votes_per_cupid - done), utcnow()
            )
        if not batch.items:
            return
        for item in batch.items:
            if done >= plan.votes_per_cupid:
                return
            pair_id = item.pair.id
            decision = decide_vote(plan, cupid_id, pair_id)
            try:
                async with sm() as session:
                    receipt = await record_evaluation(
                        session, ev, cupid_id, item.assignment.id, decision,
                        operation_id(plan, cupid_id, pair_id), utcnow(),
                    )  # fmt: skip
            except AssignmentError as exc:  # daily cap, expired, no longer available...
                code = exc.code.value
                result.refused[code] = result.refused.get(code, 0) + 1
                if code == "daily_limit_reached":
                    return
                continue
            done += 1
            if receipt.replayed:
                result.replays += 1
                continue
            result.votes += 1
            if decision is Decision.FIT:
                result.fits += 1
            else:
                result.no_fits += 1


async def seed_evaluations(settings: Settings, plan: EvalPlan, *, log: bool = False) -> EvalResult:
    """Run the plan. The caller already passed the guards (`check_target`)."""
    mm = make_context(settings)
    ev = build_evaluations(settings, mm)
    result = EvalResult()
    async with open_db(settings) as (_engine, sm):
        async with sm() as session:
            cupids = await synthetic_cupids(session, plan.dataset, plan.cupids, plan.only_cupids)
            await session.rollback()
        result.cupids = len(cupids)
        queue: asyncio.Queue[uuid.UUID] = asyncio.Queue()
        for c in cupids:
            queue.put_nowait(c)

        async def worker() -> None:
            while True:
                try:
                    cupid_id = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                await _vote_cupid(sm, mm, ev, plan, cupid_id, result)
                if log:
                    print(f"  Cupido {str(cupid_id)[:8]}…: listo", flush=True)

        await asyncio.gather(*(worker() for _ in range(max(1, plan.concurrency))))
    return result


# ------------------------------------------------------------------------------------- CLI
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="cupid_api.devtools.evaluations.seed",
        description="Evaluaciones sintéticas con los servicios reales (solo desarrollo/pruebas).",
    )
    p.add_argument("--dataset", required=True, help="dataset sintético cuyos Cupidos votan")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--cupids", type=int, default=8, help="Cupidos que votan (0 = todos)")
    p.add_argument("--votes-per-cupid", type=int, default=10)
    p.add_argument("--fit-rate", type=float, default=0.6)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--database-url", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--yes", action="store_true", help="obligatorio para escribir")
    return p.parse_args(argv)


def plan_of(args: argparse.Namespace) -> EvalPlan:
    if not 0.0 <= args.fit_rate <= 1.0 or args.votes_per_cupid < 1 or args.cupids < 0:
        raise GuardError("parámetros fuera de rango (fit-rate 0..1, votes-per-cupid ≥ 1).")
    return EvalPlan(
        dataset=check_dataset(args.dataset),
        seed=args.seed,
        cupids=args.cupids,
        votes_per_cupid=args.votes_per_cupid,
        fit_rate=args.fit_rate,
        concurrency=args.workers,
    )


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    target = check_target(settings)
    plan = plan_of(args)
    print(f"Base de datos de destino: {target}")
    print(
        f"Plan: dataset={plan.dataset!r} seed={plan.seed} cupidos={plan.cupids or 'todos'} "
        f"votos/Cupido={plan.votes_per_cupid} fit-rate={plan.fit_rate}"
    )
    if args.dry_run or not args.yes:
        async with open_db(settings) as (_e, sm), sm() as session:
            cupids = await synthetic_cupids(session, plan.dataset, plan.cupids)
            await session.rollback()
        print(f"  Cupidos sintéticos marcados que votarían: {len(cupids)}")
        print(
            "DRY-RUN: no se ha escrito nada."
            if args.dry_run
            else "Falta --yes: no se ha escrito nada."
        )
        return 0 if args.dry_run else 2
    result = await seed_evaluations(settings, plan, log=True)
    print(f"Hecho: {result.as_dict()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return asyncio.run(_run(parse_args(argv)))
    except GuardError as exc:
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
