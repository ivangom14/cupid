"""Asynchronous processing (contract 10 §2.3): capture of changes, the queue, the sweep, the
ranking and the retention purge. Every step is safe to repeat.

Capture reads the other modules through their facades and advances its cursor in the SAME
transaction that queues the Cupids, so a confirmed change is never lost by a crash or retry.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.chat.application.reputation_facts import matches_with_messages_since
from cupid_api.modules.connections.application import reputation_facts as connection_facts
from cupid_api.modules.evaluations.application.reputation_facts import cupids_invalidated_since
from cupid_api.modules.reputation.application import store
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.application.ranking import purge_runs, rebuild_ranking
from cupid_api.modules.reputation.application.recompute import recompute_cupid
from cupid_api.modules.reputation.application.rewards import expire_rewards
from cupid_api.modules.reputation.application.spotlight import rebuild_spotlight
from cupid_api.modules.reputation.infrastructure.models import (
    CupidReputationModel,
    CursorModel,
    DirtyModel,
    LedgerModel,
    SnapshotModel,
)

logger = logging.getLogger("cupid_api.reputation")

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class ProcessReport:
    processed: int = 0
    failed: int = 0


async def _cursor(session: AsyncSession, source: str) -> CursorModel:
    """The source's cursor, locked: two processes never read the same stretch at once."""
    await session.execute(pg_insert(CursorModel).values(source=source).on_conflict_do_nothing())
    return (
        await session.scalars(
            sa.select(CursorModel)
            .where(CursorModel.source == source)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()


async def _capture_events(session: AsyncSession, ctx: ReputationContext, now: datetime) -> int:
    cursor = await _cursor(session, "connection_events")
    marked: set[uuid.UUID] = set()
    while True:
        rows = await connection_facts.opportunity_events_after(
            session, cursor.position, ctx.policy.batch_size
        )
        if not rows:
            break
        marked |= await connection_facts.cupids_for_opportunities(
            session, {r.opportunity_id for r in rows if r.opportunity_id}
        )
        marked |= await connection_facts.cupids_for_matches(
            session, {r.match_id for r in rows if r.match_id}
        )
        cursor.position = rows[-1].id
        if len(rows) < ctx.policy.batch_size:
            break
    cursor.updated_at = now
    await store.mark_dirty(session, marked, "connection", now)
    return len(marked)


async def _capture_chat(session: AsyncSession, ctx: ReputationContext, now: datetime) -> int:
    cursor = await _cursor(session, "chat_activity")
    marked: set[uuid.UUID] = set()
    while True:
        rows = await matches_with_messages_since(
            session, cursor.position_at or _EPOCH, ctx.policy.batch_size
        )
        if not rows:
            break
        marked |= await connection_facts.cupids_for_matches(session, {m for m, _ in rows})
        cursor.position_at = max(at for _, at in rows)
        if len(rows) < ctx.policy.batch_size:
            break
    cursor.updated_at = now
    await store.mark_dirty(session, marked, "chat", now)
    return len(marked)


async def _capture_invalidations(
    session: AsyncSession, ctx: ReputationContext, now: datetime
) -> int:
    cursor = await _cursor(session, "evaluation_invalidations")
    marked: set[uuid.UUID] = set()
    while True:
        rows = await cupids_invalidated_since(
            session, cursor.position_at or _EPOCH, ctx.policy.batch_size
        )
        if not rows:
            break
        marked |= {c for c, _ in rows}
        cursor.position_at = max(at for _, at in rows)
        if len(rows) < ctx.policy.batch_size:
            break
    # Only Cupids that contributed something (or already have reputation) matter.
    relevant = marked & (
        await connection_facts.cupids_with_evidence(session)
        | set((await session.scalars(sa.select(CupidReputationModel.account_id))).all())
    )
    cursor.updated_at = now
    await store.mark_dirty(session, relevant, "invalidation", now)
    return len(relevant)


_Step = Callable[[AsyncSession, ReputationContext, datetime], Awaitable[int]]


async def capture(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: ReputationContext, now: datetime
) -> dict[str, int]:
    """One pass over the three change sources, one transaction each."""
    steps: tuple[tuple[str, _Step], ...] = (
        ("events", _capture_events),
        ("chat", _capture_chat),
        ("invalidations", _capture_invalidations),
    )
    out: dict[str, int] = {}
    for name, step in steps:
        async with sessionmaker() as session:
            out[name] = await step(session, ctx, now)
            await session.commit()
    return out


async def sweep(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    now: datetime,
    *,
    force: bool = False,
) -> int:
    """Safety net every `sweep_hours` (hysteresis deadlines, «Trayectoria», uncaptured changes)."""
    async with sessionmaker() as session:
        cursor = await _cursor(session, "sweep")
        due = cursor.position_at is None or now - cursor.position_at >= timedelta(
            hours=ctx.policy.sweep_hours
        )
        if not (due or force):
            await session.rollback()
            return 0
        ids = await connection_facts.cupids_with_evidence(session)
        ids |= set((await session.scalars(sa.select(CupidReputationModel.account_id))).all())
        await store.mark_dirty(session, ids, "sweep", now)
        cursor.position_at = now
        cursor.updated_at = now
        await session.commit()
    return len(ids)


async def _process_one(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    account_id: uuid.UUID,
    now: datetime,
) -> bool:
    """True if this process recalculated it (False: another one has it)."""
    async with sessionmaker() as session:
        claimed = await session.scalar(
            sa.select(DirtyModel.account_id)
            .where(DirtyModel.account_id == account_id)
            .with_for_update(skip_locked=True)
        )
        if claimed is None or not await store.try_lock_cupid(session, account_id):
            return False
        await recompute_cupid(session, ctx, account_id, now)
        await session.commit()
    return True


async def process_dirty(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    now: datetime,
    limit: int | None = None,
) -> ProcessReport:
    """Recalculate queued Cupids, each in its own transaction: one failure never blocks the rest
    (it stays queued, moved to the back)."""
    async with sessionmaker() as session:
        ids = list(
            (
                await session.scalars(
                    sa.select(DirtyModel.account_id)
                    .order_by(DirtyModel.marked_at, DirtyModel.account_id)
                    .limit(limit or ctx.policy.batch_size)
                )
            ).all()
        )
    processed = failed = 0
    for account_id in ids:
        try:
            processed += await _process_one(sessionmaker, ctx, account_id, now)
        except Exception as exc:
            failed += 1
            logger.error("reputation recompute failed", extra={"error": type(exc).__name__})
            async with sessionmaker() as session:
                await session.execute(
                    sa.update(DirtyModel)
                    .where(DirtyModel.account_id == account_id)
                    .values(marked_at=now)
                )
                await session.commit()
    return ProcessReport(processed, failed)


async def refresh_ranking(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    now: datetime,
    *,
    force: bool = False,
) -> bool:
    async with sessionmaker() as session:
        report = await rebuild_ranking(session, ctx, now, force=force)
        await session.commit()
    return report is not None


async def expire(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: ReputationContext, now: datetime
) -> int:
    """Finished reward windows (no app has to be open for them to end)."""
    async with sessionmaker() as session:
        count = await expire_rewards(session, ctx, now)
        await session.commit()
    return count


async def refresh_spotlight(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    now: datetime,
    *,
    force: bool = False,
) -> bool:
    async with sessionmaker() as session:
        report = await rebuild_spotlight(session, ctx, now, force=force)
        await session.commit()
    return report is not None


async def purge(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    now: datetime,
    *,
    force: bool = True,
) -> dict[str, int]:
    """Retention (ledger, snapshots, ranking runs). `force=False`: at most once a day."""
    async with sessionmaker() as session:
        cursor = await _cursor(session, "purge")
        if not force and cursor.position_at and now - cursor.position_at < timedelta(days=1):
            await session.rollback()
            return {}
        entries = await session.execute(
            sa.delete(LedgerModel).where(
                LedgerModel.occurred_at < now - timedelta(days=ctx.policy.ledger_retention_days)
            )
        )
        snapshots = await session.execute(
            sa.delete(SnapshotModel).where(
                SnapshotModel.day
                < (now - timedelta(days=ctx.policy.snapshot_retention_days)).date()
            )
        )
        runs = await purge_runs(session, ctx, now)
        cursor.position_at = now
        cursor.updated_at = now
        out = {
            "ledger": entries.rowcount,  # type: ignore[attr-defined]
            "snapshots": snapshots.rowcount,  # type: ignore[attr-defined]
            "rankingRuns": runs,
        }
        await session.commit()
    return out


async def run_once(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: ReputationContext, now: datetime
) -> dict[str, int]:
    """One tick: capture, sweep, queue, ranking, reward expiry, «Descubrir Cupidos», purge."""
    counts = await capture(sessionmaker, ctx, now)
    counts["swept"] = await sweep(sessionmaker, ctx, now)
    report = await process_dirty(sessionmaker, ctx, now)
    counts["processed"], counts["failed"] = report.processed, report.failed
    counts["ranking"] = int(await refresh_ranking(sessionmaker, ctx, now))
    counts["rewardsExpired"] = await expire(sessionmaker, ctx, now)
    counts["spotlight"] = int(await refresh_spotlight(sessionmaker, ctx, now))
    await purge(sessionmaker, ctx, now, force=False)
    return counts
