"""Anthropic adapter (official SDK; the only module that imports it).

`thinking` is never sent (current models run adaptive thinking and reject disabling it) and
`temperature` only when configured (current models reject it; the SDK no longer types it, hence
`extra_body`). Every failure becomes an `LlmError` with a code; nothing else leaves this module.
"""

import logging
from typing import Any, Self

import anthropic

from cupid_api.core.config import Settings
from cupid_api.core.llm.port import LlmError, LlmErrorCode

# The SDK logs whole request bodies (the prompt) at DEBUG: never, whatever LOG_LEVEL says.
logging.getLogger("anthropic").setLevel(logging.WARNING)


class AnthropicGenerator:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout: float,
        max_output_tokens: int,
        effort: str,
        temperature: float | None = None,
        client: Any = None,
    ) -> None:
        if client is None:
            if not api_key:
                raise LlmError(LlmErrorCode.MISSING_KEY)
            client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout, max_retries=1)
        self._client = client
        self.model = model
        self.max_output_tokens = max_output_tokens
        self.effort = effort
        self.temperature = temperature

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else ""
        return cls(
            api_key=key,
            model=settings.llm_model or "",
            timeout=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
            effort=settings.llm_effort,
            temperature=settings.llm_temperature,
        )

    async def generate(self, system: str, prompt: str) -> str:
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_output_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {"effort": self.effort},
        }
        if self.temperature is not None:
            params["extra_body"] = {"temperature": self.temperature}
        try:
            response = await self._client.messages.create(**params)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            raise LlmError(LlmErrorCode.AUTH) from None
        except anthropic.RateLimitError:
            raise LlmError(LlmErrorCode.RATE_LIMITED) from None
        except anthropic.APITimeoutError:  # subclass of APIConnectionError: must come first
            raise LlmError(LlmErrorCode.TIMEOUT) from None
        except (anthropic.BadRequestError, anthropic.NotFoundError):
            raise LlmError(LlmErrorCode.INVALID_REQUEST) from None
        except anthropic.APIStatusError as exc:
            code = (
                LlmErrorCode.UNAVAILABLE if exc.status_code >= 500 else LlmErrorCode.INVALID_REQUEST
            )
            raise LlmError(code) from None
        except anthropic.APIError:  # connection errors and unreadable responses
            raise LlmError(LlmErrorCode.UNAVAILABLE) from None
        if response.stop_reason == "refusal":
            raise LlmError(LlmErrorCode.REFUSED)
        text = "".join(block.text for block in response.content if block.type == "text").strip()
        if not text or response.stop_reason == "max_tokens":  # a truncated sentence is unusable
            raise LlmError(LlmErrorCode.EMPTY)
        return text
