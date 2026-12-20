"""How chat takes part in the central safety policy (Phase 8, contract 09 §6).

`ChatTargetResolver` resolves the handles `conversation` (= my match id) and `message` (a message
THE OTHER person sent me) into the person behind them, for a block or a report. Reachable while
the chat is accessible (`live`) and for `RECENT_INTERACTION_WINDOW` after its match ended; a
restricted/inactive-but-active match stays reachable (not `live`). Anything else (unknown, someone
else's, my own message, too old) resolves to nothing: the same 404.

Blocking from a chat needs no extra listener: it ends the match (connections' listener) and the
conversation becomes unavailable for good.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.infrastructure.models import ConversationModel, MessageModel
from cupid_api.modules.connections.application import chat_access
from cupid_api.modules.connections.domain.rules import MatchStatus
from cupid_api.modules.safety.application.ports import (
    RECENT_INTERACTION_WINDOW,
    ResolvedTarget,
    TargetRef,
)
from cupid_api.modules.safety.domain.vocabulary import BlockSource, TargetKind


class ChatTargetResolver:
    kinds = frozenset({TargetKind.CONVERSATION, TargetKind.MESSAGE})

    async def resolve(
        self, session: AsyncSession, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> ResolvedTarget | None:
        conversation_id: uuid.UUID | None
        if ref.kind is TargetKind.CONVERSATION:
            conversation_id = ref.id
        elif ref.kind is TargetKind.MESSAGE:
            conversation_id = await self._conversation_of_foreign_message(session, actor_id, ref.id)
        else:
            return None
        if conversation_id is None:
            return None
        verdict = (
            await chat_access.authorize_conversations(session, actor_id, [conversation_id], now)
        ).get(conversation_id)
        if verdict is None:
            return None
        match = verdict.match
        if match.status != MatchStatus.ACTIVE.value:
            finished = match.ended_at or match.created_at
            if now - finished > RECENT_INTERACTION_WINDOW:
                return None
        return ResolvedTarget(
            account_id=verdict.other_id,
            kind=ref.kind,
            interaction_id=ref.id,
            live=verdict.accessible,
            source=BlockSource.CONNECTION,
        )

    @staticmethod
    async def _conversation_of_foreign_message(
        session: AsyncSession, actor_id: uuid.UUID, message_id: uuid.UUID
    ) -> uuid.UUID | None:
        row = (
            await session.execute(
                sa.select(
                    MessageModel.conversation_id,
                    MessageModel.sender_side,
                    ConversationModel.account_low,
                )
                .join(ConversationModel, ConversationModel.match_id == MessageModel.conversation_id)
                .where(
                    MessageModel.id == message_id,
                    sa.or_(
                        ConversationModel.account_low == actor_id,
                        ConversationModel.account_high == actor_id,
                    ),
                )
            )
        ).one_or_none()
        if row is None:
            return None
        my_side = "low" if row.account_low == actor_id else "high"
        return None if row.sender_side == my_side else row.conversation_id

    async def release(
        self, session: AsyncSession, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> None:
        """Nothing to leave: the block already ended the match (and with it the conversation)."""
