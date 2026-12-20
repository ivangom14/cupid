"""History and sending (contract 09 §4, ADR 0024 §3-§4).

`send_message` is what HTTP and the WebSocket both call: normalise → safety lock + live
authorisation → materialise → `UPDATE ... last_seq + 1 RETURNING` (serialises the conversation) →
idempotency → INSERT → counters → COMMIT → notifier (after the commit, never before).
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.application import notify
from cupid_api.modules.chat.application.authorization import (
    authorize_conversation,
    authorize_for_write,
    materialize,
)
from cupid_api.modules.chat.application.context import ChatContext
from cupid_api.modules.chat.application.conversations import to_view
from cupid_api.modules.chat.application.errors import (
    client_message_id_reused,
    conversation_unavailable,
    message_empty,
    message_too_long,
)
from cupid_api.modules.chat.application.views import (
    ConversationAccess,
    MessagePageResult,
    SendResult,
)
from cupid_api.modules.chat.domain.text import MESSAGE_MAX_CHARS, has_visible_text, normalize_body
from cupid_api.modules.chat.infrastructure.models import ConversationModel, MessageModel

_C = ConversationModel
_M = MessageModel


def clean_body(raw: str) -> str:
    """Normalise and validate: `message_empty` / `message_too_long` (never echoes the text)."""
    body = normalize_body(raw)
    if not body or not has_visible_text(body):
        raise message_empty()
    if len(body) > MESSAGE_MAX_CHARS:
        raise message_too_long()
    return body


async def list_messages(
    session: AsyncSession,
    ctx: ChatContext,
    account_id: uuid.UUID,
    conversation_id: uuid.UUID,
    *,
    before: int | None,
    after: int | None,
    limit: int,
    now: datetime,
) -> MessagePageResult:
    """`before`/`after` are `seq` cursors (mutually exclusive; the route checks it). Without any:
    the latest `limit`. Always ascending by `seq`; `has_more` ⇒ more older (before / latest) or
    newer (after) messages exist."""
    access = await authorize_conversation(session, account_id, conversation_id, now)
    limit = max(1, min(limit, ctx.policy.messages_page_max))
    if after is not None:
        stmt = (
            sa.select(_M)
            .where(_M.conversation_id == conversation_id, _M.seq > after)
            .order_by(_M.seq.asc())
            .limit(limit + 1)
        )
        rows = list((await session.scalars(stmt)).all())
        has_more = len(rows) > limit
        rows = rows[:limit]
    else:
        stmt = (
            sa.select(_M)
            .where(_M.conversation_id == conversation_id)
            .order_by(_M.seq.desc())
            .limit(limit + 1)
        )
        if before is not None:
            stmt = stmt.where(_M.seq < before)
        rows = list((await session.scalars(stmt)).all())
        has_more = len(rows) > limit
        rows = list(reversed(rows[:limit]))
    return MessagePageResult(items=[to_view(r) for r in rows], has_more=has_more, ref=access.ref)


async def _send_in_transaction(
    session: AsyncSession,
    access: ConversationAccess,
    account_id: uuid.UUID,
    client_message_id: uuid.UUID,
    body: str,
    now: datetime,
) -> SendResult:
    ref, side = access.ref, access.my_side
    other = "high" if side == "low" else "low"
    await materialize(session, ref, now)
    bumped = (
        await session.execute(
            sa.update(_C)
            .where(_C.match_id == ref.id)
            .values(
                last_seq=_C.last_seq + 1,
                last_message_at=now,
                last_activity_at=sa.func.greatest(_C.last_activity_at, now),
                **{f"{other}_unread": getattr(_C, f"{other}_unread") + 1},
            )
            .returning(_C.last_seq)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    if bumped is None:  # pragma: no cover - materialised above
        raise conversation_unavailable()
    # The row lock is ours now: no concurrent send of this conversation runs until we finish.
    existing = await session.scalar(
        sa.select(_M).where(
            _M.conversation_id == ref.id,
            _M.sender_side == side,
            _M.client_message_id == client_message_id,
        )
    )
    if existing is not None:
        # A retry: undo the bump (no `seq` hole) and answer the stored message. Plain values
        # first: the rollback expires ORM instances.
        stored, same_body = to_view(existing), existing.body == body
        await session.rollback()
        if not same_body:
            raise client_message_id_reused()
        return SendResult(message=stored, ref=ref, replayed=True)
    row = _M(
        conversation_id=ref.id,
        seq=bumped,
        sender_side=side,
        body=body,
        client_message_id=client_message_id,
        created_at=now,
    )
    session.add(row)
    await session.flush()
    await session.commit()
    return SendResult(message=to_view(row), ref=ref, replayed=False)


async def send_message(
    session: AsyncSession,
    ctx: ChatContext,
    account_id: uuid.UUID,
    conversation_id: uuid.UUID,
    client_message_id: uuid.UUID,
    raw_body: str,
    now: datetime,
) -> SendResult:
    """Idempotent by `(conversation, sender side, client_message_id)`: the same id and normalised
    body returns the stored message with `replayed=True`; another body ⇒ 409. Commits; a new
    message is announced to the notifier AFTER the commit (a failure there changes nothing)."""
    body = clean_body(raw_body)
    try:
        access = await authorize_for_write(session, account_id, conversation_id, now)
        result = await _send_in_transaction(
            session, access, account_id, client_message_id, body, now
        )
    except IntegrityError:
        # A lost race on the unique key (should not happen under the row lock): answer from the
        # committed row instead of failing the client's retry.
        await session.rollback()
        access = await authorize_for_write(session, account_id, conversation_id, now)
        existing = await session.scalar(
            sa.select(_M).where(
                _M.conversation_id == conversation_id,
                _M.sender_side == access.my_side,
                _M.client_message_id == client_message_id,
            )
        )
        if existing is None:
            raise
        stored, same_body = to_view(existing), existing.body == body
        await session.rollback()
        if not same_body:
            raise client_message_id_reused() from None
        return SendResult(message=stored, ref=access.ref, replayed=True)
    except Exception:
        await session.rollback()
        raise
    if not result.replayed:
        await notify.message_created(ctx, result.ref, result.message)
    return result
