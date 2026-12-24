"""Read-only facts of chat for the reputation module (Phase 10, contract 10 §2.2).

Participation only: WHO of the two sides wrote at least once, and when the last message was sent.
NEVER reads message bodies, counts or any other content.
"""

import uuid
from collections.abc import Collection
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.infrastructure.models import ConversationModel, MessageModel

_C = ConversationModel


def _wrote(side: str) -> sa.ColumnElement[bool]:
    return sa.exists().where(
        MessageModel.conversation_id == _C.match_id, MessageModel.sender_side == side
    )


async def reciprocal_matches(
    session: AsyncSession, match_ids: Collection[uuid.UUID]
) -> set[uuid.UUID]:
    """The matches in which BOTH sides sent at least one message."""
    if not match_ids:
        return set()
    rows = await session.scalars(
        sa.select(_C.match_id).where(
            _C.match_id.in_(list(match_ids)), _wrote("low"), _wrote("high")
        )
    )
    return set(rows.all())


async def matches_with_messages_since(
    session: AsyncSession, at: datetime, limit: int
) -> list[tuple[uuid.UUID, datetime]]:
    """(match id, last message instant) with a message after `at`, oldest first. At most `limit`,
    plus the ties of the last instant so a timestamp cursor never skips rows."""
    stmt = sa.select(_C.match_id, _C.last_message_at)
    rows = [
        (r.match_id, r.last_message_at)
        for r in (
            await session.execute(
                stmt.where(_C.last_message_at > at)
                .order_by(_C.last_message_at, _C.match_id)
                .limit(limit)
            )
        ).all()
    ]
    if len(rows) == limit:
        seen = {m for m, _ in rows}
        ties = await session.execute(stmt.where(_C.last_message_at == rows[-1][1]))
        rows.extend((r.match_id, r.last_message_at) for r in ties.all() if r.match_id not in seen)
    return rows
