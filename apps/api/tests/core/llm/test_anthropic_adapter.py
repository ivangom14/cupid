"""Anthropic adapter against a mocked transport/client: no network, no real key."""

import json
import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import anthropic
import httpx2
import pytest

from cupid_api.core.llm import LlmError, LlmErrorCode
from cupid_api.core.llm.anthropic_adapter import AnthropicGenerator

REQUEST = httpx2.Request("POST", "https://api.invalid/v1/messages")


def generator(client: Any, temperature: float | None = None) -> AnthropicGenerator:
    return AnthropicGenerator(
        api_key="sk-test-not-a-real-key",
        model="claude-haiku-5-5",
        timeout=2.0,
        max_output_tokens=256,
        effort="low",
        temperature=temperature,
        client=client,
    )


def mocked(result: Any) -> tuple[Any, AsyncMock]:
    create = AsyncMock(side_effect=result) if isinstance(result, Exception) else AsyncMock()
    if not isinstance(result, Exception):
        create.return_value = result
    return SimpleNamespace(messages=SimpleNamespace(create=create)), create


def response(*blocks: tuple[str, str], stop: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(
        stop_reason=stop, content=[SimpleNamespace(type=t, text=v) for t, v in blocks]
    )


def status_error(cls: type[anthropic.APIStatusError], status: int) -> anthropic.APIStatusError:
    return cls(
        "secret provider detail", response=httpx2.Response(status, request=REQUEST), body=None
    )


async def test_request_shape_and_text_blocks_only() -> None:
    client, create = mocked(response(("thinking", "hmm"), ("text", " Una frase. ")))
    assert await generator(client).generate("sys", "user") == "Una frase."
    assert create.await_args is not None
    sent = create.await_args.kwargs
    assert sent == {
        "model": "claude-haiku-5-5",
        "max_tokens": 256,
        "system": "sys",
        "messages": [{"role": "user", "content": "user"}],
        "output_config": {"effort": "low"},
    }


@pytest.mark.parametrize("temperature", [None, 0.7])
async def test_real_sdk_over_a_mock_transport(temperature: float | None) -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        bodies.append(json.loads(request.content))
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "claude-haiku-5-5",
                "content": [{"type": "text", "text": "Hola."}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )

    client = anthropic.AsyncAnthropic(
        api_key="sk-test-not-a-real-key",
        base_url="https://api.invalid",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    assert await generator(client, temperature).generate("s", "p") == "Hola."
    (body,) = bodies
    assert "thinking" not in body and body["output_config"] == {"effort": "low"}
    assert body.get("temperature") == temperature


@pytest.mark.parametrize(
    "error, code",
    [
        (status_error(anthropic.AuthenticationError, 401), "auth"),
        (status_error(anthropic.PermissionDeniedError, 403), "auth"),
        (status_error(anthropic.RateLimitError, 429), "rate_limited"),
        (anthropic.APITimeoutError(request=REQUEST), "timeout"),
        (status_error(anthropic.InternalServerError, 500), "unavailable"),
        (status_error(anthropic.OverloadedError, 529), "unavailable"),
        (anthropic.APIConnectionError(request=REQUEST), "unavailable"),
        (status_error(anthropic.BadRequestError, 400), "invalid_request"),
        (status_error(anthropic.NotFoundError, 404), "invalid_request"),
        (status_error(anthropic.APIStatusError, 413), "invalid_request"),
    ],
)
async def test_sdk_errors_become_codes_without_details(error: Exception, code: str) -> None:
    client, _ = mocked(error)
    with pytest.raises(LlmError) as info:
        await generator(client).generate("s", "p")
    assert info.value.code.value == code
    assert str(info.value) == code and info.value.__cause__ is None


@pytest.mark.parametrize(
    "result, code",
    [
        (response(stop="refusal"), LlmErrorCode.REFUSED),
        (response(("thinking", "…"), stop="max_tokens"), LlmErrorCode.EMPTY),
        (response(("text", "Frase a med"), stop="max_tokens"), LlmErrorCode.EMPTY),
        (response(("text", "   ")), LlmErrorCode.EMPTY),
    ],
)
async def test_stop_reasons(result: SimpleNamespace, code: LlmErrorCode) -> None:
    client, _ = mocked(result)
    with pytest.raises(LlmError) as info:
        await generator(client).generate("s", "p")
    assert info.value.code is code


def test_missing_key_without_a_client() -> None:
    with pytest.raises(LlmError) as info:
        AnthropicGenerator(api_key="", model="m", timeout=1, max_output_tokens=64, effort="low")
    assert info.value.code is LlmErrorCode.MISSING_KEY


def test_sdk_debug_logging_is_silenced() -> None:
    assert logging.getLogger("anthropic").level == logging.WARNING
