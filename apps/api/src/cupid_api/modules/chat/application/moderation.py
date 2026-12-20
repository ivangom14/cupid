"""What chat gives moderation (contract 09 §6, ADR 0022 §6): the evidence of a reported message.

ONLY the reported message is captured: never the conversation history, neighbouring messages or
the other messages of the sender. The reporter must be a member and the message must be the OTHER
person's (nobody reports their own words).
"""

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.infrastructure.models import ConversationModel, MessageModel


async def message_evidence(
    session: AsyncSession, reporter_id: uuid.UUID, message_id: uuid.UUID
) -> dict[str, Any] | None:
    """`{messageId, seq, sentAt, body}` of a message the OTHER member sent in a conversation of
    `reporter_id`; None for anything else (unknown, someone else's conversation, own message)."""
    row = (
        await session.execute(
            sa.select(
                MessageModel.id,
                MessageModel.seq,
                MessageModel.created_at,
                MessageModel.body,
                MessageModel.sender_side,
                ConversationModel.account_low,
                ConversationModel.account_high,
            )
            .join(ConversationModel, ConversationModel.match_id == MessageModel.conversation_id)
            .where(MessageModel.id == message_id)
        )
    ).one_or_none()
    if row is None or reporter_id not in (row.account_low, row.account_high):
        return None
    my_side = "low" if row.account_low == reporter_id else "high"
    if row.sender_side == my_side:
        return None
    return {
        "messageId": str(row.id),
        "seq": row.seq,
        "sentAt": row.created_at.isoformat(),
        "body": row.body,
    }
