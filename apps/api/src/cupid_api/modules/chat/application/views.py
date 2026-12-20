"""Application-level values of the chat (plain data; the HTTP mapping and the WebSocket frames
are built from these). Message bodies live only here and in the wire schemas: never in logs."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from cupid_api.modules.connections.application.chat_access import ChatPersonData
from cupid_api.modules.connections.application.views import AuthorizedMatch

Side = Literal["low", "high"]


@dataclass(frozen=True, slots=True)
class ConversationRef:
    """Who the two members are (structural: the sides of the match)."""

    id: uuid.UUID  # conversation id = match id
    account_low: uuid.UUID
    account_high: uuid.UUID

    def side_of(self, account_id: uuid.UUID) -> Side:
        return "low" if account_id == self.account_low else "high"

    def other_of(self, account_id: uuid.UUID) -> uuid.UUID:
        return self.account_high if account_id == self.account_low else self.account_low

    def member_ids(self) -> tuple[uuid.UUID, uuid.UUID]:
        return (self.account_low, self.account_high)


@dataclass(frozen=True, slots=True)
class MessageView:
    id: uuid.UUID
    conversation_id: uuid.UUID
    seq: int
    sender_side: Side
    body: str
    created_at: datetime
    client_message_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class ConversationState:
    """Counters and cursors of one conversation, from the CALLER's point of view."""

    ref: ConversationRef
    created_at: datetime
    last_seq: int
    my_side: Side
    my_read_seq: int
    other_read_seq: int
    unread_count: int
    last_activity_at: datetime


@dataclass(frozen=True, slots=True)
class ConversationItem:
    state: ConversationState
    person: ChatPersonData
    media_expires_at: datetime
    last_message: MessageView | None


@dataclass(frozen=True, slots=True)
class ConversationPageResult:
    items: list[ConversationItem]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class UnreadSummary:
    unread_conversations: int
    unread_messages: int


@dataclass(frozen=True, slots=True)
class MessagePageResult:
    items: list[MessageView]
    has_more: bool
    ref: ConversationRef


@dataclass(frozen=True, slots=True)
class SendResult:
    message: MessageView
    ref: ConversationRef
    replayed: bool


@dataclass(frozen=True, slots=True)
class ReadResult:
    ref: ConversationRef
    my_read_seq: int
    unread_count: int
    changed: bool  # False: nothing was written (the cursor did not move)


@dataclass(frozen=True, slots=True)
class ConversationAccess:
    """A conversation the caller may use RIGHT NOW (member, and the live verdict is accessible)."""

    ref: ConversationRef
    verdict: AuthorizedMatch
    my_side: Side
