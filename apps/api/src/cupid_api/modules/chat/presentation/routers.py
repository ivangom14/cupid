"""HTTP routers of the chat (Phase 9, contract 09 §4).

Identity ONLY from the access token. Every route needs the `contact` capability (401 / 403
`account_requirements_pending` / `account_suspended` / `capability_restricted`) and a per-account
limit shared with the WebSocket. The conversation id is the caller's own match id: nobody ever
sends a recipient. Authorisation is live in the services (404 not a member, 410 not reachable).
"""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.chat.application import conversations, limits, messages, reading
from cupid_api.modules.chat.application.context import ChatContext
from cupid_api.modules.chat.presentation import mapping
from cupid_api.modules.chat.presentation import schemas as s
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.safety.domain.vocabulary import Capability
from cupid_api.modules.safety.presentation.dependencies import member

_PROBLEM = {"model": s.ChatProblem}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {**_PROBLEM, "description": "Requirements pending, suspended or `contact` restricted."},
    404: {**_PROBLEM, "description": "Not found (or not yours): identical answers."},
    409: {**_PROBLEM, "description": "`clientMessageId` reused with another body."},
    410: {**_PROBLEM, "description": "The conversation is no longer available (no reason given)."},
    422: {**_PROBLEM, "description": "Validation failed (`message_empty`, `message_too_long`...)."},
    429: {**_PROBLEM, "description": "Too many requests (`Retry-After`)."},
}
_SENT: dict[int | str, dict[str, Any]] = {
    200: {"model": s.MessageReceipt, "description": "Already processed (replayed)."},
    201: {"model": s.MessageReceipt, "description": "Stored."},
}

conversations_router = APIRouter(prefix="/conversations", tags=["chat"], responses=_RESPONSES)

Session = Annotated[AsyncSession, Depends(get_session)]


def get_ctx(request: Request) -> ChatContext:
    ctx: ChatContext = request.app.state.chat
    return ctx


Ctx = Annotated[ChatContext, Depends(get_ctx)]


def _limited(enforce: Callable[[ChatContext, UUID, datetime], None]) -> Any:
    """`member(contact)` first (401/403), then the per-account limit (429)."""

    async def dependency(
        auth: Annotated[AuthenticatedAccount, member(Capability.CONTACT)], ctx: Ctx
    ) -> AuthenticatedAccount:
        enforce(ctx, auth.account.id, ctx.now())
        return auth

    return Depends(dependency)


Reader = Annotated[AuthenticatedAccount, _limited(limits.enforce_get)]
Marker = Annotated[AuthenticatedAccount, _limited(limits.enforce_read)]
Sender = Annotated[AuthenticatedAccount, _limited(limits.enforce_send)]


@conversations_router.get("", summary="My conversations (accessible ones, recent activity first)")
async def list_conversations(
    auth: Reader,
    session: Session,
    ctx: Ctx,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int | None, Query(ge=1, le=50)] = None,
) -> s.ConversationPage:
    me = auth.account.id  # read before any rollback expires the identity row
    page = await conversations.list_conversations(
        session,
        ctx,
        me,
        cursor,
        limit or ctx.policy.conversations_page_default,
        ctx.now(),
    )
    return s.ConversationPage(
        items=[mapping.to_summary(i) for i in page.items], next_cursor=page.next_cursor
    )


@conversations_router.get("/summary", summary="Unread totals of my accessible conversations")
async def unread_summary(auth: Reader, session: Session, ctx: Ctx) -> s.ConversationsSummary:
    me = auth.account.id  # read before any rollback expires the identity row
    result = await conversations.unread_summary(session, ctx, me, ctx.now())
    return s.ConversationsSummary(
        unread_conversations=result.unread_conversations, unread_messages=result.unread_messages
    )


@conversations_router.get("/{conversation_id}", summary="One of my conversations")
async def get_conversation(
    conversation_id: UUID, auth: Reader, session: Session, ctx: Ctx
) -> s.ConversationDetail:
    me = auth.account.id  # read before any rollback expires the identity row
    item = await conversations.get_conversation(session, ctx, me, conversation_id, ctx.now())
    return mapping.to_detail(item)


@conversations_router.get(
    "/{conversation_id}/messages", summary="History (latest, or before/after a `seq`)"
)
async def list_messages(
    conversation_id: UUID,
    auth: Reader,
    session: Session,
    ctx: Ctx,
    before: Annotated[int | None, Query(ge=0, le=2**53)] = None,
    after: Annotated[int | None, Query(ge=0, le=2**53)] = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> s.MessagePage:
    me = auth.account.id  # read before any rollback expires the identity row
    if before is not None and after is not None:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", "after"),
                    "msg": "`before` and `after` are exclusive.",
                    "type": "value_error",
                }
            ]
        )
    page = await messages.list_messages(
        session,
        ctx,
        me,
        conversation_id,
        before=before,
        after=after,
        limit=limit or ctx.policy.messages_page_default,
        now=ctx.now(),
    )
    return s.MessagePage(
        items=[mapping.to_message(m, page.ref, me) for m in page.items],
        has_more=page.has_more,
    )


@conversations_router.post(
    "/{conversation_id}/messages",
    status_code=status.HTTP_201_CREATED,
    summary="Send a text message — idempotent by clientMessageId",
    responses=_SENT,
)
async def send_message(
    conversation_id: UUID,
    body: s.SendMessageRequest,
    auth: Sender,
    session: Session,
    ctx: Ctx,
    response: Response,
) -> s.MessageReceipt:
    me = auth.account.id  # read before any rollback expires the identity row
    result = await messages.send_message(
        session,
        ctx,
        me,
        conversation_id,
        body.client_message_id,
        body.body,
        ctx.now(),
    )
    response.status_code = status.HTTP_200_OK if result.replayed else status.HTTP_201_CREATED
    return s.MessageReceipt(
        message=mapping.to_message(result.message, result.ref, me),
        replayed=result.replayed,
    )


@conversations_router.post(
    "/{conversation_id}/read", summary="Mark as read up to a `seq` (never moves back)"
)
async def mark_read(
    conversation_id: UUID,
    body: s.MarkReadRequest,
    auth: Marker,
    session: Session,
    ctx: Ctx,
) -> s.ReadState:
    me = auth.account.id  # read before any rollback expires the identity row
    result = await reading.mark_read(session, ctx, me, conversation_id, body.up_to_seq, ctx.now())
    return s.ReadState(my_read_seq=result.my_read_seq, unread_count=result.unread_count)
