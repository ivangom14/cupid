"""Materialised «Descubrir Cupidos» runs (ADR 0026 §5) and the LIVE filter applied on read.

Nothing here touches compatibility, candidate pairs, «Para ti» or the ranking order: a visibility
reward only makes a Cupid eligible for a bounded, rotating set of slots.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import cast

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.profiles.application.reputation_facts import cupid_first_names
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.domain import rewards, spotlight
from cupid_api.modules.reputation.domain.spotlight import SpotlightSection
from cupid_api.modules.reputation.domain.vocabulary import LevelId
from cupid_api.modules.reputation.infrastructure.models import (
    CupidReputationModel,
    RewardModel,
    SpotlightEntryModel,
    SpotlightRunModel,
)
from cupid_api.modules.safety.application.policy import (
    blocked_with_select,
    restricted_accounts,
    same_cohort,
    test_accounts_among,
)
from cupid_api.modules.safety.domain.vocabulary import Capability

_LOCK_KEY = "cupid.reputation.spotlight"
_R = CupidReputationModel
_Entry = SpotlightEntryModel
_Run = SpotlightRunModel
_G = RewardModel

SECTION_OF: dict[rewards.Benefit, SpotlightSection] = {
    rewards.Benefit.SPOTLIGHT_FEATURED: SpotlightSection.FEATURED,
    rewards.Benefit.SPOTLIGHT_RISING: SpotlightSection.RISING,
}
REWARDS_OF: dict[SpotlightSection, list[str]] = {
    section: [r.id for r in rewards.CATALOG if SECTION_OF.get(r.benefit) == section]
    for section in SpotlightSection
}


@dataclass(frozen=True, slots=True)
class SpotlightReport:
    run_id: int
    candidates: int
    featured: int


async def latest_spotlight_run(session: AsyncSession) -> SpotlightRunModel | None:
    return (
        await session.scalars(
            sa.select(_Run).order_by(_Run.generated_at.desc(), _Run.id.desc()).limit(1)
        )
    ).one_or_none()


_CHUNK = 5000


async def active_sections(
    session: AsyncSession, ids: list[uuid.UUID], now: datetime
) -> dict[uuid.UUID, frozenset[SpotlightSection]]:
    """Sections each Cupid is eligible for: unexpired, non-revoked visibility windows."""
    visible = [r for ids_ in REWARDS_OF.values() for r in ids_]
    out: dict[uuid.UUID, set[SpotlightSection]] = {}
    for start in range(0, len(ids), _CHUNK):  # bounded bind parameters (review C-06)
        rows = await session.execute(
            sa.select(_G.account_id, _G.reward_id).where(
                _G.account_id.in_(ids[start : start + _CHUNK]),
                _G.reward_id.in_(visible),
                _G.revoked_at.is_(None),
                _G.ends_at > now,
            )
        )
        for account_id, reward_id in rows.all():
            out.setdefault(account_id, set()).add(SECTION_OF[rewards.BY_ID[reward_id].benefit])
    return {a: frozenset(v) for a, v in out.items()}


def live_spotlight_entries(
    run_id: int,
    now: datetime,
    viewer: uuid.UUID | None = None,
    *,
    include_viewer: bool = False,
) -> sa.Select[SpotlightEntryModel]:
    """Entries of a run that are STILL valid: same handle, consent in force, not frozen or held,
    no measure removing `evaluate`, the visibility window of that section still running and, for
    a viewer, no block either way. The viewer is left out unless `include_viewer` (public card).
    Active Cupid role and complete profile are checked by the caller (`cupid_first_names`)."""
    window = sa.or_(
        *(
            sa.and_(
                _Entry.section == section.value,
                sa.exists().where(
                    _G.account_id == _Entry.account_id,
                    _G.reward_id.in_(reward_ids),
                    _G.revoked_at.is_(None),
                    _G.ends_at > now,
                ),
            )
            for section, reward_ids in REWARDS_OF.items()
        )
    )
    stmt = (
        sa.select(_Entry)
        .join(_R, sa.and_(_R.account_id == _Entry.account_id, _R.handle == _Entry.handle))
        .where(
            _Entry.run_id == run_id,
            _R.spotlight_opt_in,
            sa.not_(_R.frozen),
            sa.not_(_R.on_hold),
            _Entry.account_id.not_in(restricted_accounts(Capability.EVALUATE, now)),
            window,
        )
    )
    if viewer is not None:
        stmt = stmt.where(
            _Entry.account_id.not_in(blocked_with_select(viewer)),
            same_cohort(cast("sa.ColumnElement[uuid.UUID]", _Entry.account_id), viewer),
        )
        if not include_viewer:
            stmt = stmt.where(_Entry.account_id != viewer)
    return stmt


async def _history(session: AsyncSession, now: datetime) -> dict[uuid.UUID, tuple[datetime, int]]:
    """(last appearance, appearances in the last 7 days) per Cupid, from the retained runs."""
    week = now - timedelta(days=7)
    rows = await session.execute(
        sa.select(
            _Entry.account_id,
            sa.func.max(_Run.generated_at),
            sa.func.count().filter(_Run.generated_at > week),
        )
        .join(_Run, _Run.id == _Entry.run_id)
        .group_by(_Entry.account_id)
    )
    return {a: (last, int(count)) for a, last, count in rows.all()}


async def _purge(session: AsyncSession, ctx: ReputationContext, now: datetime, keep: int) -> None:
    await session.execute(
        sa.delete(_Run)
        .where(
            _Run.generated_at < now - timedelta(days=ctx.rewards.run_retention_days),
            _Run.id != keep,
        )
        .execution_options(synchronize_session=False)
    )


async def rebuild_spotlight(
    session: AsyncSession, ctx: ReputationContext, now: datetime, *, force: bool = False
) -> SpotlightReport | None:
    """New run if the last one is older than `refresh_hours` (or `force`). One builder at a time
    (advisory lock). Does not commit; None when nothing was built."""
    if force:
        await session.execute(
            sa.text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": _LOCK_KEY}
        )
    elif not await session.scalar(
        sa.text("SELECT pg_try_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": _LOCK_KEY}
    ):
        return None
    last = await latest_spotlight_run(session)
    if (
        not force
        and last is not None
        and now - last.generated_at < timedelta(hours=ctx.rewards.refresh_hours)
    ):
        return None
    rows = (
        await session.scalars(
            sa.select(_R)
            .where(
                _R.spotlight_opt_in,
                sa.not_(_R.frozen),
                sa.not_(_R.on_hold),
                _R.computed_at.is_not(None),
                _R.account_id.not_in(restricted_accounts(Capability.EVALUATE, now)),
            )
            .execution_options(populate_existing=True)
        )
    ).all()
    sections = await active_sections(session, [r.account_id for r in rows], now)
    rows = [r for r in rows if r.account_id in sections]
    names = await cupid_first_names(session, [r.account_id for r in rows], now.date())
    history = await _history(session, now)
    previous: set[uuid.UUID] = set()
    if last is not None:
        previous = set(
            (
                await session.scalars(sa.select(_Entry.account_id).where(_Entry.run_id == last.id))
            ).all()
        )
    candidates = [
        spotlight.SpotlightCandidate(
            account_id=r.account_id,
            handle=r.handle,
            level=LevelId(r.level),
            sections=sections[r.account_id],
            last_featured_at=history[r.account_id][0] if r.account_id in history else None,
            runs_last_week=history[r.account_id][1] if r.account_id in history else 0,
            in_previous_run=r.account_id in previous,
        )
        for r in rows
        if r.account_id in names
    ]
    # Phase 14 (ADR 0032): one rotation per cohort; test accounts never take a real slot.
    test_ids = await test_accounts_among(session, [c.account_id for c in candidates])
    picks = spotlight.select(
        [c for c in candidates if c.account_id not in test_ids], ctx.rewards, seed=now.isoformat()
    ) + spotlight.select(
        [c for c in candidates if c.account_id in test_ids], ctx.rewards, seed=now.isoformat()
    )
    run = SpotlightRunModel(
        generated_at=now,
        policy_version=ctx.rewards.version,
        catalog_version=rewards.CATALOG_VERSION,
        candidates=len(candidates),
        featured=len(picks),
    )
    session.add(run)
    await session.flush()
    for pick in picks:
        session.add(
            SpotlightEntryModel(
                run_id=run.id,
                account_id=pick.candidate.account_id,
                section=pick.section.value,
                slot=pick.slot,
                handle=pick.candidate.handle,
                level=int(pick.candidate.level),
            )
        )
    await session.flush()
    await _purge(session, ctx, now, run.id)
    return SpotlightReport(run.id, len(candidates), len(picks))
