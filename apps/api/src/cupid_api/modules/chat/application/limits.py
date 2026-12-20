"""Per-account limits of the chat, SHARED by HTTP and WebSocket (same keys of the identity
limiter, so a client cannot double its quota by mixing transports)."""

import uuid
from datetime import datetime

from cupid_api.modules.chat.application.context import ChatContext
from cupid_api.modules.chat.application.errors import rate_limited


def _hit(ctx: ChatContext, key: str, limit: int, window: int, now: datetime) -> None:
    assert ctx.identity is not None  # noqa: S101  (the module is always installed with identity)
    retry = ctx.identity.limiter.hit(key, limit, window, now)
    if retry is not None:
        raise rate_limited(retry)


def enforce_send(ctx: ChatContext, account_id: uuid.UUID, now: datetime) -> None:
    """8 per 10 s AND 30 per minute. Raises `ChatError` 429 (`retry_after_seconds`)."""
    _hit(ctx, f"chat:send10:{account_id}", ctx.policy.send_per_10s, 10, now)
    _hit(ctx, f"chat:send60:{account_id}", ctx.policy.send_per_minute, 60, now)


def enforce_read(ctx: ChatContext, account_id: uuid.UUID, now: datetime) -> None:
    """Mark-as-read: 120 per minute."""
    _hit(ctx, f"chat:read:{account_id}", ctx.policy.read_per_minute, 60, now)


def enforce_get(ctx: ChatContext, account_id: uuid.UUID, now: datetime) -> None:
    """Queries (list, summary, detail, history): 120 per minute."""
    _hit(ctx, f"chat:get:{account_id}", ctx.policy.read_per_minute, 60, now)
