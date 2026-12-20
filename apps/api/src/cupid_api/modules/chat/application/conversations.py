"""Reading conversations: list, unread summary, detail (contract 09 §4).

Every result is authorised LIVE (`authorize_matches`) and the other person is projected live.
Conversations materialise idempotently from the caller's ACTIVE matches (the match row is the
only source; this module never creates or changes a match).
"""

import base64
import binascii
import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.application.authorization import (
    authorize_conversation,
    conversation_row,
    materialize,
    materialize_active,
)
from cupid_api.modules.chat.application.context import ChatContext
from cupid_api.modules.chat.application.errors import conversation_unavailable
from cupid_api.modules.chat.application.views import (
    ConversationItem,
    ConversationPageResult,
    ConversationRef,
    ConversationState,
    MessageView,
    Side,
    UnreadSummary,
)
from cupid_api.modules.chat.infrastructure.models import ConversationModel, MessageModel
from cupid_api.modules.connections.application import chat_access
from cupid_api.modules.connections.domain.rules import MatchStatus
from cupid_api.modules.connections.infrastructure.models import MatchModel

_C = ConversationModel


def encode_cursor(at: datetime, conversation_id: uuid.UUID) -> str:
    raw = f"{at.astimezone(UTC).isoformat()}|{conversation_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID] | None:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        stamp, ident = raw.split("|")
        return datetime.fromisoformat(stamp), uuid.UUID(ident)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return None


def side_of(row: ConversationModel, account_id: uuid.UUID) -> Side:
    return "low" if row.account_low == account_id else "high"


def state_of(row: ConversationModel, account_id: uuid.UUID) -> ConversationState:
    low = row.account_low == account_id
    return ConversationState(
        ref=ConversationRef(row.match_id, row.account_low, row.account_high),
        created_at=row.created_at,
        last_seq=row.last_seq,
        my_side="low" if low else "high",
        my_read_seq=row.low_read_seq if low else row.high_read_seq,
        other_read_seq=row.high_read_seq if low else row.low_read_seq,
        unread_count=row.low_unread if low else row.high_unread,
        last_activity_at=row.last_activity_at,
    )


def to_view(row: MessageModel) -> MessageView:
    return MessageView(
        id=row.id,
        conversation_id=row.conversation_id,
        seq=row.seq,
        sender_side="low" if row.sender_side == "low" else "high",
        body=row.body,
        created_at=row.created_at,
        client_message_id=row.client_message_id,
    )


async def _last_messages(
    session: AsyncSession, rows: list[ConversationModel]
) -> dict[uuid.UUID, MessageView]:
    keys = [(r.match_id, r.last_seq) for r in rows if r.last_seq > 0]
    if not keys:
        return {}
    found = (
        await session.scalars(
            sa.select(MessageModel).where(
                sa.tuple_(MessageModel.conversation_id, MessageModel.seq).in_(keys)
            )
        )
    ).all()
    return {m.conversation_id: to_view(m) for m in found}


async def list_conversations(
    session: AsyncSession,
    ctx: ChatContext,
    account_id: uuid.UUID,
    cursor: str | None,
    limit: int,
    now: datetime,
) -> ConversationPageResult:
    """ACCESSIBLE conversations of the caller, most recent activity first (keyset on
    `(last_activity_at, match_id)`). Materialises those of their active matches first."""
    await materialize_active(session, await chat_access.active_match_refs(session, account_id))
    await session.commit()
    after = decode_cursor(cursor) if cursor else None
    mine = sa.or_(_C.account_low == account_id, _C.account_high == account_id)
    kept: list[tuple[ConversationModel, ConversationItem]] = []
    chunk = max(limit * 2, 20)
    while len(kept) <= limit:
        stmt = (
            sa.select(_C)
            .join(MatchModel, MatchModel.id == _C.match_id)
            .where(mine, MatchModel.status == MatchStatus.ACTIVE.value)
            .order_by(_C.last_activity_at.desc(), _C.match_id.desc())
            .limit(chunk)
            .execution_options(populate_existing=True)
        )
        if after is not None:
            stmt = stmt.where(sa.tuple_(_C.last_activity_at, _C.match_id) < after)
        rows = list((await session.scalars(stmt)).all())
        if not rows:
            break
        verdicts = await chat_access.authorize_conversations(
            session, account_id, [r.match_id for r in rows], now
        )
        usable = [r for r in rows if (v := verdicts.get(r.match_id)) is not None and v.accessible]
        people = await chat_access.chat_people(
            session, ctx.connections, account_id, [verdicts[r.match_id] for r in usable], now
        )
        last = await _last_messages(session, usable)
        for r in usable:
            shown = people.get(r.match_id)
            if shown is None:
                continue  # the person is no longer visible: nothing to show
            kept.append(
                (
                    r,
                    ConversationItem(
                        state=state_of(r, account_id),
                        person=shown[0],
                        media_expires_at=shown[1],
                        last_message=last.get(r.match_id),
                    ),
                )
            )
        after = (rows[-1].last_activity_at, rows[-1].match_id)
        if len(rows) < chunk:
            break
    next_cursor = None
    if len(kept) > limit:
        kept = kept[:limit]
        edge = kept[-1][0]
        next_cursor = encode_cursor(edge.last_activity_at, edge.match_id)
    return ConversationPageResult(items=[item for _, item in kept], next_cursor=next_cursor)


async def unread_summary(
    session: AsyncSession, ctx: ChatContext, account_id: uuid.UUID, now: datetime
) -> UnreadSummary:
    """Unread conversations/messages of the ACCESSIBLE ones (at most 200 conversations with
    unread are inspected, newest first)."""
    mine_unread = sa.case((_C.account_low == account_id, _C.low_unread), else_=_C.high_unread)
    rows = (
        await session.execute(
            sa.select(_C.match_id, mine_unread.label("unread"))
            .where(
                sa.or_(_C.account_low == account_id, _C.account_high == account_id),
                mine_unread > 0,
            )
            .order_by(_C.last_activity_at.desc(), _C.match_id.desc())
            .limit(ctx.policy.summary_max_conversations)
        )
    ).all()
    if not rows:
        return UnreadSummary(0, 0)
    verdicts = await chat_access.authorize_conversations(
        session, account_id, [r.match_id for r in rows], now
    )
    counted = [r.unread for r in rows if (v := verdicts.get(r.match_id)) and v.accessible]
    return UnreadSummary(unread_conversations=len(counted), unread_messages=sum(counted))


async def get_conversation(
    session: AsyncSession,
    ctx: ChatContext,
    account_id: uuid.UUID,
    conversation_id: uuid.UUID,
    now: datetime,
) -> ConversationItem:
    """Member or 404; accessible or 410. Materialises the conversation on first use."""
    access = await authorize_conversation(session, account_id, conversation_id, now)
    await materialize(session, access.ref, now)
    await session.commit()
    row = await conversation_row(session, conversation_id)
    if row is None:  # pragma: no cover - materialised above
        raise conversation_unavailable()
    people = await chat_access.chat_people(
        session, ctx.connections, account_id, [access.verdict], now
    )
    shown = people.get(conversation_id)
    if shown is None:
        raise conversation_unavailable()
    return ConversationItem(
        state=state_of(row, account_id),
        person=shown[0],
        media_expires_at=shown[1],
        last_message=None,
    )
