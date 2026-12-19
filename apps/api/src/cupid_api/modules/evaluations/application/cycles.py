"""Evaluation cycles (ADR 0018): detect material changes and open new cycles.

Two entry points:

* `EvaluationsChangeListener` (hub `core.account_changes`, runs INSIDE the producer's transaction,
  after matchmaking's): re-fingerprints the person's ACTIVE pairs that already have votes and only
  ANNOTATES the cycle (`material_change_at` + reasons). It never opens a cycle there: opening takes
  exposure locks, and doing it under a profile transaction would invert the lock order of the vote
  path. Alternating «Busco pareja» or consent invalidates/reactivates the pair in the SAME cycle and
  changes no fingerprint, so it restarts nothing.
* `sweep_cycles` (periodic loop and `cli cycles`): opens the cycle when `new_cycle_due` says so,
  one pair per short transaction. Expiry by age is decided here too.
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import sqlalchemy as sa
from psycopg import errors as pg_errors
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.domain import cycles as rules
from cupid_api.modules.evaluations.domain.model import CycleInfo, CycleStatus, Fingerprint
from cupid_api.modules.evaluations.infrastructure.models import (
    AuditModel,
    EvaluationModel,
    PairCycleModel,
)
from cupid_api.modules.matchmaking.application import evaluation_hooks as hooks
from cupid_api.modules.profiles.application.evaluation_facts import presentation_facts_many

logger = logging.getLogger("cupid_api.evaluations")

SWEEP_LOCK_NAMESPACE = 50_004
_BATCH = 200
# Read-only view of the Phase 7 lock: a pair that is being recommended (or was matched/declined)
# never opens a new cycle, which would withdraw the support the people are deciding on.
_PAIR_LOCKS = sa.table(
    "matchmaking_pairs", sa.column("id", sa.Uuid), sa.column("recommendation_lock", sa.Text)
)


class EvaluationsChangeListener:
    """Hub listener: annotate material changes of the pairs of the person who changed."""

    def __init__(self, ctx: EvaluationsContext) -> None:
        self._ctx = ctx

    async def __call__(self, session: AsyncSession, account_id: uuid.UUID, reason: str) -> None:
        await annotate_material_changes(session, self._ctx, account_id, self._ctx.now())


async def annotate_material_changes(
    session: AsyncSession, ctx: EvaluationsContext, account_id: uuid.UUID, now: datetime
) -> int:
    """Set/clear `material_change_at` on the OPEN cycles (with a baseline) of the person's active
    pairs. Returns how many cycles changed their annotation. Bounded by the person's pairs."""
    pairs = await hooks.active_pairs_of(session, account_id)
    if not pairs:
        return 0
    rows = (
        (
            await session.execute(
                sa.select(PairCycleModel)
                .where(
                    sa.tuple_(PairCycleModel.pair_id, PairCycleModel.cycle).in_(
                        [(p.id, p.cycle) for p in pairs]
                    ),
                    PairCycleModel.status == "open",
                    PairCycleModel.baseline_low.is_not(None),
                    PairCycleModel.baseline_high.is_not(None),
                )
                .order_by(PairCycleModel.pair_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        return 0
    by_pair = {p.id: p for p in pairs}
    facts = await presentation_facts_many(
        session, {m for p in pairs for m in (p.account_low, p.account_high)}
    )
    changed = 0
    for row in rows:
        pair = by_pair[row.pair_id]
        low, high = facts.get(pair.account_low), facts.get(pair.account_high)
        if low is None or high is None or row.baseline_low is None or row.baseline_high is None:
            continue
        reasons = _reasons(
            row.baseline_low,
            row.baseline_high,
            rules.fingerprint(low),
            rules.fingerprint(high),
            ctx,
        )
        if reasons:
            if row.material_change_at is None or sorted(row.material_change_reasons) != reasons:
                row.material_change_at = row.material_change_at or now
                row.material_change_reasons = reasons
                changed += 1
        elif row.material_change_at is not None:
            row.material_change_at = None
            row.material_change_reasons = []
            changed += 1
    return changed


def _reasons(
    baseline_low: dict[str, object],
    baseline_high: dict[str, object],
    current_low: Fingerprint,
    current_high: Fingerprint,
    ctx: EvaluationsContext,
) -> list[str]:
    policy = ctx.policy.cycle
    found = set(
        rules.material_change(Fingerprint.from_json(baseline_low), current_low, policy)
    ) | set(rules.material_change(Fingerprint.from_json(baseline_high), current_high, policy))
    return sorted(found)


@dataclass
class SweepReport:
    checked: int = 0
    opened: int = 0
    expired: int = 0
    skipped: int = 0
    detached: int = 0
    pairs: list[tuple[uuid.UUID, int]] = field(default_factory=list)

    def as_counts(self) -> dict[str, int]:
        return {
            "checked": self.checked,
            "opened": self.opened,
            "expired": self.expired,
            "skipped": self.skipped,
            "detached": self.detached,
        }


async def mark_detached(session: AsyncSession, now: datetime) -> int:
    """Votes whose pair disappeared (a candidate was deleted) get `detached_at`; any leftover
    member id is erased. Cheap thanks to the partial index of undetached votes."""
    result = await session.execute(
        sa.update(EvaluationModel)
        .where(EvaluationModel.pair_id.is_(None), EvaluationModel.detached_at.is_(None))
        .values(detached_at=now, member_low=None, member_high=None)
        .execution_options(synchronize_session=False)
    )
    count = int(getattr(result, "rowcount", 0) or 0)
    await session.execute(
        sa.update(EvaluationModel)
        .where(
            EvaluationModel.pair_id.is_(None),
            sa.or_(
                EvaluationModel.member_low.is_not(None), EvaluationModel.member_high.is_not(None)
            ),
        )
        .values(member_low=None, member_high=None)
        .execution_options(synchronize_session=False)
    )
    return count


async def sweep_cycles(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: EvaluationsContext,
    now: datetime,
    *,
    limit: int = _BATCH,
) -> SweepReport:
    """Open the cycles that are due (material change after the minimum interval, or too old).
    One pair per transaction; a failure of one pair never stops the rest."""
    report = SweepReport()
    policy = ctx.policy.cycle
    async with sessionmaker() as session:
        got = await session.scalar(
            sa.text("SELECT pg_try_advisory_xact_lock(:ns, 0)"), {"ns": SWEEP_LOCK_NAMESPACE}
        )
        if not got:
            await session.rollback()
            return report
        report.detached = await mark_detached(session, now)
        age_limit = now - timedelta(days=policy.max_cycle_age_days)
        interval_limit = now - timedelta(days=policy.min_cycle_interval_days)
        votes = (
            sa.select(sa.func.count())
            .select_from(EvaluationModel)
            .where(
                EvaluationModel.pair_id == PairCycleModel.pair_id,
                EvaluationModel.cycle == PairCycleModel.cycle,
            )
            .scalar_subquery()
        )
        due = (
            await session.execute(
                sa.select(
                    PairCycleModel.pair_id,
                    PairCycleModel.cycle,
                    PairCycleModel.opened_at,
                    PairCycleModel.material_change_at,
                    votes.label("votes"),
                )
                .join(
                    hooks.PAIRS_VIEW,
                    sa.and_(
                        hooks.PAIRS_VIEW.c.id == PairCycleModel.pair_id,
                        hooks.PAIRS_VIEW.c.evaluation_cycle == PairCycleModel.cycle,
                        hooks.PAIRS_VIEW.c.status == "active",
                    ),
                )
                .where(
                    PairCycleModel.status == "open",
                    PairCycleModel.first_vote_at.is_not(None),
                    ~sa.exists().where(
                        _PAIR_LOCKS.c.id == PairCycleModel.pair_id,
                        _PAIR_LOCKS.c.recommendation_lock.is_not(None),
                    ),
                    sa.or_(
                        sa.and_(
                            PairCycleModel.material_change_at.is_not(None),
                            PairCycleModel.opened_at <= interval_limit,
                        ),
                        PairCycleModel.opened_at <= age_limit,
                    ),
                )
                .order_by(PairCycleModel.opened_at, PairCycleModel.pair_id)
                .limit(limit)
            )
        ).all()
        await session.commit()
    for row in due:
        report.checked += 1
        info = CycleInfo(
            cycle=row.cycle,
            opened_at=row.opened_at,
            votes=int(row.votes),
            material_change_at=row.material_change_at,
        )
        verdict = rules.new_cycle_due(info, now, policy)
        if not verdict.due or verdict.close_status is None or verdict.reason is None:
            report.skipped += 1
            continue
        try:
            async with sessionmaker() as session:
                opened = await open_cycle(
                    session, ctx, row.pair_id, row.cycle, verdict.close_status, verdict.reason, now
                )
        except DBAPIError as exc:
            if isinstance(exc.orig, pg_errors.DeadlockDetected | pg_errors.SerializationFailure):
                report.skipped += 1
                continue
            raise
        if opened:
            report.opened += 1
            report.expired += 1 if verdict.close_status is CycleStatus.EXPIRED else 0
            report.pairs.append((row.pair_id, row.cycle + 1))
        else:
            report.skipped += 1
    return report


async def open_cycle(
    session: AsyncSession,
    ctx: EvaluationsContext,
    pair_id: uuid.UUID,
    cycle: int,
    close_status: CycleStatus,
    reason: str,
    now: datetime,
) -> bool:
    """Close `cycle` of the pair and open `cycle + 1` in ONE transaction (committed here).
    Lock order: exposure rows, pair, cycle rows. False when it no longer applies."""
    new_cycle = cycle + 1
    if not await hooks.open_new_cycle(
        session,
        pair_id,
        new_cycle,
        now,
        period_days=ctx.matchmaking.config.exposure_period_days,
    ):
        await session.rollback()
        return False
    # The pair row is locked now: a recommendation created since the sweep read it wins.
    if await session.scalar(
        sa.select(_PAIR_LOCKS.c.recommendation_lock).where(_PAIR_LOCKS.c.id == pair_id)
    ):
        await session.rollback()
        return False
    old = (
        await session.execute(
            sa.select(PairCycleModel)
            .where(PairCycleModel.pair_id == pair_id, PairCycleModel.cycle == cycle)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    reasons: list[str] = []
    if old is not None:
        if old.status != "open":
            await session.rollback()
            return False
        reasons = list(old.material_change_reasons)
        old.status = close_status.value
        old.closed_at = now
        old.close_reason = reason
    session.add(
        PairCycleModel(
            pair_id=pair_id,
            cycle=new_cycle,
            policy_version=ctx.policy.support.version,
            cycle_policy_version=ctx.policy.cycle.version,
            opened_at=now,
        )
    )
    session.add(
        AuditModel(
            id=uuid.uuid4(),
            at=now,
            actor="system",
            action="new_cycle",
            detail={
                "pairId": str(pair_id),
                "from": cycle,
                "to": new_cycle,
                "reason": reason,
                "changes": reasons,
            },
        )
    )
    await session.commit()
    return True
