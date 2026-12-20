"""Read state (contract 09 §3): a monotonic cursor per side; the reader's unread counter is the
number of messages of the OTHER side after it. Only moves forward and is written only if it moves.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.application import notify
from cupid_api.modules.chat.application.authorization import (
    authorize_for_write,
    conversation_row,
    materialize,
)
from cupid_api.modules.chat.application.context import ChatContext
from cupid_api.modules.chat.application.conversations import state_of
from cupid_api.modules.chat.application.errors import conversation_unavailable
from cupid_api.modules.chat.application.views import ReadResult
from cupid_api.modules.chat.domain.reading import advance_read
from cupid_api.modules.chat.infrastructure.models import ConversationModel, MessageModel

_C = ConversationModel
_M = MessageModel


async def mark_read(
    session: AsyncSession,
    ctx: ChatContext,
    account_id: uuid.UUID,
    conversation_id: uuid.UUID,
    up_to_seq: int,
    now: datetime,
) -> ReadResult:
    """Idempotent; never moves back; writes NOTHING when the cursor does not change. Callers
    (HTTP, WebSocket) must only send it for messages the person has actually been able to see."""
    try:
        access = await authorize_for_write(session, account_id, conversation_id, now)
        await materialize(session, access.ref, now)
        row = await conversation_row(session, conversation_id)
        if row is None:  # pragma: no cover - materialised above
            raise conversation_unavailable()
        state = state_of(row, account_id)
        target = advance_read(state.my_read_seq, up_to_seq, state.last_seq)
        if target == state.my_read_seq:
            await session.rollback()
            return ReadResult(access.ref, state.my_read_seq, state.unread_count, changed=False)
        # Lock first, THEN count: a send committed while we waited is included.
        locked = await conversation_row(session, conversation_id, lock=True)
        if locked is None:  # pragma: no cover
            raise conversation_unavailable()
        mine = state_of(locked, account_id)
        target = advance_read(mine.my_read_seq, up_to_seq, mine.last_seq)
        if target == mine.my_read_seq:
            await session.rollback()
            return ReadResult(access.ref, mine.my_read_seq, mine.unread_count, changed=False)
        other = "high" if access.my_side == "low" else "low"
        unread = int(
            await session.scalar(
                sa.select(sa.func.count()).where(
                    _M.conversation_id == conversation_id,
                    _M.sender_side == other,
                    _M.seq > target,
                )
            )
            or 0
        )
        await session.execute(
            sa.update(_C)
            .where(_C.match_id == conversation_id)
            .values({f"{access.my_side}_read_seq": target, f"{access.my_side}_unread": unread})
            .execution_options(synchronize_session=False)
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    await notify.read_updated(ctx, access.ref, account_id, target, unread)
    return ReadResult(access.ref, target, unread, changed=True)
