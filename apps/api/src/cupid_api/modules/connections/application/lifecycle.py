"""Identity lifecycle listener of connections (ADR 0020 §9). OWNER: subagent B.

Registered BEFORE matchmaking's (it needs the pairs matchmaking erases on account deletion) and
before evaluations'. Runs in the identity transaction: no commit, idempotent, no slow I/O.

* Account deleted: its open opportunities are closed and every non-matched opportunity of the
  person is DELETED with its participations and evidence (no connection ever existed: no trace).
  Its matches become `unavailable` (`account_deleted`) and stay as a historical fact; its own
  decisions, its evidence as a Cupid and its operations are erased.
* `sensitive_profile_data` withdrawn: its open opportunities are invalidated and its active
  matches finished (`consent_withdrawn`). Ordinary profile changes never touch a match.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.events import EventKind, emit
from cupid_api.modules.connections.application.revalidation import (
    close_opportunity,
    lock_opportunities,
)
from cupid_api.modules.connections.domain.rules import (
    CloseReason,
    MatchEndReason,
    MatchStatus,
    OpportunityStatus,
)
from cupid_api.modules.connections.infrastructure.models import (
    EvidenceModel,
    MatchModel,
    OperationModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.identity.domain.vocabulary import ConsentKind


def _of(account_id: uuid.UUID) -> sa.ColumnElement[bool]:
    return sa.or_(
        OpportunityModel.account_low == account_id, OpportunityModel.account_high == account_id
    )


async def _opportunity_ids(
    session: AsyncSession, account_id: uuid.UUID, *, open_only: bool
) -> list[uuid.UUID]:
    stmt = sa.select(OpportunityModel.id).where(_of(account_id))
    if open_only:
        stmt = stmt.where(OpportunityModel.status == OpportunityStatus.OPEN.value)
    else:
        stmt = stmt.where(OpportunityModel.status != OpportunityStatus.MATCHED.value)
    return sorted((await session.scalars(stmt)).all())


async def _close_open(
    session: AsyncSession, account_id: uuid.UUID, reason: str, now: datetime
) -> None:
    ids = await _opportunity_ids(session, account_id, open_only=True)
    locked = await lock_opportunities(session, ids)
    for opp_id in sorted(locked):
        await close_opportunity(
            session, locked[opp_id], CloseReason.INVALIDATED, now, invalid_reason=reason
        )


async def _lock_matches(session: AsyncSession, account_id: uuid.UUID) -> list[MatchModel]:
    rows = await session.scalars(
        sa.select(MatchModel)
        .where(sa.or_(MatchModel.account_low == account_id, MatchModel.account_high == account_id))
        .order_by(MatchModel.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return list(rows.all())


class ConnectionsLifecycle:
    def __init__(self, ctx: ConnectionsContext) -> None:
        self._ctx = ctx

    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        await _close_open(session, account_id, "account_deleted", now)
        # Not matched ⇒ no connection ever existed: erase them with participations and evidence.
        doomed = await _opportunity_ids(session, account_id, open_only=False)
        if doomed:
            await session.execute(
                sa.delete(OpportunityModel)
                .where(OpportunityModel.id.in_(doomed))
                .execution_options(synchronize_session=False)
            )
        for match in await _lock_matches(session, account_id):
            if match.status == MatchStatus.UNAVAILABLE.value:
                continue
            match.status = MatchStatus.UNAVAILABLE.value
            match.end_reason = MatchEndReason.ACCOUNT_DELETED.value
            match.ended_at = match.ended_at or now
            emit(session, EventKind.MATCH_UNAVAILABLE, now, match_id=match.id)
        await session.execute(
            sa.delete(ParticipantModel)
            .where(ParticipantModel.account_id == account_id)
            .execution_options(synchronize_session=False)
        )
        await session.execute(
            sa.delete(EvidenceModel)
            .where(EvidenceModel.cupid_account_id == account_id)
            .execution_options(synchronize_session=False)
        )
        await session.execute(
            sa.delete(OperationModel)
            .where(OperationModel.account_id == account_id)
            .execution_options(synchronize_session=False)
        )
        await session.flush()

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        if kind != ConsentKind.SENSITIVE_PROFILE_DATA or granted:
            return
        await _close_open(session, account_id, "consent_withdrawn", now)
        for match in await _lock_matches(session, account_id):
            if match.status != MatchStatus.ACTIVE.value:
                continue
            match.status = MatchStatus.ENDED.value
            match.end_reason = MatchEndReason.CONSENT_WITHDRAWN.value
            match.ended_at = now  # `ended_by` stays NULL: nobody "ended" it
            emit(session, EventKind.MATCH_ENDED, now, match_id=match.id)
        await session.flush()

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        return False
