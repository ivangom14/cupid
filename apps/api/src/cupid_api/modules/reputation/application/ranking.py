"""Materialised ranking runs (ADR 0025 §6) and the LIVE filter applied when they are read."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.profiles.application.reputation_facts import cupid_first_names
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.domain import badges, ranking
from cupid_api.modules.reputation.domain.vocabulary import LevelId
from cupid_api.modules.reputation.infrastructure.models import (
    BadgeModel,
    CupidReputationModel,
    RankingEntryModel,
    RankingRunModel,
)
from cupid_api.modules.safety.application.policy import (
    blocked_with_select,
    restricted_accounts,
    same_cohort,
    test_accounts_among,
)
from cupid_api.modules.safety.domain.vocabulary import Capability

_LOCK_KEY = "cupid.reputation.ranking"
_R = CupidReputationModel
_Entry = RankingEntryModel
_Run = RankingRunModel


@dataclass(frozen=True, slots=True)
class RankingReport:
    run_id: int
    eligible: int
    available: bool


async def latest_run(session: AsyncSession) -> RankingRunModel | None:
    return (
        await session.scalars(
            sa.select(_Run).order_by(_Run.generated_at.desc(), _Run.id.desc()).limit(1)
        )
    ).one_or_none()


def live_entries(
    run_id: int, now: datetime, viewer: uuid.UUID | None = None
) -> sa.Select[RankingEntryModel]:
    """Entries of a run that are STILL valid: same handle (not re-joined), opted in, not frozen
    or held, no measure removing `evaluate` and, for a viewer, no block either way."""
    stmt = (
        sa.select(_Entry)
        .join(_R, sa.and_(_R.account_id == _Entry.account_id, _R.handle == _Entry.handle))
        .where(
            _Entry.run_id == run_id,
            _R.ranking_opt_in,
            sa.not_(_R.frozen),
            sa.not_(_R.on_hold),
            _Entry.account_id.not_in(restricted_accounts(Capability.EVALUATE, now)),
        )
    )
    if viewer is not None:
        stmt = stmt.where(
            _Entry.account_id.not_in(blocked_with_select(viewer)),
            # Phase 14 (ADR 0032): each cohort (controlled test / real) sees only its ranking.
            same_cohort(cast("sa.ColumnElement[uuid.UUID]", _Entry.account_id), viewer),
        )
    return stmt


async def _featured(
    session: AsyncSession, ids: list[uuid.UUID], limit: int
) -> dict[uuid.UUID, list[str]]:
    rows = await session.execute(
        sa.select(BadgeModel.account_id, BadgeModel.badge_id).where(
            BadgeModel.account_id.in_(ids), BadgeModel.revoked_at.is_(None)
        )
    )
    earned: dict[uuid.UUID, list[str]] = {}
    for account_id, badge_id in rows.all():
        earned.setdefault(account_id, []).append(badge_id)
    return {a: badges.featured(v, limit) for a, v in earned.items()}


async def _previous_positions(
    session: AsyncSession, ctx: ReputationContext, now: datetime
) -> dict[uuid.UUID, int] | None:
    """Positions of the run closest to `now - delta`; None when there is no run old enough."""
    delta = ctx.policy.ranking_delta_days
    rows = (
        await session.execute(
            sa.select(_Run.id, _Run.generated_at).where(
                _Run.generated_at <= now - timedelta(days=delta - 1), _Run.available
            )
        )
    ).all()
    if not rows:
        return None
    target = now - timedelta(days=delta)
    run_id = min(rows, key=lambda r: abs((r.generated_at - target).total_seconds())).id
    found = await session.execute(
        sa.select(_Entry.account_id, _Entry.position).where(_Entry.run_id == run_id)
    )
    return {a: p for a, p in found.all()}


async def purge_runs(session: AsyncSession, ctx: ReputationContext, now: datetime) -> int:
    """Keep the latest run, every run of the last 24 h (open cursors pin their run, C-03) and the
    last one of each day of the retention window."""
    rows = (
        await session.execute(
            sa.select(_Run.id, _Run.generated_at).order_by(_Run.generated_at.desc(), _Run.id.desc())
        )
    ).all()
    horizon = now - timedelta(days=ctx.policy.ranking_retention_days)
    keep: set[int] = set()
    days: set[Any] = set()
    for index, row in enumerate(rows):
        day = row.generated_at.date()
        recent = row.generated_at >= now - timedelta(hours=24)
        if index == 0 or recent or (row.generated_at >= horizon and day not in days):
            keep.add(row.id)
        days.add(day)
    doomed = [r.id for r in rows if r.id not in keep]
    if doomed:
        await session.execute(
            sa.delete(_Run).where(_Run.id.in_(doomed)).execution_options(synchronize_session=False)
        )
    return len(doomed)


async def rebuild_ranking(
    session: AsyncSession, ctx: ReputationContext, now: datetime, *, force: bool = False
) -> RankingReport | None:
    """New run if the last one is older than the refresh period (or `force`). One builder at a
    time (advisory lock). Does not commit; None when nothing was built."""
    if force:
        await session.execute(
            sa.text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": _LOCK_KEY}
        )
    elif not await session.scalar(
        sa.text("SELECT pg_try_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": _LOCK_KEY}
    ):
        return None
    policy = ctx.policy
    last = await latest_run(session)
    if (
        not force
        and last is not None
        and now - last.generated_at < timedelta(minutes=policy.ranking_refresh_minutes)
    ):
        return None
    rows = (
        await session.scalars(
            sa.select(_R)
            .where(
                _R.ranking_opt_in,
                sa.not_(_R.frozen),
                sa.not_(_R.on_hold),
                _R.computed_at.is_not(None),
                _R.level >= int(policy.ranking_min_level),
                _R.resolved >= policy.ranking_min_resolved,
                _R.account_id.not_in(restricted_accounts(Capability.EVALUATE, now)),
            )
            .execution_options(populate_existing=True)
        )
    ).all()
    names = await cupid_first_names(session, [r.account_id for r in rows], now.date())
    by_id = {r.account_id: r for r in rows if r.account_id in names}
    candidates = [
        ranking.RankingCandidate(
            account_id=r.account_id,
            handle=r.handle,
            band=r.band,
            band_since=r.band_since or now,
            level=LevelId(r.level),
        )
        for r in by_id.values()
        if ranking.eligible(
            opted_in=r.ranking_opt_in,
            level=LevelId(r.level),
            resolved=r.resolved,
            frozen=r.frozen,
            on_hold=r.on_hold,
            policy=policy,
        )
    ]
    # Phase 14 (ADR 0032): positions are computed per cohort, so controlled test accounts can
    # exercise the ranking without ever sharing (or shifting) a position with real people.
    test_ids = await test_accounts_among(session, [c.account_id for c in candidates])
    ranked = ranking.rank(
        [c for c in candidates if c.account_id not in test_ids], policy
    ) + ranking.rank([c for c in candidates if c.account_id in test_ids], policy)
    previous = await _previous_positions(session, ctx, now)
    featured = await _featured(
        session, [e.candidate.account_id for e in ranked], policy.featured_badges
    )
    run = RankingRunModel(
        generated_at=now,
        policy_version=policy.version,
        eligible=len(candidates),
        available=bool(ranked),
    )
    session.add(run)
    await session.flush()
    for entry in ranked:
        c = entry.candidate
        before = previous.get(c.account_id) if previous is not None else None
        session.add(
            RankingEntryModel(
                run_id=run.id,
                account_id=c.account_id,
                position=entry.position,
                handle=c.handle,
                band=c.band,
                band_since=c.band_since,
                level=int(c.level),
                tier=by_id[c.account_id].tier,
                featured=featured.get(c.account_id, []),
                previous_position=before,
                is_new=previous is not None and before is None,
            )
        )
    await session.flush()
    await purge_runs(session, ctx, now)
    return RankingReport(run.id, len(candidates), bool(ranked))
