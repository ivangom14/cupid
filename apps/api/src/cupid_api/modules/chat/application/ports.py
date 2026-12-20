"""Ports of the chat. `ChatNotifier` is how committed events reach the real-time layer.

Contract: the service calls it ONLY after the transaction commit, never raises into the caller's
response (a failure is logged by exception TYPE only: never content) and the PostgreSQL state is
the truth: a lost notification is recovered by the client with `GET .../messages?after=<seq>`.
Subagent B's hub implements it and is attached at `chat.bootstrap.attach_notifier`.
"""

import uuid
from typing import Protocol

from cupid_api.modules.chat.application.views import ConversationRef, MessageView


class ChatNotifier(Protocol):
    async def message_created(self, ref: ConversationRef, message: MessageView) -> None:
        """A message was committed (new, never a replay). Deliver to every socket of both members
        (`sentByMe` is computed per recipient)."""

    async def read_updated(
        self, ref: ConversationRef, reader_id: uuid.UUID, up_to_seq: int, reader_unread: int
    ) -> None:
        """`reader_id` advanced their read cursor to `up_to_seq` (only when it really moved)."""


class NoopNotifier:
    """Default: nobody is listening (tests, CLI, API without the real-time layer)."""

    async def message_created(self, ref: ConversationRef, message: MessageView) -> None:
        return None

    async def read_updated(
        self, ref: ConversationRef, reader_id: uuid.UUID, up_to_seq: int, reader_unread: int
    ) -> None:
        return None
