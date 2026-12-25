"""Read-only facts of reputation for the notifications module (Phase 12, contract 12 §2.2).

Ledger codes, catalog names, reward windows and the accounts at the top of the live ranking.
Never scores, means, counters or positions of anybody else.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.reputation.application.ranking import latest_run, live_entries
from cupid_api.modules.reputation.domain import badges, rewards
from cupid_api.modules.reputation.domain.vocabulary import LEVEL_NAMES, LevelId
from cupid_api.modules.reputation.infrastructure.models import (
    LedgerModel,
    RankingEntryModel,
    RankingRunModel,
    RewardModel,
)

_L = LedgerModel
_R = RewardModel
_KINDS = ("level_changed", "badge_granted", "reward_granted", "reward_revoked")


@dataclass(frozen=True, slots=True)
class LedgerRow:
    id: int
    account_id: uuid.UUID
    kind: str
    detail: dict[str, Any]
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class RewardWindow:
    grant_id: uuid.UUID
    account_id: uuid.UUID
    reward_id: str
    ends_at: datetime


def level_name(level: int) -> str | None:
    try:
        return LEVEL_NAMES[LevelId(level)]
    except ValueError:
        return None


def badge_name(badge_id: str) -> str | None:
    found = badges.BY_ID.get(badge_id)
    return None if found is None else found.name


def reward_name(reward_id: str) -> str | None:
    found = rewards.BY_ID.get(reward_id)
    return None if found is None else found.name


async def ledger_after(
    session: AsyncSession,
    *,
    page_after: int,
    position: int,
    since: datetime,
    floor: int,
    limit: int,
) -> list[LedgerRow]:
    rows = await session.execute(
        sa.select(_L.id, _L.account_id, _L.kind, _L.detail, _L.occurred_at)
        .where(
            _L.id > max(page_after, floor),
            sa.or_(_L.id > position, _L.occurred_at > since),
            _L.kind.in_(_KINDS),
        )
        .order_by(_L.id)
        .limit(limit)
    )
    return [
        LedgerRow(r.id, r.account_id, r.kind, dict(r.detail), r.occurred_at) for r in rows.all()
    ]


async def latest_ledger_id(session: AsyncSession) -> int:
    return int(await session.scalar(sa.select(sa.func.coalesce(sa.func.max(_L.id), 0))) or 0)


async def window_ends(
    session: AsyncSession, keys: Collection[tuple[uuid.UUID, str, str]]
) -> dict[tuple[uuid.UUID, str, str], datetime]:
    """(account, reward, occurrence) -> end of its window, for temporary grants."""
    if not keys:
        return {}
    rows = await session.execute(
        sa.select(_R.account_id, _R.reward_id, _R.occurrence, _R.ends_at).where(
            sa.tuple_(_R.account_id, _R.reward_id, _R.occurrence).in_(list(keys)),
            _R.ends_at.is_not(None),
        )
    )
    return {(r.account_id, r.reward_id, r.occurrence): r.ends_at for r in rows.all()}


async def expiring_windows(
    session: AsyncSession, now: datetime, until: datetime, limit: int
) -> list[RewardWindow]:
    """Running windows (not revoked) that end within `(now, until]`."""
    rows = await session.execute(
        sa.select(_R.id, _R.account_id, _R.reward_id, _R.ends_at)
        .where(
            _R.revoked_at.is_(None),
            _R.starts_at <= now,
            _R.ends_at > now,
            _R.ends_at <= until,
        )
        .order_by(_R.ends_at, _R.id)
        .limit(limit)
    )
    return [RewardWindow(r.id, r.account_id, r.reward_id, r.ends_at) for r in rows.all()]


async def latest_ranking_run_id(session: AsyncSession) -> int:
    run = await latest_run(session)
    return 0 if run is None else run.id


async def top_of_run(
    session: AsyncSession, run_id: int, now: datetime, max_position: int
) -> set[uuid.UUID]:
    """Participants at `max_position` or better in that run, by the LIVE ranking rules."""
    rows = await session.scalars(
        live_entries(run_id, now).where(RankingEntryModel.position <= max_position)
    )
    return {r.account_id for r in rows.all()}


async def previous_top(session: AsyncSession, run_id: int, max_position: int) -> set[uuid.UUID]:
    """Who was at the top in the run right before `run_id` (as stored), to tell who ENTERS."""
    previous = await session.scalar(
        sa.select(sa.func.max(RankingRunModel.id)).where(
            RankingRunModel.id < run_id, RankingRunModel.available
        )
    )
    if previous is None:
        return set()
    rows = await session.scalars(
        sa.select(RankingEntryModel.account_id).where(
            RankingEntryModel.run_id == previous, RankingEntryModel.position <= max_position
        )
    )
    return set(rows.all())
