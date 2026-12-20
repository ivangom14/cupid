"""Counter reconciliation: the unread counters and `last_seq` are derived data, always
recomputable from the messages and the read cursors (`make`-less: a library function for tests,
maintenance and any future CLI)."""

import uuid

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

_SQL = """
WITH real AS (
    SELECT c.match_id,
           COALESCE(MAX(m.seq), 0) AS last_seq,
           COUNT(*) FILTER (WHERE m.sender_side = 'high' AND m.seq > c.low_read_seq) AS low_unread,
           COUNT(*) FILTER (WHERE m.sender_side = 'low' AND m.seq > c.high_read_seq) AS high_unread
    FROM chat_conversations c
    LEFT JOIN chat_messages m ON m.conversation_id = c.match_id
    {where}
    GROUP BY c.match_id, c.low_read_seq, c.high_read_seq
)
UPDATE chat_conversations c
SET last_seq = r.last_seq, low_unread = r.low_unread, high_unread = r.high_unread
FROM real r
WHERE c.match_id = r.match_id
  AND (c.last_seq <> r.last_seq OR c.low_unread <> r.low_unread OR c.high_unread <> r.high_unread)
"""


async def reconcile_counters(
    session: AsyncSession, conversation_id: uuid.UUID | None = None
) -> int:
    """Rewrite the counters that differ from the truth; returns how many conversations changed.
    Does not commit."""
    where = "WHERE c.match_id = :id" if conversation_id is not None else ""
    result = await session.execute(
        sa.text(_SQL.format(where=where)),
        {"id": conversation_id} if conversation_id is not None else {},
    )
    return int(getattr(result, "rowcount", 0) or 0)
