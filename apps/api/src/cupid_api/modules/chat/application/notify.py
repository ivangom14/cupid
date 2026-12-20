"""Post-commit notifications, isolated: a failing notifier never affects the response and its
error is logged by TYPE only (an exception message could carry content)."""

import logging
import uuid

from cupid_api.modules.chat.application.context import ChatContext
from cupid_api.modules.chat.application.views import ConversationRef, MessageView

logger = logging.getLogger("cupid_api.chat")


async def message_created(ctx: ChatContext, ref: ConversationRef, message: MessageView) -> None:
    try:
        await ctx.notifier.message_created(ref, message)
    except Exception as exc:
        logger.error(
            "chat notifier failed", extra={"event": "message_created", "error": type(exc).__name__}
        )


async def read_updated(
    ctx: ChatContext,
    ref: ConversationRef,
    reader_id: uuid.UUID,
    up_to_seq: int,
    reader_unread: int,
) -> None:
    try:
        await ctx.notifier.read_updated(ref, reader_id, up_to_seq, reader_unread)
    except Exception as exc:
        logger.error(
            "chat notifier failed", extra={"event": "read_updated", "error": type(exc).__name__}
        )
