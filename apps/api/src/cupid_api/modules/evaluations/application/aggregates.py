"""Pair-cycle aggregates: read, apply, REBUILD (ADR 0017 §6).

`recompute_cycle` is the single way to rebuild an aggregate from the votes (authorised
invalidation, account deletion, reconciliation): it replays the valid votes in `(created_at, id)`
order with the SAME pure function the incremental path uses, so they cannot disagree.
Lock order: pair row, then the cycle row (as the vote path does).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.domain import support
from cupid_api.modules.evaluations.domain.model import (
    CycleAggregate,
    Decision,
    SupportCounts,
    SupportState,
    VoteEvent,
)
from cupid_api.modules.evaluations.domain.policy import SupportPolicy
from cupid_api.modules.evaluations.infrastructure.models import EvaluationModel, PairCycleModel
from cupid_api.modules.matchmaking.application import evaluation_hooks as hooks


def aggregate_of(row: PairCycleModel) -> CycleAggregate:
    return CycleAggregate(
        counts=SupportCounts(row.fits, row.no_fits),
        state=SupportState(row.support_state),
        confidence=row.confidence,
        first_vote_at=row.first_vote_at,
        last_vote_at=row.last_vote_at,
        supported_at=row.supported_at,
        decided_at=row.decided_at,
    )


def write_aggregate(row: PairCycleModel, agg: CycleAggregate) -> None:
    row.fits = agg.counts.fits
    row.no_fits = agg.counts.no_fits
    row.valid_count = agg.counts.n
    row.support_state = agg.state.value
    row.confidence = agg.confidence
    row.first_vote_at = agg.first_vote_at
    row.last_vote_at = agg.last_vote_at
    row.supported_at = agg.supported_at
    row.decided_at = agg.decided_at


def pair_state(agg: CycleAggregate, policy: SupportPolicy) -> tuple[bool, int]:
    """`(evaluation_open, evaluation_priority)` the pair must show to the assignment engine."""
    decision = support.decide(agg.counts, policy)
    return (
        support.collecting_open(decision, policy),
        support.assignment_priority(agg.counts, decision, policy),
    )


async def lock_cycle(
    session: AsyncSession, ctx: EvaluationsContext, pair_id: uuid.UUID, cycle: int, now: datetime
) -> PairCycleModel:
    """The cycle row `FOR UPDATE`, created (open, pending) when it does not exist yet."""
    await session.execute(
        pg_insert(PairCycleModel)
        .values(
            pair_id=pair_id,
            cycle=cycle,
            policy_version=ctx.policy.support.version,
            cycle_policy_version=ctx.policy.cycle.version,
            opened_at=now,
        )
        .on_conflict_do_nothing()
    )
    return (
        await session.execute(
            sa.select(PairCycleModel)
            .where(PairCycleModel.pair_id == pair_id, PairCycleModel.cycle == cycle)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


@dataclass(frozen=True, slots=True)
class CycleDiff:
    pair_id: uuid.UUID
    cycle: int
    before: dict[str, Any]
    after: dict[str, Any]

    @property
    def changed(self) -> bool:
        return self.before != self.after


def _snapshot(row: PairCycleModel) -> dict[str, Any]:
    return {
        "fits": row.fits,
        "noFits": row.no_fits,
        "validCount": row.valid_count,
        "distinctCupids": row.distinct_cupids,
        "state": row.support_state,
        "confidence": row.confidence,
        "firstVoteAt": row.first_vote_at.isoformat() if row.first_vote_at else None,
        "lastVoteAt": row.last_vote_at.isoformat() if row.last_vote_at else None,
        "supportedAt": row.supported_at.isoformat() if row.supported_at else None,
        "decidedAt": row.decided_at.isoformat() if row.decided_at else None,
    }


async def votes_of_cycle(
    session: AsyncSession, pair_id: uuid.UUID, cycle: int
) -> list[tuple[VoteEvent, uuid.UUID | None]]:
    """Every vote of the cycle (valid or not) with the voting Cupid (None = anonymised)."""
    rows = await session.execute(
        sa.select(
            EvaluationModel.id,
            EvaluationModel.created_at,
            EvaluationModel.decision,
            EvaluationModel.status,
            EvaluationModel.cupid_account_id,
        ).where(EvaluationModel.pair_id == pair_id, EvaluationModel.cycle == cycle)
    )
    return [
        (
            VoteEvent(r.id, r.created_at, Decision(r.decision), r.status == "valid"),
            r.cupid_account_id,
        )
        for r in rows.all()
    ]


async def recompute_cycle(
    session: AsyncSession,
    ctx: EvaluationsContext,
    pair_id: uuid.UUID,
    cycle: int,
    now: datetime,
    *,
    apply: bool = True,
) -> CycleDiff | None:
    """Rebuild one cycle's aggregate from its valid votes. With `apply=False` only reports.

    Open cycles are judged with the ACTIVE policy (and take its versions); closed ones keep the
    state they were closed with (only the counters are rebuilt). When it is the pair's current
    cycle the pair's `evaluation_open`/`priority` are refreshed too. None when the pair or the
    cycle row no longer exists."""
    pairs = await hooks.pair_members(session, [pair_id])
    pair = pairs.get(pair_id)
    if pair is None:
        return None
    if apply:
        await hooks.lock_pairs(session, [pair_id])
    row = (
        await lock_cycle(session, ctx, pair_id, cycle, now)
        if apply
        else await _read_cycle(session, pair_id, cycle)
    )
    if row is None:
        return None
    votes = await votes_of_cycle(session, pair_id, cycle)
    before = _snapshot(row)
    events = [v for v, _ in votes]
    rebuilt = support.replay(events, ctx.policy.support)
    distinct = len({c for v, c in votes if v.valid and c is not None})
    after = dict(before)
    if row.status == "open":
        after.update(
            {
                "fits": rebuilt.counts.fits,
                "noFits": rebuilt.counts.no_fits,
                "validCount": rebuilt.counts.n,
                "distinctCupids": distinct,
                "state": rebuilt.state.value,
                "confidence": rebuilt.confidence,
                "firstVoteAt": rebuilt.first_vote_at.isoformat() if rebuilt.first_vote_at else None,
                "lastVoteAt": rebuilt.last_vote_at.isoformat() if rebuilt.last_vote_at else None,
                "supportedAt": rebuilt.supported_at.isoformat() if rebuilt.supported_at else None,
                "decidedAt": rebuilt.decided_at.isoformat() if rebuilt.decided_at else None,
            }
        )
    else:
        after.update(
            {
                "fits": rebuilt.counts.fits,
                "noFits": rebuilt.counts.no_fits,
                "validCount": rebuilt.counts.n,
                "distinctCupids": distinct,
            }
        )
    diff = CycleDiff(pair_id, cycle, before, after)
    if not apply:
        return diff
    if diff.changed:
        if row.status == "open":
            write_aggregate(row, rebuilt)
            row.policy_version = ctx.policy.support.version
            row.cycle_policy_version = ctx.policy.cycle.version
        else:
            row.fits, row.no_fits = rebuilt.counts.fits, rebuilt.counts.no_fits
            row.valid_count = rebuilt.counts.n
        row.distinct_cupids = distinct
    if cycle == pair.cycle and row.status == "open":
        open_, priority = pair_state(rebuilt, ctx.policy.support)
        await hooks.set_pair_evaluation_state(
            session, pair_id, cycle, open_=open_, priority=priority
        )
    await session.flush()
    return diff


async def _read_cycle(
    session: AsyncSession, pair_id: uuid.UUID, cycle: int
) -> PairCycleModel | None:
    return (
        await session.execute(
            sa.select(PairCycleModel)
            .where(PairCycleModel.pair_id == pair_id, PairCycleModel.cycle == cycle)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
