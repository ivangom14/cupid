"""Read interface for Phase 7 (contract 06 §5.5, contract 07 §3). NO HTTP route.

IMPORTANT for the caller: the support state is HISTORY, not an authorisation. Phase 7 MUST
revalidate every pair with `matchmaking` (`authorize` / `compute_eligibility`: roles, consents,
visibility, reciprocal compatibility) right before proposing anything; a pair whose `pair_status`
is not `active` is `invalidated` for every purpose. A supported pair is never a match.
"""

import base64
import binascii
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.evaluations.infrastructure.models import EvaluationModel, PairCycleModel
from cupid_api.modules.matchmaking.application import evaluation_hooks as hooks


@dataclass(frozen=True, slots=True)
class SupportedPair:
    pair_id: uuid.UUID
    account_low: uuid.UUID
    account_high: uuid.UUID
    cycle: int
    support_state: str
    valid_count: int
    fits: int
    confidence: int
    policy_version: str
    supported_at: datetime
    pair_status: str  # `active`, or `invalidated` (the effective state for Phase 7)


@dataclass(frozen=True, slots=True)
class SupportedPairsPage:
    items: list[SupportedPair]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class ContributingEvaluation:
    evaluation_id: uuid.UUID
    cupid_account_id: uuid.UUID | None
    decision: str
    created_at: datetime


def _encode(at: datetime, pair_id: uuid.UUID) -> str:
    raw = f"{at.astimezone(UTC).isoformat()}|{pair_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        stamp, ident = raw.split("|")
        return datetime.fromisoformat(stamp), uuid.UUID(ident)
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise ValueError("invalid cursor") from exc


async def supported_pairs(
    session: AsyncSession,
    *,
    cursor: str | None = None,
    limit: int = 100,
    only_unlocked: bool = False,
) -> SupportedPairsPage:
    """Pairs whose CURRENT cycle is `supported`, oldest support first (keyset pagination).

    `only_unlocked` leaves out pairs already frozen by a recommendation, match or decline
    (Phase 7 generation: they can never yield a new opportunity, so scanning them is waste)."""
    pairs = hooks.PAIRS_VIEW
    stmt = (
        sa.select(
            PairCycleModel.pair_id,
            PairCycleModel.cycle,
            PairCycleModel.support_state,
            PairCycleModel.valid_count,
            PairCycleModel.fits,
            PairCycleModel.confidence,
            PairCycleModel.policy_version,
            PairCycleModel.supported_at,
            pairs.c.status.label("pair_status"),
        )
        .join(
            pairs,
            sa.and_(
                pairs.c.id == PairCycleModel.pair_id,
                pairs.c.evaluation_cycle == PairCycleModel.cycle,
            ),
        )
        .where(
            PairCycleModel.status == "open",
            PairCycleModel.support_state == "supported",
            PairCycleModel.supported_at.is_not(None),
        )
        .order_by(PairCycleModel.supported_at, PairCycleModel.pair_id)
        .limit(limit + 1)
    )
    if only_unlocked:
        stmt = stmt.where(pairs.c.recommendation_lock.is_(None))
    if cursor is not None:
        at, ident = _decode(cursor)
        stmt = stmt.where(
            sa.tuple_(PairCycleModel.supported_at, PairCycleModel.pair_id) > (at, ident)
        )
    rows = (await session.execute(stmt)).all()
    page = rows[:limit]
    members = await hooks.pair_members(session, [r.pair_id for r in page])
    items = [
        SupportedPair(
            pair_id=r.pair_id,
            account_low=members[r.pair_id].account_low,
            account_high=members[r.pair_id].account_high,
            cycle=r.cycle,
            support_state=r.support_state,
            valid_count=r.valid_count,
            fits=r.fits,
            confidence=r.confidence,
            policy_version=r.policy_version,
            supported_at=r.supported_at,
            pair_status=r.pair_status,
        )
        for r in page
        if r.pair_id in members
    ]
    next_cursor = _encode(page[-1].supported_at, page[-1].pair_id) if len(rows) > limit else None
    return SupportedPairsPage(items, next_cursor)


async def contributing_evaluations(
    session: AsyncSession, pair_id: uuid.UUID, cycle: int
) -> list[ContributingEvaluation]:
    """The VALID votes of a pair's cycle, in order (what backs its support; for Phase 10)."""
    rows = await session.execute(
        sa.select(
            EvaluationModel.id,
            EvaluationModel.cupid_account_id,
            EvaluationModel.decision,
            EvaluationModel.created_at,
        )
        .where(
            EvaluationModel.pair_id == pair_id,
            EvaluationModel.cycle == cycle,
            EvaluationModel.status == "valid",
        )
        .order_by(EvaluationModel.created_at, EvaluationModel.id)
    )
    return [
        ContributingEvaluation(r.id, r.cupid_account_id, r.decision, r.created_at)
        for r in rows.all()
    ]


@dataclass(frozen=True, slots=True)
class CycleSupport:
    status: str  # cycle status: open | superseded | expired
    support_state: str
    valid_count: int
    fits: int


async def cycle_support(
    session: AsyncSession, keys: Sequence[tuple[uuid.UUID, int]]
) -> dict[tuple[uuid.UUID, int], CycleSupport]:
    """Current support of exact `(pair_id, cycle)` keys (Phase 7 revalidation). Missing ⇒ absent."""
    wanted = list(dict.fromkeys(keys))
    if not wanted:
        return {}
    rows = await session.execute(
        sa.select(
            PairCycleModel.pair_id,
            PairCycleModel.cycle,
            PairCycleModel.status,
            PairCycleModel.support_state,
            PairCycleModel.valid_count,
            PairCycleModel.fits,
        ).where(sa.tuple_(PairCycleModel.pair_id, PairCycleModel.cycle).in_(wanted))
    )
    return {
        (r.pair_id, r.cycle): CycleSupport(r.status, r.support_state, r.valid_count, r.fits)
        for r in rows.all()
    }


async def supported_pairs_of(
    session: AsyncSession, account_id: uuid.UUID, *, limit: int = 50
) -> list[SupportedPair]:
    """Pairs of ONE person whose current cycle is `supported` (lazy generation, Phase 7)."""
    pairs = hooks.PAIRS_VIEW
    members = await hooks.active_pairs_of(session, account_id)
    if not members:
        return []
    by_id = {m.id: m for m in members}
    rows = (
        await session.execute(
            sa.select(
                PairCycleModel.pair_id,
                PairCycleModel.cycle,
                PairCycleModel.support_state,
                PairCycleModel.valid_count,
                PairCycleModel.fits,
                PairCycleModel.confidence,
                PairCycleModel.policy_version,
                PairCycleModel.supported_at,
                pairs.c.status.label("pair_status"),
            )
            .join(
                pairs,
                sa.and_(
                    pairs.c.id == PairCycleModel.pair_id,
                    pairs.c.evaluation_cycle == PairCycleModel.cycle,
                ),
            )
            .where(
                PairCycleModel.pair_id.in_(sorted(by_id)),
                PairCycleModel.status == "open",
                PairCycleModel.support_state == "supported",
                PairCycleModel.supported_at.is_not(None),
            )
            .order_by(PairCycleModel.supported_at, PairCycleModel.pair_id)
            .limit(limit)
        )
    ).all()
    return [
        SupportedPair(
            pair_id=r.pair_id,
            account_low=by_id[r.pair_id].account_low,
            account_high=by_id[r.pair_id].account_high,
            cycle=r.cycle,
            support_state=r.support_state,
            valid_count=r.valid_count,
            fits=r.fits,
            confidence=r.confidence,
            policy_version=r.policy_version,
            supported_at=r.supported_at,
            pair_status=r.pair_status,
        )
        for r in rows
    ]


async def cupid_supported_pairs(session: AsyncSession, cupid_id: uuid.UUID) -> int:
    """Pair cycles that are `supported` where THIS Cupid has a VALID Flechazo (`fit`) of their own.

    Only the caller's aggregate number leaves this function (Phase 7 «Mi impacto»): never which
    pairs, nor any counter of the pair. Invalidated votes (fraud, deleted account) do not count.
    """
    pairs = (
        sa.select(EvaluationModel.pair_id, EvaluationModel.cycle)
        .join(
            PairCycleModel,
            sa.and_(
                PairCycleModel.pair_id == EvaluationModel.pair_id,
                PairCycleModel.cycle == EvaluationModel.cycle,
            ),
        )
        .where(
            EvaluationModel.cupid_account_id == cupid_id,
            EvaluationModel.decision == "fit",
            EvaluationModel.status == "valid",
            PairCycleModel.support_state == "supported",
        )
        .distinct()
        .subquery()
    )
    return int(await session.scalar(sa.select(sa.func.count()).select_from(pairs)) or 0)
