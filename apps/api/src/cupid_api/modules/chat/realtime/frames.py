"""Wire frames of the chat WebSocket (contract 09 §5) and its close codes.

Client frames forbid extra fields and are matched by their `type`; they are validated BEFORE
anything else. Validation errors never repeat the offending input (it may be message text).
The models are published in `components.schemas` of the OpenAPI (`install_openapi_frames`) so the
app generates its TypeScript types from them.
"""

import json
from enum import IntEnum
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import FastAPI
from pydantic import ConfigDict, Field, RootModel
from pydantic.alias_generators import to_camel
from pydantic.json_schema import models_json_schema

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.chat.domain.text import RAW_BODY_MAX_CHARS
from cupid_api.modules.chat.presentation.schemas import ChatMessage


class Close(IntEnum):
    """Application close codes (4000-4999) plus the standard ones the chat uses."""

    GOING_AWAY = 1001
    TOO_BIG = 1009
    PROTOCOL = 4400
    UNAUTHENTICATED = 4401
    FORBIDDEN = 4403
    AUTH_TIMEOUT = 4408
    REPLACED = 4409
    TOO_MANY = 4429


class _ClientFrame(ApiModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=False, extra="forbid")


class ChatAuthFrame(_ClientFrame):
    """First frame of every socket: the short-lived access token (never in the URL)."""

    type: Literal["auth"]
    token: Annotated[str, Field(min_length=1, max_length=4096)]


class ChatPingFrame(_ClientFrame):
    type: Literal["ping"]


class ChatSendFrame(_ClientFrame):
    """Same semantics as `POST /conversations/{id}/messages` (idempotent by `clientMessageId`)."""

    type: Literal["message.send"]
    conversation_id: UUID
    client_message_id: UUID
    body: Annotated[str, Field(max_length=RAW_BODY_MAX_CHARS)]


class ChatReadFrame(_ClientFrame):
    """Same semantics as `POST /conversations/{id}/read`."""

    type: Literal["read"]
    conversation_id: UUID
    up_to_seq: Annotated[int, Field(ge=0, le=2**53)]


ClientFrameUnion = Annotated[
    ChatAuthFrame | ChatPingFrame | ChatSendFrame | ChatReadFrame, Field(discriminator="type")
]


class ChatClientFrame(RootModel[ClientFrameUnion]):
    """Any frame the client may send."""


class ChatReadyFrame(ApiModel):
    type: Literal["ready"] = "ready"
    heartbeat_seconds: int
    policy_version: str


class ChatPongFrame(ApiModel):
    type: Literal["pong"] = "pong"


class ChatAckFrame(ApiModel):
    """The send was stored: `ref` is the client's `clientMessageId`."""

    type: Literal["ack"] = "ack"
    ref: UUID
    message: ChatMessage
    replayed: bool


class ChatMessageCreatedFrame(ApiModel):
    """A committed message, to every socket of both members (`sentByMe` per recipient)."""

    type: Literal["message.created"] = "message.created"
    conversation_id: UUID
    message: ChatMessage


class ChatConversationReadFrame(ApiModel):
    """A read cursor moved. `unreadCount` only when `reader` is `me`."""

    type: Literal["conversation.read"] = "conversation.read"
    conversation_id: UUID
    reader: Literal["me", "other"]
    up_to_seq: int
    unread_count: int | None = None


class ChatConversationChangedFrame(ApiModel):
    """Query the conversation again: ended, blocked, restricted or recovered (no reason)."""

    type: Literal["conversation.changed"] = "conversation.changed"
    conversation_id: UUID


class ChatErrorFrame(ApiModel):
    """`code` is a `ChatErrorCode` or `invalid_frame` / `internal_error`; `ref` is the
    `clientMessageId` (send) or the conversation id (read) it answers."""

    type: Literal["error"] = "error"
    code: str
    ref: UUID | None = None
    retry_after_seconds: int | None = None


ServerFrameUnion = Annotated[
    ChatReadyFrame
    | ChatPongFrame
    | ChatAckFrame
    | ChatMessageCreatedFrame
    | ChatConversationReadFrame
    | ChatConversationChangedFrame
    | ChatErrorFrame,
    Field(discriminator="type"),
]


class ChatServerFrame(RootModel[ServerFrameUnion]):
    """Any frame the server may send."""


ServerFrame = (
    ChatReadyFrame
    | ChatPongFrame
    | ChatAckFrame
    | ChatMessageCreatedFrame
    | ChatConversationReadFrame
    | ChatConversationChangedFrame
    | ChatErrorFrame
)


def encode(frame: ServerFrame) -> str:
    """JSON text of a server frame: camelCase, and optional fields that are absent are omitted
    (only at the top level: a message keeps its explicit `null`s)."""
    data = frame.model_dump(mode="json", by_alias=True)
    return json.dumps({k: v for k, v in data.items() if v is not None}, ensure_ascii=False)


def install_openapi_frames(app: FastAPI) -> None:
    """Publish the frames in `components.schemas` (the WebSocket route itself is not OpenAPI)."""
    original = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = original()
        _, defs = models_json_schema(
            [(ChatClientFrame, "validation"), (ChatServerFrame, "validation")],
            ref_template="#/components/schemas/{model}",
        )
        schemas = schema.setdefault("components", {}).setdefault("schemas", {})
        for name, definition in defs.get("$defs", {}).items():
            if "oneOf" in definition:
                # The app's contract generator reads `anyOf`; the frames are told apart by `type`.
                definition = {k: v for k, v in definition.items() if k != "discriminator"}
                definition["anyOf"] = definition.pop("oneOf")
            if name.endswith("Frame") and "type" in definition.get("properties", {}):
                # `type` always travels (the models give it a default only for convenience).
                definition["required"] = sorted({*definition.get("required", []), "type"})
            schemas.setdefault(name, definition)
        return schema

    app.openapi = openapi  # type: ignore[method-assign]
