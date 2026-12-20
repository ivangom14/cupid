"""Account-deletion listener of the safety module (Phase 8, data minimisation).

Accounts are tombstoned (never DELETEd), so the `ON DELETE CASCADE` of `user_blocks` never fires:
the blocks the deleted account made, and those made against it, are erased here, inside identity's
transaction. Nobody can interact with a deleted account anyway, so no protection is lost.
Restrictions stay: they are the record of a measure (moderation keeps it for its retention).
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.safety.infrastructure.models import UserBlockModel


class SafetyLifecycle:
    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        await session.execute(
            sa.delete(UserBlockModel).where(
                sa.or_(
                    UserBlockModel.blocker_id == account_id,
                    UserBlockModel.blocked_id == account_id,
                )
            )
        )

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        """Blocks depend on no consent: they survive withdrawing sensitive-data consent."""

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        return False
