"""How matchmaking takes part in the central safety policy (Phase 8, ADR 0021).

* `AssignmentTargetResolver`: the person behind «assignment + side» for a Cupid who blocks or
  reports from a pair. The side `a|b` follows the presentation order of the assignment
  (`slot_order`: first/second), so the canonical id order never leaks.
* `MatchmakingSafetyListener`: effects of blocks and restrictions, inside the safety transaction.
  Only the resources of the accounts involved are touched; votes are never deleted.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.matchmaking.application.assignment import slot_order
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.pairs import (
    OPEN_STATUSES,
    close_with_slots,
    invalidate_pairs,
)
from cupid_api.modules.matchmaking.application.sync import refresh_candidate
from cupid_api.modules.matchmaking.infrastructure.models import AssignmentModel, PairModel
from cupid_api.modules.safety.application.events import emit
from cupid_api.modules.safety.application.ports import (
    RECENT_INTERACTION_WINDOW,
    ResolvedTarget,
    TargetRef,
)
from cupid_api.modules.safety.domain.policy import AccountSafety
from cupid_api.modules.safety.domain.vocabulary import (
    BlockSource,
    Capability,
    SafetyEventKind,
    TargetKind,
)

REASON_SAFETY_EXIT = "safety_exit"  # status `released`: the Cupid left the pair WITHOUT a vote
REASON_BLOCKED = "blocked"
REASON_RESTRICTED = "safety_restricted"


class AssignmentTargetResolver:
    kinds = frozenset({TargetKind.ASSIGNMENT_MEMBER})

    def __init__(self, ctx: MatchmakingContext) -> None:
        self._ctx = ctx

    async def resolve(
        self, session: AsyncSession, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> ResolvedTarget | None:
        if ref.side not in ("a", "b"):
            return None
        row = (
            await session.execute(
                sa.select(
                    AssignmentModel.id,
                    AssignmentModel.status,
                    AssignmentModel.expires_at,
                    AssignmentModel.closed_at,
                    AssignmentModel.assigned_at,
                    PairModel.account_low,
                    PairModel.account_high,
                )
                .join(PairModel, PairModel.id == AssignmentModel.pair_id)
                .where(AssignmentModel.id == ref.id, AssignmentModel.cupid_account_id == actor_id)
            )
        ).one_or_none()
        if row is None:
            return None
        is_open = row.status in OPEN_STATUSES and row.expires_at > now
        # Finished assignments (completed, expired, released...) stay reachable for the window.
        ended = row.closed_at or (row.expires_at if row.status in OPEN_STATUSES else None)
        if not is_open and (ended is None or now - ended > RECENT_INTERACTION_WINDOW):
            return None
        first, second = slot_order(row.id, row.account_low, row.account_high)
        member = first if ref.side == "a" else second
        return ResolvedTarget(
            account_id=member,
            kind=TargetKind.ASSIGNMENT_MEMBER,
            interaction_id=row.id,
            live=is_open,
            source=BlockSource.CUPID_PAIR,
        )

    async def release(
        self, session: AsyncSession, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> None:
        """The Cupid leaves the pair WITHOUT voting (`released`/`safety_exit`, plazas returned)."""
        closed = await close_with_slots(
            session,
            now=now,
            status="released",
            reason=REASON_SAFETY_EXIT,
            period_days=self._ctx.config.exposure_period_days,
            cupid_id=actor_id,
            assignment_ids=[ref.id],
        )
        if closed:
            emit(session, SafetyEventKind.SAFETY_EXIT, now, account_id=actor_id, subject_id=ref.id)


async def _open_with_member(
    session: AsyncSession, cupid_id: uuid.UUID, member: uuid.UUID
) -> list[uuid.UUID]:
    rows = await session.scalars(
        sa.select(AssignmentModel.id)
        .join(PairModel, PairModel.id == AssignmentModel.pair_id)
        .where(
            AssignmentModel.cupid_account_id == cupid_id,
            AssignmentModel.status.in_(OPEN_STATUSES),
            sa.or_(PairModel.account_low == member, PairModel.account_high == member),
        )
        .order_by(AssignmentModel.id)
    )
    return list(rows.all())


class MatchmakingSafetyListener:
    def __init__(self, ctx: MatchmakingContext) -> None:
        self._ctx = ctx

    async def on_block(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None:
        period = self._ctx.config.exposure_period_days
        # 1. Each Cupid stops seeing pairs that contain the other person (no votes are touched).
        mine = await _open_with_member(session, blocker, blocked)
        if mine:
            await close_with_slots(
                session,
                now=now,
                status="released",
                reason=REASON_SAFETY_EXIT,
                period_days=period,
                cupid_id=blocker,
                assignment_ids=mine,
            )
            for assignment_id in mine:
                emit(
                    session,
                    SafetyEventKind.SAFETY_EXIT,
                    now,
                    account_id=blocker,
                    subject_id=assignment_id,
                )
        theirs = await _open_with_member(session, blocked, blocker)
        if theirs:
            await close_with_slots(
                session,
                now=now,
                status="invalidated",
                reason=REASON_BLOCKED,
                period_days=period,
                cupid_id=blocked,
                assignment_ids=theirs,
            )
        # 2. The pair of the two people is never evaluated again (and no new one is searched).
        low, high = sorted((blocker, blocked))
        pair_id = await session.scalar(
            sa.select(PairModel.id).where(
                PairModel.account_low == low,
                PairModel.account_high == high,
                PairModel.status == "active",
            )
        )
        if pair_id is not None:
            await invalidate_pairs(session, {pair_id: REASON_BLOCKED}, now)

    async def on_unblock(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None:
        """Nothing is restored: the pair and the assignments stay closed."""

    async def on_restriction_changed(
        self, session: AsyncSession, account_id: uuid.UUID, safety: AccountSafety, now: datetime
    ) -> None:
        # Candidate index and pairs: `refresh_candidate` reads the (new) safety state through
        # `candidate_facts`, so it removes (and invalidates the pairs of) a person without
        # `discover` and brings them back when it returns.
        await refresh_candidate(session, self._ctx, account_id, now)
        if not safety.allows(Capability.EVALUATE):
            await close_with_slots(
                session,
                now=now,
                status="withdrawn",
                reason=REASON_RESTRICTED,
                period_days=self._ctx.config.exposure_period_days,
                cupid_id=account_id,
            )
