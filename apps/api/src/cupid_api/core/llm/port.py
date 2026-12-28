"""The text-generation port and its typed errors (only a stable code ever leaves an adapter)."""

from enum import StrEnum
from typing import Protocol


class LlmErrorCode(StrEnum):
    DISABLED = "disabled"
    MISSING_KEY = "missing_key"
    TIMEOUT = "timeout"
    AUTH = "auth"
    RATE_LIMITED = "rate_limited"
    UNAVAILABLE = "unavailable"
    REFUSED = "refused"
    EMPTY = "empty"
    INVALID_REQUEST = "invalid_request"


class LlmError(Exception):
    """A generation failure. Carries the code only: no provider message, prompt or response."""

    def __init__(self, code: LlmErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


class TextGenerator(Protocol):
    async def generate(self, system: str, prompt: str) -> str:
        """Return the model's text, or raise `LlmError`."""
        ...


class DisabledGenerator:
    """The default: no external service is ever contacted."""

    async def generate(self, system: str, prompt: str) -> str:
        raise LlmError(LlmErrorCode.DISABLED)
