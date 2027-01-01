"""The requester's chat data (Phase 15): the messages they SENT, with their text.

Received messages are the other person's data: only how many there are per conversation.
The text goes into the download only; it is never logged.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.infrastructure.models import ConversationModel, MessageModel
from cupid_api.modules.identity.application.privacy_facts import capped


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    c, m = ConversationModel, MessageModel
    member = sa.or_(c.account_low == account_id, c.account_high == account_id)
    own_side = sa.case((c.account_low == account_id, "low"), else_="high")
    sent, cut_sent = await capped(
        session,
        sa.select(m.conversation_id, m.seq, m.body, m.created_at)
        .join(c, c.match_id == m.conversation_id)
        .where(member, m.sender_side == own_side)
        .order_by(m.conversation_id, m.seq),
    )
    conversations, cut_conversations = await capped(
        session,
        sa.select(
            c.match_id,
            c.created_at,
            sa.func.count(m.id).filter(m.sender_side != own_side).label("received"),
        )
        .outerjoin(m, m.conversation_id == c.match_id)
        .where(member)
        .group_by(c.match_id)
        .order_by(c.created_at, c.match_id),
    )
    return {
        "conversations": [
            {"id": r.match_id, "createdAt": r.created_at, "receivedMessageCount": r.received}
            for r in conversations
        ],
        "sentMessages": [
            {
                "conversationId": r.conversation_id,
                "seq": r.seq,
                "body": r.body,
                "sentAt": r.created_at,
            }
            for r in sent
        ],
        "note": "Los mensajes recibidos no se incluyen: son datos de la otra persona.",
        "truncated": cut_sent or cut_conversations,
    }
