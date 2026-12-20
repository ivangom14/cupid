"""Application results -> wire schemas (contract 09 §4). Shared by HTTP and the WebSocket frames.

The sender is never an account id: `sentByMe` is computed for the VIEWER from the structural
`sender_side`; `clientMessageId` is returned only for the viewer's own messages.
"""

import uuid

from cupid_api.modules.chat.application.views import (
    ConversationItem,
    ConversationRef,
    MessageView,
)
from cupid_api.modules.chat.domain.text import preview
from cupid_api.modules.chat.presentation import schemas as s
from cupid_api.modules.connections.application.chat_access import ChatPersonData


def to_person(data: ChatPersonData) -> s.ChatPerson:
    return s.ChatPerson(first_name=data.first_name, age=data.age, photo=data.photo)


def to_message(view: MessageView, ref: ConversationRef, viewer_id: uuid.UUID) -> s.ChatMessage:
    mine = view.sender_side == ref.side_of(viewer_id)
    return s.ChatMessage(
        id=view.id,
        conversation_id=view.conversation_id,
        seq=view.seq,
        sent_by_me=mine,
        body=view.body,
        created_at=view.created_at,
        client_message_id=view.client_message_id if mine else None,
    )


def to_summary(item: ConversationItem) -> s.ConversationSummary:
    state = item.state
    last = item.last_message
    return s.ConversationSummary(
        id=state.ref.id,
        person=to_person(item.person),
        last_message=s.LastMessage(
            preview=preview(last.body),
            sent_by_me=last.sender_side == state.my_side,
            created_at=last.created_at,
            seq=last.seq,
        )
        if last is not None
        else None,
        unread_count=state.unread_count,
        last_activity_at=state.last_activity_at,
        media_expires_at=item.media_expires_at,
    )


def to_detail(item: ConversationItem) -> s.ConversationDetail:
    state = item.state
    return s.ConversationDetail(
        id=state.ref.id,
        status="active",
        person=to_person(item.person),
        created_at=state.created_at,  # of the match: the conversation is born with it
        last_seq=state.last_seq,
        my_read_seq=state.my_read_seq,
        other_read_seq=state.other_read_seq,
        unread_count=state.unread_count,
        media_expires_at=item.media_expires_at,
    )
