"""Identity lifecycle listener of reputation (ADR 0025 §7). Runs BEFORE connections' (it needs
the opportunities that one erases). Same transaction as the deletion: no commit, idempotent.

The deleted account's reputation, badges, anomalies, queue, history, ranking entries and private
feedback are erased; the Cupids who recommended them are queued for recalculation. The ledger
(ids and codes only) is kept until its retention purge.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application import reputation_facts as connection_facts
from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.reputation.application import store
from cupid_api.modules.reputation.infrastructure.models import FeedbackModel
from cupid_api.modules.safety.domain.policy import AccountSafety


class ReputationLifecycle:
    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        affected = await connection_facts.cupids_affected_by_account(session, account_id)
        await store.mark_dirty(session, affected - {account_id}, "account_deleted", now)
        for match_id, side in await connection_facts.matches_of(session, account_id):
            await session.execute(
                sa.delete(FeedbackModel).where(
                    FeedbackModel.match_id == match_id, FeedbackModel.side == side
                )
            )
        await store.purge_cupid(session, account_id)

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        """Reputation depends on no consent of its own; connections' events are captured."""

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        return False


class ReputationSafetyListener:
    """A restriction applied, lifted or expired queues the Cupid at once (C-09), so freezing or
    unfreezing does not wait for the daily sweep. Blocks change no score: nothing to do."""

    async def on_block(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None:
        return None

    async def on_unblock(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None:
        return None

    async def on_restriction_changed(
        self, session: AsyncSession, account_id: uuid.UUID, safety: AccountSafety, now: datetime
    ) -> None:
        await store.mark_dirty(session, [account_id], "restriction_changed", now)
