"""Tiny publish/subscribe of identity events other modules may react to (Phase 9).

Identity never imports its subscribers. A subscriber is a plain callable `(account_id) -> None`
that must be cheap and non-blocking (it schedules its own work); it is invoked AFTER the commit
of the transaction that revoked sessions, so it always sees the committed state. Bound methods
are held weakly: a discarded subscriber (a test application, a stopped hub) disappears by itself.
"""

import logging
import uuid
import weakref
from collections.abc import Callable
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("cupid_api.identity")

SessionsRevoked = Callable[[uuid.UUID], None]

_subscribers: list[weakref.WeakMethod[Any] | SessionsRevoked] = []


def subscribe_sessions_revoked(callback: SessionsRevoked) -> None:
    if hasattr(callback, "__self__") and hasattr(callback, "__func__"):
        _subscribers.append(weakref.WeakMethod(callback))
    else:
        _subscribers.append(callback)


def unsubscribe_sessions_revoked(callback: SessionsRevoked) -> None:
    for item in list(_subscribers):
        target = item() if isinstance(item, weakref.WeakMethod) else item
        if target is None or target == callback:
            _subscribers.remove(item)


def _notify(account_id: uuid.UUID) -> None:
    for item in list(_subscribers):
        target = item() if isinstance(item, weakref.WeakMethod) else item
        if target is None:
            _subscribers.remove(item)
            continue
        try:
            target(account_id)
        except Exception as exc:  # a subscriber never breaks the commit of identity
            logger.error("identity signal failed", extra={"error": type(exc).__name__})


def sessions_revoked_after_commit(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Tell subscribers, once the current transaction COMMITS, that sessions of the account were
    revoked. After a rollback nothing is announced by this transaction; if the same session
    commits something else later, subscribers merely revalidate (idempotent, harmless)."""
    if not _subscribers:
        return

    def after_commit(_: Any) -> None:
        _notify(account_id)

    event.listen(session.sync_session, "after_commit", after_commit, once=True)
