"""Shared pair/assignment bookkeeping (sync, generation and assignment all use it).

Lock order (prevents deadlocks between the hub listeners, the generator and the assignment flow):
candidate rows first, always sorted by `account_id`; then pair rows sorted by `id`. Counters of
`matchmaking_candidates.active_pair_count` are RECOUNTED from `matchmaking_pairs`, never
incremented, so they cannot drift.
"""

import uuid
from collections.abc import Collection, Mapping
from datetime import date, datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.matchmaking.domain.exposure import period_start
from cupid_api.modules.matchmaking.infrastructure.models import (
    AssignmentModel,
    CandidateModel,
    ExposureModel,
    PairModel,
)

OPEN_STATUSES = ("assigned", "viewed")


async def lock_candidates(
    session: AsyncSession, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, CandidateModel]:
    """`SELECT ... FOR UPDATE` of the existing candidate rows, sorted by id (lock order)."""
    wanted = sorted(set(ids))
    if not wanted:
        return {}
    rows = await session.scalars(
        sa.select(CandidateModel)
        .where(CandidateModel.account_id.in_(wanted))
        .order_by(CandidateModel.account_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return {r.account_id: r for r in rows.all()}


async def lock_pairs(session: AsyncSession, ids: Collection[uuid.UUID]) -> list[PairModel]:
    wanted = sorted(set(ids))
    if not wanted:
        return []
    rows = await session.scalars(
        sa.select(PairModel)
        .where(PairModel.id.in_(wanted))
        .order_by(PairModel.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return list(rows.all())


async def recount_active(session: AsyncSession, ids: Collection[uuid.UUID]) -> None:
    """Recompute `active_pair_count` of the given people from the pairs table."""
    wanted = sorted(set(ids))
    if not wanted:
        return
    await session.execute(
        sa.text(
            "UPDATE matchmaking_candidates c SET active_pair_count = ("
            " SELECT count(*) FROM matchmaking_pairs p WHERE p.status = 'active'"
            " AND (p.account_low = c.account_id OR p.account_high = c.account_id))"
            " WHERE c.account_id = ANY(:ids)"
        ).bindparams(sa.bindparam("ids", value=wanted, type_=sa.ARRAY(sa.Uuid))),
    )


async def close_open_assignments(
    session: AsyncSession,
    *,
    pair_ids: Collection[uuid.UUID] | None = None,
    cupid_id: uuid.UUID | None = None,
    status: str,
    reason: str,
    now: datetime,
) -> int:
    """Open assignments of the given pairs and/or Cupid -> `status` (expired, invalidated,
    withdrawn...). Does NOT return plazas: callers that must use `return_slots`."""
    stmt = (
        sa.update(AssignmentModel)
        .where(AssignmentModel.status.in_(OPEN_STATUSES))
        .values(status=status, closed_at=now, close_reason=reason)
    )
    if pair_ids is not None:
        stmt = stmt.where(AssignmentModel.pair_id.in_(sorted(pair_ids)))
    if cupid_id is not None:
        stmt = stmt.where(AssignmentModel.cupid_account_id == cupid_id)
    return int(getattr(await session.execute(stmt), "rowcount", 0) or 0)


async def invalidate_pairs(
    session: AsyncSession, reasons: Mapping[uuid.UUID, str], now: datetime
) -> int:
    """Active pairs -> `invalidated` (with reason), their open assignments -> `invalidated`,
    counters recounted. Respects the lock order. Returns how many pairs changed."""
    if not reasons:
        return 0
    ids = sorted(reasons)
    members_rows = (
        await session.execute(
            sa.select(PairModel.account_low, PairModel.account_high).where(PairModel.id.in_(ids))
        )
    ).all()
    members = {m for row in members_rows for m in row}
    await lock_candidates(session, members)
    locked = await lock_pairs(session, ids)
    changed = [p for p in locked if p.status == "active"]
    for pair in changed:
        pair.status = "invalidated"
        pair.invalid_reason = reasons[pair.id]
        pair.invalidated_at = now
        pair.updated_at = now
    await session.flush()
    await close_open_assignments(
        session,
        pair_ids=[p.id for p in locked],
        status="invalidated",
        reason="pair_invalidated",
        now=now,
    )
    await recount_active(session, members)
    return len(changed)


async def adjust_exposure(
    session: AsyncSession,
    account_ids: Collection[uuid.UUID],
    period: date,
    now: datetime,
    *,
    assigned: int = 0,
    viewed: int = 0,
) -> None:
    """Upsert exposure counters (sorted ids: lock order); never below zero."""
    for account_id in sorted(set(account_ids)):
        values = {
            "account_id": account_id,
            "period_start": period,
            "assigned": max(0, assigned),
            "viewed": max(0, viewed),
            "last_assigned_at": now if assigned > 0 else None,
            "last_viewed_at": now if viewed > 0 else None,
        }
        stmt = pg_insert(ExposureModel).values(**values)
        update: dict[str, object] = {
            "assigned": sa.func.greatest(0, ExposureModel.assigned + assigned),
            "viewed": sa.func.greatest(0, ExposureModel.viewed + viewed),
        }
        if assigned > 0:
            update["last_assigned_at"] = now
        if viewed > 0:
            update["last_viewed_at"] = now
        await session.execute(
            stmt.on_conflict_do_update(index_elements=["account_id", "period_start"], set_=update)
        )


async def close_with_slots(
    session: AsyncSession,
    *,
    now: datetime,
    status: str,
    reason: str,
    period_days: int,
    cupid_id: uuid.UUID | None = None,
    assignment_ids: Collection[uuid.UUID] | None = None,
    only_expired: bool = False,
    limit: int | None = None,
) -> int:
    """Close OPEN assignments WITHOUT a vote and give back their plazas.

    A plaza is `pairs.assigned_count` (the per-pair cap, per evaluation cycle) plus the people's
    exposure `assigned` of the period the assignment was made in. The PAIR's plaza always comes
    back (a viewed pair that nobody voted on can be asked again); the people's EXPOSURE plaza
    only if it was never viewed (it was seen, so it counts). Voted assignments are closed by
    `evaluation_hooks.complete_assignment`, which keeps both plazas.
    """
    target = sa.select(
        AssignmentModel.id,
        AssignmentModel.pair_id,
        AssignmentModel.assigned_at,
        AssignmentModel.viewed_at,
    ).where(AssignmentModel.status.in_(OPEN_STATUSES))
    if cupid_id is not None:
        target = target.where(AssignmentModel.cupid_account_id == cupid_id)
    if assignment_ids is not None:
        target = target.where(AssignmentModel.id.in_(sorted(assignment_ids)))
    if only_expired:
        target = target.where(AssignmentModel.expires_at <= now)
    target = target.order_by(AssignmentModel.id)
    if limit is not None:
        target = target.limit(limit)
    candidates = (await session.execute(target)).all()
    if not candidates:
        return 0
    # Lock order (see module docstring): exposure rows, then pairs, then the assignments.
    pair_ids = sorted({c.pair_id for c in candidates})
    members = {
        r.id: (r.account_low, r.account_high)
        for r in (
            await session.execute(
                sa.select(PairModel.id, PairModel.account_low, PairModel.account_high).where(
                    PairModel.id.in_(pair_ids)
                )
            )
        ).all()
    }
    periods = {period_start(c.assigned_at, period_days) for c in candidates if c.viewed_at is None}
    people = sorted({m for pair in members.values() for m in pair})
    if people and periods:
        await session.execute(
            sa.select(ExposureModel.account_id)
            .where(ExposureModel.account_id.in_(people), ExposureModel.period_start.in_(periods))
            .order_by(ExposureModel.account_id, ExposureModel.period_start)
            .with_for_update()
        )
    await lock_pairs(session, pair_ids)
    rows = (
        await session.execute(
            sa.update(AssignmentModel)
            .where(
                AssignmentModel.id.in_([c.id for c in candidates]),
                AssignmentModel.status.in_(OPEN_STATUSES),
            )
            .values(status=status, closed_at=now, close_reason=reason)
            .returning(
                AssignmentModel.pair_id, AssignmentModel.assigned_at, AssignmentModel.viewed_at
            )
        )
    ).all()
    per_pair: dict[uuid.UUID, int] = {}
    per_exposure: dict[tuple[uuid.UUID, date], int] = {}
    for pair_id, assigned_at, viewed_at in rows:
        per_pair[pair_id] = per_pair.get(pair_id, 0) + 1
        if viewed_at is not None:
            continue
        start = period_start(assigned_at, period_days)
        for member in members.get(pair_id, ()):
            per_exposure[(member, start)] = per_exposure.get((member, start), 0) + 1
    for pair_id in sorted(per_pair):
        await session.execute(
            sa.update(PairModel)
            .where(PairModel.id == pair_id)
            .values(
                assigned_count=sa.func.greatest(0, PairModel.assigned_count - per_pair[pair_id])
            )
        )
    for (member, start), count in sorted(per_exposure.items()):
        await session.execute(
            sa.update(ExposureModel)
            .where(ExposureModel.account_id == member, ExposureModel.period_start == start)
            .values(assigned=sa.func.greatest(0, ExposureModel.assigned - count))
        )
    return len(rows)
