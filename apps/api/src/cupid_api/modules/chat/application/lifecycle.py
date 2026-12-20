"""Identity lifecycle listener of chat (ADR 0024 §7). Runs inside the identity transaction: no
commit, idempotent, no slow I/O.

* Account deleted: every conversation of the person is deleted (messages cascade), BOTH sides:
  nobody can reach it again. Evidence already captured by reports follows moderation retention.
* Consent withdrawn: nothing here; connections ends the matches (`consent_withdrawn`) and the
  conversation becomes unavailable through the live authorisation.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.infrastructure.models import ConversationModel
from cupid_api.modules.identity.domain.vocabulary import ConsentKind


class ChatLifecycle:
    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        await session.execute(
            sa.delete(ConversationModel)
            .where(
                sa.or_(
                    ConversationModel.account_low == account_id,
                    ConversationModel.account_high == account_id,
                )
            )
            .execution_options(synchronize_session=False)
        )

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        """Chat depends on no consent of its own (connections ends the matches)."""

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        return False  # no files
