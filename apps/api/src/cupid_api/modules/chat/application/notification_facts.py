"""Read-only facts of chat for the notifications module (Phase 12, contract 12 §2.2).

Read cursors, counters and instants only. NEVER reads message bodies; of the messages table it
only reads the SIDE of the latest message (so that one's own message never notifies).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.infrastructure.models import ConversationModel, MessageModel

_C = ConversationModel
_M = MessageModel


@dataclass(frozen=True, slots=True)
class UnreadConversation:
    match_id: uuid.UUID
    recipient_id: uuid.UUID
    last_seq: int
    unread: int
    read_seq: int
    last_message_at: datetime


@dataclass(frozen=True, slots=True)
class ConversationState:
    read_seq: int
    unread: int
    last_seq: int


async def unread_since(
    session: AsyncSession,
    since: datetime,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
) -> tuple[list[UnreadConversation], tuple[datetime, uuid.UUID] | None]:
    """Recipients with unread messages in conversations with a message after `since`. A page of
    conversations (keyset by `(last_message_at, match_id)`); the second value is the next key
    (None when there are no more). The side that sent the latest message is never a recipient."""
    stmt = (
        sa.select(_C, _M.sender_side)
        .join(_M, sa.and_(_M.conversation_id == _C.match_id, _M.seq == _C.last_seq))
        .where(_C.last_message_at > since)
        .order_by(_C.last_message_at, _C.match_id)
        .limit(limit)
    )
    if after is not None:
        stmt = stmt.where(sa.tuple_(_C.last_message_at, _C.match_id) > sa.tuple_(*after))
    rows = (await session.execute(stmt.execution_options(populate_existing=True))).all()
    out: list[UnreadConversation] = []
    for conversation, sender_side in rows:
        for side, account_id, unread, read_seq in (
            (
                "low",
                conversation.account_low,
                conversation.low_unread,
                conversation.low_read_seq,
            ),
            (
                "high",
                conversation.account_high,
                conversation.high_unread,
                conversation.high_read_seq,
            ),
        ):
            if side == sender_side or unread <= 0:
                continue
            out.append(
                UnreadConversation(
                    conversation.match_id,
                    account_id,
                    conversation.last_seq,
                    unread,
                    read_seq,
                    conversation.last_message_at or since,  # never None (filtered above)
                )
            )
    if len(rows) < limit:
        return out, None
    last = rows[-1][0]
    return out, (last.last_message_at or since, last.match_id)


async def conversation_state(
    session: AsyncSession, recipient_id: uuid.UUID, match_id: uuid.UUID
) -> ConversationState | None:
    """The recipient's current read cursor and unread counter (None: not their conversation)."""
    row = (
        await session.execute(
            sa.select(
                _C.account_low,
                _C.account_high,
                _C.low_read_seq,
                _C.high_read_seq,
                _C.low_unread,
                _C.high_unread,
                _C.last_seq,
            ).where(_C.match_id == match_id)
        )
    ).one_or_none()
    if row is None:
        return None
    if recipient_id == row.account_low:
        return ConversationState(row.low_read_seq, row.low_unread, row.last_seq)
    if recipient_id == row.account_high:
        return ConversationState(row.high_read_seq, row.high_unread, row.last_seq)
    return None
