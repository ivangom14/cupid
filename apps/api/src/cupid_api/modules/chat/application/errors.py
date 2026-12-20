"""Expected failures of the chat use cases (mapped to problem+json with `code`; WebSocket `error`
frames reuse `status`/`code`). Never carry message text or personal data."""

from cupid_api.modules.chat.presentation.schemas import ChatErrorCode as C


class ChatError(Exception):
    def __init__(
        self, status: int, code: C, detail: str, *, retry_after_seconds: int | None = None
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after_seconds = retry_after_seconds


def conversation_not_found() -> ChatError:
    """Unknown OR someone else's conversation: the very same answer."""
    return ChatError(404, C.CONVERSATION_NOT_FOUND, "Not found.")


def conversation_unavailable() -> ChatError:
    """Mine, but blocked, ended, restricted, suspended or withdrawn: no reason is ever given."""
    return ChatError(410, C.CONVERSATION_UNAVAILABLE, "This conversation is no longer available.")


def message_empty() -> ChatError:
    return ChatError(422, C.MESSAGE_EMPTY, "The message has no visible text.")


def message_too_long() -> ChatError:
    return ChatError(422, C.MESSAGE_TOO_LONG, "The message is too long.")


def client_message_id_reused() -> ChatError:
    return ChatError(
        409, C.CLIENT_MESSAGE_ID_REUSED, "This clientMessageId was used for another message."
    )


def rate_limited(retry: int) -> ChatError:
    return ChatError(
        429, C.RATE_LIMITED, "Too many requests. Try again shortly.", retry_after_seconds=retry
    )
