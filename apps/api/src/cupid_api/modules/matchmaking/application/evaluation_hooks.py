"""The ONLY door through which `evaluations` touches matchmaking state (Phase 6, contract §5.2).

`evaluations` depends on `matchmaking.application`; `matchmaking` never imports `evaluations`.
The state it needs to assign (`evaluation_cycle`, `evaluation_open`, `evaluation_priority` of a
pair) lives in `matchmaking_pairs` and is written here. Lock order of the whole module:
exposure rows (sorted), pair rows (sorted), assignment rows. None of these functions commits.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.matchmaking.application.assignment import CUPID_LOCK_NAMESPACE
from cupid_api.modules.matchmaking.application.pairs import (
    OPEN_STATUSES,
    close_with_slots,
    lock_pairs,
)
from cupid_api.modules.matchmaking.domain.exposure import period_start
from cupid_api.modules.matchmaking.infrastructure.models import (
    AssignmentModel,
    ExposureModel,
    PairModel,
)

__all__ = [
    "PAIRS_VIEW",
    "PairInfo",
    "active_pairs_of",
    "complete_assignment",
    "lock_cupid",
    "lock_pairs",
    "open_new_cycle",
    "pair_members",
    "set_pair_evaluation_state",
]


# Read-only view of the three columns `evaluations` may join on (never scores or buckets).
PAIRS_VIEW = sa.table(
    "matchmaking_pairs",
    sa.column("id", sa.Uuid),
    sa.column("account_low", sa.Uuid),  # Phase 14: cohort filter of operator statistics
    sa.column("status", sa.Text),
    sa.column("evaluation_cycle", sa.Integer),
    sa.column("evaluation_open", sa.Boolean),
    sa.column("evaluation_priority", sa.SmallInteger),
    sa.column("recommendation_lock", sa.Text),  # Phase 7: locked pairs open no new cycle
)


async def lock_cupid(session: AsyncSession, cupid_id: uuid.UUID) -> None:
    """The per-Cupid transaction lock of the assignment flow (votes serialise with it)."""
    await session.execute(
        sa.text("SELECT pg_advisory_xact_lock(:ns, hashtext(:c))"),
        {"ns": CUPID_LOCK_NAMESPACE, "c": str(cupid_id)},
    )


@dataclass(frozen=True, slots=True)
class PairInfo:
    """What `evaluations` may know of a pair: ids, status and the evaluation cycle. No scores."""

    id: uuid.UUID
    account_low: uuid.UUID
    account_high: uuid.UUID
    status: str
    cycle: int
    engine_version: str


async def pair_members(
    session: AsyncSession, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, PairInfo]:
    """Pairs by id (missing ids are absent)."""
    wanted = sorted(set(ids))
    if not wanted:
        return {}
    rows = await session.execute(
        sa.select(
            PairModel.id,
            PairModel.account_low,
            PairModel.account_high,
            PairModel.status,
            PairModel.evaluation_cycle,
            PairModel.engine_version,
        ).where(PairModel.id.in_(wanted))
    )
    return {r.id: PairInfo(*r) for r in rows.all()}


async def active_pairs_of(
    session: AsyncSession, account_id: uuid.UUID, *, limit: int = 500
) -> list[PairInfo]:
    """ACTIVE pairs a person belongs to (bounded: a person has at most a few dozen)."""
    rows = await session.execute(
        sa.select(
            PairModel.id,
            PairModel.account_low,
            PairModel.account_high,
            PairModel.status,
            PairModel.evaluation_cycle,
            PairModel.engine_version,
        )
        .where(
            PairModel.status == "active",
            sa.or_(PairModel.account_low == account_id, PairModel.account_high == account_id),
        )
        .order_by(PairModel.id)
        .limit(limit)
    )
    return [PairInfo(*r) for r in rows.all()]


async def complete_assignment(
    session: AsyncSession,
    assignment_id: uuid.UUID,
    pair_id: uuid.UUID,
    now: datetime,
    *,
    period_days: int,
) -> bool:
    """A vote on an OPEN assignment: it becomes `completed` (`close_reason='evaluated'`) and both
    members' exposure counts one more `evaluated`. Plazas are KEPT (the pair has one more
    evaluation in its cycle). An assignment that was never confirmed as viewed counts as viewed
    (the Cupid saw it to vote). Returns False when it was no longer open (expired concurrently).
    Lock order: exposure rows, pair, assignment."""
    pair = (
        await session.execute(
            sa.select(PairModel.account_low, PairModel.account_high).where(PairModel.id == pair_id)
        )
    ).one_or_none()
    if pair is None:
        return False
    members = sorted((pair.account_low, pair.account_high))
    start = period_start(now, period_days)
    for member in members:
        await session.execute(
            pg_insert(ExposureModel)
            .values(account_id=member, period_start=start, assigned=0, viewed=0)
            .on_conflict_do_nothing()
        )
    await session.execute(
        sa.select(ExposureModel.account_id)
        .where(ExposureModel.account_id.in_(members), ExposureModel.period_start == start)
        .order_by(ExposureModel.account_id)
        .with_for_update()
    )
    await lock_pairs(session, [pair_id])
    current = (
        await session.execute(
            sa.select(AssignmentModel.status, AssignmentModel.viewed_at)
            .where(AssignmentModel.id == assignment_id, AssignmentModel.pair_id == pair_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one_or_none()
    if current is None or current.status not in OPEN_STATUSES:
        return False
    await session.execute(
        sa.update(AssignmentModel)
        .where(AssignmentModel.id == assignment_id)
        .values(
            status="completed",
            closed_at=now,
            close_reason="evaluated",
            viewed_at=sa.func.coalesce(AssignmentModel.viewed_at, now),
            delivered_at=sa.func.coalesce(AssignmentModel.delivered_at, now),
        )
        .execution_options(synchronize_session=False)
    )
    seen = 0 if current.viewed_at is not None else 1
    if seen:
        await session.execute(
            sa.update(PairModel)
            .where(PairModel.id == pair_id)
            .values(viewed_count=PairModel.viewed_count + 1)
            .execution_options(synchronize_session=False)
        )
    await session.execute(
        sa.update(ExposureModel)
        .where(ExposureModel.account_id.in_(members), ExposureModel.period_start == start)
        .values(
            evaluated=ExposureModel.evaluated + 1,
            viewed=ExposureModel.viewed + seen,
            last_evaluated_at=now,
            last_viewed_at=now if seen else ExposureModel.last_viewed_at,
        )
        .execution_options(synchronize_session=False)
    )
    return True


async def set_pair_evaluation_state(
    session: AsyncSession,
    pair_id: uuid.UUID,
    cycle: int,
    *,
    open_: bool,
    priority: int,
) -> bool:
    """Whether the pair still asks for evaluations and how urgently (only for its CURRENT cycle).
    Never touches `revision` (that would invalidate delivered assignments)."""
    result = await session.execute(
        sa.update(PairModel)
        .where(PairModel.id == pair_id, PairModel.evaluation_cycle == cycle)
        .values(evaluation_open=open_, evaluation_priority=max(0, min(3, priority)))
        .returning(PairModel.id)
        .execution_options(synchronize_session=False)
    )
    return result.first() is not None


async def open_new_cycle(
    session: AsyncSession,
    pair_id: uuid.UUID,
    new_cycle: int,
    now: datetime,
    *,
    period_days: int,
) -> bool:
    """The pair starts evaluation cycle `new_cycle` (ADR 0018): open assignments of the previous
    cycle are closed (`invalidated`, `new_cycle`; their plazas come back), the per-pair counter
    restarts and the pair asks for evaluations again. False when the pair is not active or is
    not at `new_cycle - 1` any more. Lock order: exposure rows, pair, assignments."""
    open_ids = list(
        (
            await session.scalars(
                sa.select(AssignmentModel.id).where(
                    AssignmentModel.pair_id == pair_id,
                    AssignmentModel.status.in_(OPEN_STATUSES),
                )
            )
        ).all()
    )
    if open_ids:
        await close_with_slots(
            session,
            now=now,
            status="invalidated",
            reason="new_cycle",
            period_days=period_days,
            assignment_ids=open_ids,
        )
    await lock_pairs(session, [pair_id])
    result = await session.execute(
        sa.update(PairModel)
        .where(
            PairModel.id == pair_id,
            PairModel.status == "active",
            PairModel.evaluation_cycle == new_cycle - 1,
        )
        .values(
            evaluation_cycle=new_cycle,
            evaluation_open=True,
            evaluation_priority=0,
            assigned_count=0,
            updated_at=now,
        )
        .returning(PairModel.id)
        .execution_options(synchronize_session=False)
    )
    return result.first() is not None
