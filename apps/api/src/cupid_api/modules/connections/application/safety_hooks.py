"""How connections takes part in the central safety policy (Phase 8, ADR 0021).

* `ConnectionTargetResolver`: the person behind one of MY recommendations or matches, for a block
  or a report. Reachable while the interaction is live and for `RECENT_INTERACTION_WINDOW` after it
  ended; anything else (unknown, someone else's, too old) resolves to nothing: the same 404.
* `ConnectionsSafetyListener.on_block`: the open opportunity between the two people is closed
  (`invalidated`, never recoverable: the opportunity is `closed`, so undo/recover answer 410) and
  an active match ends for good (`end_reason='safety'`; `UNIQUE(account_low, account_high)` means
  it is never recreated). Restrictions need no write: opportunities pause and matches show
  `restricted` from the live policy, and both come back when the measure ends.

Lock order inside the safety transaction: opportunity -> participations -> match -> pair.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.events import EventKind, emit
from cupid_api.modules.connections.application.revalidation import (
    close_opportunity,
    lock_opportunities,
    participants_of,
)
from cupid_api.modules.connections.domain.rules import (
    CloseReason,
    MatchEndReason,
    MatchStatus,
    OpportunityStatus,
)
from cupid_api.modules.connections.infrastructure.models import (
    MatchModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.safety.application.ports import (
    RECENT_INTERACTION_WINDOW,
    ResolvedTarget,
    TargetRef,
)
from cupid_api.modules.safety.domain.policy import AccountSafety
from cupid_api.modules.safety.domain.vocabulary import BlockSource, TargetKind

REASON_SAFETY = "safety"


class ConnectionTargetResolver:
    kinds = frozenset({TargetKind.RECOMMENDATION, TargetKind.MATCH})

    async def resolve(
        self, session: AsyncSession, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> ResolvedTarget | None:
        if ref.kind is TargetKind.RECOMMENDATION:
            return await self._recommendation(session, actor_id, ref.id, now)
        if ref.kind is TargetKind.MATCH:
            return await self._match(session, actor_id, ref.id, now)
        return None

    @staticmethod
    async def _recommendation(
        session: AsyncSession, actor_id: uuid.UUID, handle: uuid.UUID, now: datetime
    ) -> ResolvedTarget | None:
        row = (
            await session.execute(
                sa.select(
                    ParticipantModel.other_account_id,
                    OpportunityModel.status,
                    OpportunityModel.expires_at,
                    OpportunityModel.closed_at,
                    OpportunityModel.matched_at,
                )
                .join(OpportunityModel, OpportunityModel.id == ParticipantModel.opportunity_id)
                .where(ParticipantModel.id == handle, ParticipantModel.account_id == actor_id)
            )
        ).one_or_none()
        if row is None:
            return None
        live = row.status == OpportunityStatus.OPEN.value and row.expires_at > now
        finished = row.closed_at or row.matched_at or row.expires_at
        if not live and now - finished > RECENT_INTERACTION_WINDOW:
            return None
        return ResolvedTarget(
            account_id=row.other_account_id,
            kind=TargetKind.RECOMMENDATION,
            interaction_id=handle,
            live=live,
            source=BlockSource.RECOMMENDATION,
        )

    @staticmethod
    async def _match(
        session: AsyncSession, actor_id: uuid.UUID, handle: uuid.UUID, now: datetime
    ) -> ResolvedTarget | None:
        row = (
            await session.execute(
                sa.select(
                    MatchModel.account_low,
                    MatchModel.account_high,
                    MatchModel.status,
                    MatchModel.created_at,
                    MatchModel.ended_at,
                ).where(
                    MatchModel.id == handle,
                    sa.or_(MatchModel.account_low == actor_id, MatchModel.account_high == actor_id),
                )
            )
        ).one_or_none()
        if row is None:
            return None
        live = row.status == MatchStatus.ACTIVE.value
        finished = row.ended_at or row.created_at
        if not live and now - finished > RECENT_INTERACTION_WINDOW:
            return None
        other = row.account_high if row.account_low == actor_id else row.account_low
        return ResolvedTarget(
            account_id=other,
            kind=TargetKind.MATCH,
            interaction_id=handle,
            live=live,
            source=BlockSource.CONNECTION,
        )

    async def release(
        self, session: AsyncSession, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> None:
        """Nothing to leave: the listener already closed the opportunity / ended the match."""


class ConnectionsSafetyListener:
    async def on_block(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None:
        low, high = sorted((blocker, blocked))
        open_ids = list(
            (
                await session.scalars(
                    sa.select(OpportunityModel.id)
                    .where(
                        OpportunityModel.account_low == low,
                        OpportunityModel.account_high == high,
                        OpportunityModel.status == OpportunityStatus.OPEN.value,
                    )
                    .order_by(OpportunityModel.id)
                )
            ).all()
        )
        locked = await lock_opportunities(session, open_ids)
        if locked:
            await participants_of(session, sorted(locked), lock=True)
        match = await session.scalar(
            sa.select(MatchModel)
            .where(
                MatchModel.account_low == low,
                MatchModel.account_high == high,
                MatchModel.status == MatchStatus.ACTIVE.value,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        for opportunity_id in sorted(locked):
            await close_opportunity(
                session,
                locked[opportunity_id],
                CloseReason.INVALIDATED,
                now,
                invalid_reason=REASON_SAFETY,
            )
        if match is not None:
            match.status = MatchStatus.ENDED.value
            match.end_reason = MatchEndReason.SAFETY.value
            match.ended_at = now
            match.ended_by = blocker  # audit only: no route ever returns it
            emit(session, EventKind.MATCH_ENDED, now, match_id=match.id)
            await session.flush()

    async def on_unblock(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None:
        """Nothing is restored: neither opportunities nor matches (ADR 0021 §6.5)."""

    async def on_restriction_changed(
        self, session: AsyncSession, account_id: uuid.UUID, safety: AccountSafety, now: datetime
    ) -> None:
        """No write: pauses and `restricted` matches come from the live policy and revert by
        themselves when the measure is lifted or expires. Closed opportunities stay closed."""
