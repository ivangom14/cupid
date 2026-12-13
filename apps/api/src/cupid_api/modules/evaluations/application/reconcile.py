"""Reconciliation (ADR 0017 §6): rebuild the aggregates from the votes and compare.

* Cycle aggregates and the pair's `evaluation_open`/`priority`: the valid votes are REPLAYED in
  `(created_at, id)` order with the same pure function the incremental path uses. Open cycles are
  judged with the active policy (a new policy version is applied here, in batches); closed cycles
  only have their counters checked.
* Daily activity: recomputed from the votes by Cupid and UTC day.
* Votes whose pair vanished get their `detached_at`.

Idempotent: a second run reports nothing. Without `fix` it only reports (consistent snapshot).
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.evaluations.application.aggregates import (
    pair_state,
    recompute_cycle,
)
from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.application.cycles import mark_detached
from cupid_api.modules.evaluations.domain.model import CycleAggregate, SupportCounts
from cupid_api.modules.evaluations.domain.support import decide
from cupid_api.modules.evaluations.infrastructure.models import (
    AuditModel,
    CupidDailyModel,
    PairCycleModel,
)
from cupid_api.modules.matchmaking.application import evaluation_hooks as hooks

_BATCH = 200
_SAMPLE = 20


@dataclass
class ReconcileReport:
    fix: bool
    cycles_checked: int = 0
    cycles_mismatched: int = 0
    pair_states_mismatched: int = 0
    daily_mismatched: int = 0
    detached: int = 0
    samples: list[dict[str, Any]] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not (self.cycles_mismatched or self.pair_states_mismatched or self.daily_mismatched)

    def as_counts(self) -> dict[str, Any]:
        return {
            "fix": self.fix,
            "cyclesChecked": self.cycles_checked,
            "cyclesMismatched": self.cycles_mismatched,
            "pairStatesMismatched": self.pair_states_mismatched,
            "dailyMismatched": self.daily_mismatched,
            "detached": self.detached,
            "clean": self.clean,
        }


def _sample(report: ReconcileReport, item: dict[str, Any]) -> None:
    if len(report.samples) < _SAMPLE:
        report.samples.append(item)


async def reconcile(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: EvaluationsContext,
    now: datetime,
    *,
    fix: bool = False,
) -> ReconcileReport:
    report = ReconcileReport(fix=fix)
    await _reconcile_cycles(sessionmaker, ctx, now, report, fix)
    await _reconcile_pair_states(sessionmaker, ctx, now, report, fix)
    await _reconcile_daily(sessionmaker, now, report, fix)
    async with sessionmaker() as session:
        report.detached = await mark_detached(session, now) if fix else 0
        if fix and not report.clean:
            session.add(
                AuditModel(
                    id=uuid.uuid4(),
                    at=now,
                    actor="system",
                    action="reconcile_fix",
                    detail=report.as_counts(),
                )
            )
        await session.commit()
    return report


async def _missing_cycle_rows(session: AsyncSession) -> list[tuple[uuid.UUID, int]]:
    """Votes of (pair, cycle) that have no aggregate row at all."""
    rows = await session.execute(
        sa.text(
            "SELECT DISTINCT e.pair_id, e.cycle FROM evaluations e"
            " LEFT JOIN evaluation_pair_cycles c ON c.pair_id = e.pair_id AND c.cycle = e.cycle"
            " WHERE e.pair_id IS NOT NULL AND c.pair_id IS NULL ORDER BY 1, 2 LIMIT 1000"
        )
    )
    return [(r[0], r[1]) for r in rows.all()]


async def _reconcile_cycles(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: EvaluationsContext,
    now: datetime,
    report: ReconcileReport,
    fix: bool,
) -> None:
    after: tuple[uuid.UUID, int] | None = None
    while True:
        async with sessionmaker() as session:
            await session.execute(sa.text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            stmt = (
                sa.select(PairCycleModel.pair_id, PairCycleModel.cycle)
                .order_by(PairCycleModel.pair_id, PairCycleModel.cycle)
                .limit(_BATCH)
            )
            if after is not None:
                stmt = stmt.where(sa.tuple_(PairCycleModel.pair_id, PairCycleModel.cycle) > after)
            keys = [(r.pair_id, r.cycle) for r in (await session.execute(stmt)).all()]
            diffs = []
            for pair_id, cycle in keys:
                diff = await recompute_cycle(session, ctx, pair_id, cycle, now, apply=False)
                if diff is not None:
                    diffs.append(diff)
            missing = await _missing_cycle_rows(session) if after is None else []
            await session.rollback()
        report.cycles_checked += len(keys)
        bad = [d for d in diffs if d.changed]
        report.cycles_mismatched += len(bad) + len(missing)
        for d in bad:
            _sample(
                report,
                {
                    "kind": "cycle",
                    "pairId": str(d.pair_id),
                    "cycle": d.cycle,
                    "stored": d.before,
                    "rebuilt": d.after,
                },
            )
        for pair_id, cycle in missing:
            _sample(report, {"kind": "missing_cycle", "pairId": str(pair_id), "cycle": cycle})
        if fix:
            for d in bad:
                async with sessionmaker() as session:
                    await recompute_cycle(session, ctx, d.pair_id, d.cycle, now)
                    await session.commit()
            for pair_id, cycle in missing:
                async with sessionmaker() as session:
                    await recompute_cycle(session, ctx, pair_id, cycle, now)
                    await session.commit()
        if len(keys) < _BATCH:
            return
        after = keys[-1]


async def _reconcile_pair_states(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: EvaluationsContext,
    now: datetime,
    report: ReconcileReport,
    fix: bool,
) -> None:
    """The pair's `evaluation_open`/`priority` must follow the CURRENT cycle's aggregate."""
    pairs = hooks.PAIRS_VIEW
    async with sessionmaker() as session:
        rows = (
            await session.execute(
                sa.select(
                    PairCycleModel.pair_id,
                    PairCycleModel.cycle,
                    PairCycleModel.fits,
                    PairCycleModel.no_fits,
                    pairs.c.evaluation_open,
                    pairs.c.evaluation_priority,
                )
                .join(
                    pairs,
                    sa.and_(
                        pairs.c.id == PairCycleModel.pair_id,
                        pairs.c.evaluation_cycle == PairCycleModel.cycle,
                    ),
                )
                .where(PairCycleModel.status == "open")
            )
        ).all()
        await session.rollback()
    mismatched: list[tuple[uuid.UUID, int, bool, int]] = []
    for r in rows:
        counts = SupportCounts(r.fits, r.no_fits)
        decision = decide(counts, ctx.policy.support)
        open_, priority = pair_state(
            CycleAggregate(counts, decision.state, decision.confidence), ctx.policy.support
        )
        if (r.evaluation_open, r.evaluation_priority) != (open_, priority):
            mismatched.append((r.pair_id, r.cycle, open_, priority))
            _sample(
                report,
                {
                    "kind": "pair_state",
                    "pairId": str(r.pair_id),
                    "expected": [open_, priority],
                    "stored": [r.evaluation_open, r.evaluation_priority],
                },
            )
    report.pair_states_mismatched += len(mismatched)
    if fix and mismatched:
        async with sessionmaker() as session:
            for pair_id, cycle, open_, priority in sorted(mismatched, key=lambda m: str(m[0])):
                await hooks.lock_pairs(session, [pair_id])
                await hooks.set_pair_evaluation_state(
                    session, pair_id, cycle, open_=open_, priority=priority
                )
            await session.commit()


_DAILY_DIFF = sa.text(
    "WITH agg AS ("
    " SELECT cupid_account_id AS c, (created_at AT TIME ZONE 'UTC')::date AS d,"
    "  count(*) FILTER (WHERE decision = 'fit') AS f,"
    "  count(*) FILTER (WHERE decision = 'no_fit') AS n,"
    "  max(created_at) AS l FROM evaluations WHERE cupid_account_id IS NOT NULL GROUP BY 1, 2)"
    " SELECT coalesce(a.c, t.cupid_account_id) AS c, coalesce(a.d, t.day) AS d,"
    "  a.f AS af, a.n AS an, a.l AS al, t.fits AS tf, t.no_fits AS tn"
    " FROM agg a FULL JOIN evaluation_cupid_daily t ON t.cupid_account_id = a.c AND t.day = a.d"
    " WHERE a.f IS DISTINCT FROM t.fits OR a.n IS DISTINCT FROM t.no_fits"
    " ORDER BY 1, 2"
)


async def _reconcile_daily(
    sessionmaker: async_sessionmaker[AsyncSession],
    now: datetime,
    report: ReconcileReport,
    fix: bool,
) -> None:
    async with sessionmaker() as session:
        rows = (await session.execute(_DAILY_DIFF)).all()
        report.daily_mismatched += len(rows)
        for r in rows[:_SAMPLE]:
            _sample(
                report,
                {
                    "kind": "daily",
                    "cupidId": str(r.c),
                    "day": r.d.isoformat(),
                    "stored": [r.tf, r.tn],
                    "rebuilt": [r.af, r.an],
                },
            )
        if fix:
            for r in rows:
                await hooks.lock_cupid(session, r.c)
                if r.af is None:
                    await session.execute(
                        sa.delete(CupidDailyModel).where(
                            CupidDailyModel.cupid_account_id == r.c, CupidDailyModel.day == r.d
                        )
                    )
                    continue
                await session.execute(
                    pg_insert(CupidDailyModel)
                    .values(cupid_account_id=r.c, day=r.d, fits=r.af, no_fits=r.an, last_at=r.al)
                    .on_conflict_do_update(
                        index_elements=["cupid_account_id", "day"],
                        set_={"fits": r.af, "no_fits": r.an},
                    )
                )
        await session.commit()
