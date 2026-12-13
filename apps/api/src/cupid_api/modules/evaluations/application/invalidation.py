"""Authorised invalidation of votes (ADR 0017 «Invalidación»). Operator only (CLI), audited.

A Cupid can never invalidate or change their own vote and there is no HTTP route for it.
Dry-run by default; with `confirm` the votes become `invalidated` (reason + actor), the affected
cycle aggregates and the pairs' evaluation state are rebuilt in the SAME transaction and one
`evaluation_audit` row records what was done (ids and counts only).
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.evaluations.application.aggregates import recompute_cycle
from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.infrastructure.models import AuditModel, EvaluationModel
from cupid_api.modules.matchmaking.application import evaluation_hooks as hooks

REASONS = ("fraud_confirmed", "technical_error")


@dataclass
class InvalidationReport:
    dry_run: bool
    votes: int = 0
    cycles: list[tuple[uuid.UUID, int]] = field(default_factory=list)
    evaluation_ids: list[uuid.UUID] = field(default_factory=list)


async def invalidate(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: EvaluationsContext,
    *,
    evaluation_id: uuid.UUID | None = None,
    cupid_id: uuid.UUID | None = None,
    reason: str,
    actor: str,
    now: datetime,
    confirm: bool = False,
) -> InvalidationReport:
    """Invalidate one vote (`evaluation_id`) or every VALID vote of a Cupid (`cupid_id`)."""
    if (evaluation_id is None) == (cupid_id is None):
        raise ValueError("give exactly one of evaluation_id or cupid_id")
    if reason not in REASONS:
        raise ValueError(f"reason must be one of {REASONS}")
    if not actor.strip():
        raise ValueError("actor is required")
    report = InvalidationReport(dry_run=not confirm)
    async with sessionmaker() as session:
        target = (
            EvaluationModel.id == evaluation_id
            if evaluation_id is not None
            else EvaluationModel.cupid_account_id == cupid_id
        )
        if cupid_id is not None:
            await hooks.lock_cupid(session, cupid_id)
        rows = (
            await session.execute(
                sa.select(EvaluationModel.id, EvaluationModel.pair_id, EvaluationModel.cycle)
                .where(target, EvaluationModel.status == "valid")
                .order_by(EvaluationModel.id)
            )
        ).all()
        report.votes = len(rows)
        report.evaluation_ids = [r.id for r in rows]
        report.cycles = sorted(
            {(r.pair_id, r.cycle) for r in rows if r.pair_id is not None},
            key=lambda c: (str(c[0]), c[1]),
        )
        if not confirm or not rows:
            await session.rollback()
            return report
        await hooks.lock_pairs(session, [p for p, _ in report.cycles])
        await session.execute(
            sa.update(EvaluationModel)
            .where(EvaluationModel.id.in_(report.evaluation_ids), EvaluationModel.status == "valid")
            .values(
                status="invalidated",
                invalid_reason=reason,
                invalidated_at=now,
                invalidated_by=actor.strip()[:120],
            )
            .execution_options(synchronize_session=False)
        )
        for pair_id, cycle in report.cycles:
            await recompute_cycle(session, ctx, pair_id, cycle, now)
        session.add(
            AuditModel(
                id=uuid.uuid4(),
                at=now,
                actor=actor.strip()[:120],
                action="invalidate",
                detail={
                    "reason": reason,
                    "votes": report.votes,
                    "evaluationIds": [str(i) for i in report.evaluation_ids[:200]],
                    "cupidId": str(cupid_id) if cupid_id else None,
                    "cycles": [[str(p), c] for p, c in report.cycles[:200]],
                },
            )
        )
        await session.commit()
    return report
