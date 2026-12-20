"""Live authorisation of a conversation (ADR 0024 §4). The ONLY path to read or write one.

Not a member (or unknown id) ⇒ 404 `conversation_not_found`, identical in both cases. A member
whose match is not accessible right now (ended, blocked, either account inactive or suspended,
`contact` restricted, consent withdrawn) ⇒ 410 `conversation_unavailable`, without any reason.
Nothing is cached: every call reads the current state in the caller's transaction.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.application.errors import (
    conversation_not_found,
    conversation_unavailable,
)
from cupid_api.modules.chat.application.views import ConversationAccess, ConversationRef
from cupid_api.modules.chat.infrastructure.models import ConversationModel
from cupid_api.modules.connections.application import chat_access
from cupid_api.modules.safety.application import locks


async def authorize_conversation(
    session: AsyncSession, account_id: uuid.UUID, conversation_id: uuid.UUID, now: datetime
) -> ConversationAccess:
    verdicts = await chat_access.authorize_conversations(
        session, account_id, [conversation_id], now
    )
    verdict = verdicts.get(conversation_id)
    if verdict is None:
        raise conversation_not_found()
    if not verdict.accessible:
        raise conversation_unavailable()
    match = verdict.match
    ref = ConversationRef(match.id, match.account_low, match.account_high)
    return ConversationAccess(ref=ref, verdict=verdict, my_side=ref.side_of(account_id))


async def authorize_for_write(
    session: AsyncSession, account_id: uuid.UUID, conversation_id: uuid.UUID, now: datetime
) -> ConversationAccess:
    """For state changes: the SHARED safety lock of the pair first (a concurrent block or measure
    and this write serialise: either it commits first and we see it, or we commit first), then the
    live verdict. Lock order (ADR 0021 §7): safety advisory locks before any row lock."""
    members = await chat_access.match_members(session, account_id, conversation_id)
    if members is None:
        raise conversation_not_found()
    await locks.lock_interaction(session, members[0], members[1], shared=True)
    return await authorize_conversation(session, account_id, conversation_id, now)


async def materialize(session: AsyncSession, ref: ConversationRef, now: datetime) -> None:
    """Idempotent `INSERT ... ON CONFLICT DO NOTHING` of the conversation of an ACTIVE match (the
    match row is the source: same id, same two members). Safe under concurrency."""
    match_row = await chat_access.match_created_at(session, ref.id)
    if match_row is None:  # pragma: no cover - authorised a moment ago
        raise conversation_unavailable()
    await session.execute(
        pg_insert(ConversationModel)
        .values(
            match_id=ref.id,
            account_low=ref.account_low,
            account_high=ref.account_high,
            created_at=match_row,
            last_activity_at=match_row,
        )
        .on_conflict_do_nothing()
    )


async def materialize_active(session: AsyncSession, refs: list[chat_access.MatchRef]) -> None:
    """All conversations of the caller's active matches in one statement (listing)."""
    if not refs:
        return
    await session.execute(
        pg_insert(ConversationModel)
        .values(
            [
                {
                    "match_id": r.match_id,
                    "account_low": r.account_low,
                    "account_high": r.account_high,
                    "created_at": r.created_at,
                    "last_activity_at": r.created_at,
                }
                for r in refs
            ]
        )
        .on_conflict_do_nothing()
    )


async def conversation_row(
    session: AsyncSession, conversation_id: uuid.UUID, *, lock: bool = False
) -> ConversationModel | None:
    stmt = (
        sa.select(ConversationModel)
        .where(ConversationModel.match_id == conversation_id)
        .execution_options(populate_existing=True)
    )
    if lock:
        stmt = stmt.with_for_update()
    return await session.scalar(stmt)
