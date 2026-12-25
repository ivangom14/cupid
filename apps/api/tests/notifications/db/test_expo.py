"""Expo adapter against `httpx.MockTransport` (no network)."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from cupid_api.modules.notifications.application.ports import PushMessage, SendStatus
from cupid_api.modules.notifications.infrastructure.expo import ExpoPushProvider


def _message(n: int = 0) -> PushMessage:
    return PushMessage(
        token=f"ExponentPushToken[{n:022d}]",
        title="cupii",
        body="Hola",
        data={"v": 1},
        ttl_seconds=60,
        priority="high",
        channel_id="account",
        thread_id="t",
    )


def _provider(handler: Callable[[httpx.Request], httpx.Response]) -> ExpoPushProvider:
    return ExpoPushProvider("secret", 1.0, transport=httpx.MockTransport(handler))


async def test_tickets_and_payload() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"status": "ok", "id": "A"},
                    {"status": "error", "details": {"error": "DeviceNotRegistered"}},
                    {"status": "error", "details": {"error": "MessageTooBig"}},
                    {"status": "error", "details": {"error": "MessageRateExceeded"}},
                ]
            },
        )

    results = await _provider(handler).send([_message(i) for i in range(4)])
    assert [r.status for r in results] == [
        SendStatus.TICKET,
        SendStatus.INVALID_TOKEN,
        SendStatus.PERMANENT,
        SendStatus.TEMPORARY,
    ]
    assert results[0].ticket_id == "A"
    assert seen[0].headers["Authorization"] == "Bearer secret"
    body = json.loads(seen[0].content)
    assert body[0]["channelId"] == "account" and body[0]["threadId"] == "t"


async def test_chunks_of_one_hundred() -> None:
    sizes: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        n = len(json.loads(request.content))
        sizes.append(n)
        return httpx.Response(200, json={"data": [{"status": "ok", "id": "x"}] * n})

    assert len(await _provider(handler).send([_message(i) for i in range(250)])) == 250
    assert sizes == [100, 100, 50]


@pytest.mark.parametrize(
    ("status", "expected"),
    [(429, "temporary"), (500, "temporary"), (400, "permanent"), (401, "permanent")],
)
async def test_http_errors(status: int, expected: str) -> None:
    results = await _provider(lambda _r: httpx.Response(status, json={})).send([_message()])
    assert results[0].status == expected and results[0].error_code == f"http_{status}"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"data": []}),
        httpx.Response(200, json={"other": 1}),
        httpx.Response(200, json={"data": [{"nope": 1}]}),
    ],
)
async def test_unexpected_answers_are_temporary(response: httpx.Response) -> None:
    results = await _provider(lambda _r: response).send([_message()])
    assert results[0].status == SendStatus.TEMPORARY


@pytest.mark.parametrize("error", [httpx.ConnectTimeout("x"), httpx.ConnectError("x")])
async def test_timeouts_and_network(error: Exception) -> None:
    def handler(_r: httpx.Request) -> httpx.Response:
        raise error

    results = await _provider(handler).send([_message()])
    assert results[0].status == SendStatus.TEMPORARY
    assert (await _provider(handler).receipts(["a"])).results == {}


async def test_a_token_of_another_project_does_not_sink_the_batch() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        sent: list[Any] = json.loads(request.content)
        if len(sent) > 1:
            return httpx.Response(400, json={"errors": [{"code": "PUSH_TOO_MANY_EXPERIENCE_IDS"}]})
        return httpx.Response(200, json={"data": [{"status": "ok", "id": "x"}]})

    results = await _provider(handler).send([_message(0), _message(1)])
    assert [r.status for r in results] == [SendStatus.TICKET, SendStatus.TICKET]


async def test_receipts() -> None:
    def handler(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": {
                    "a": {"status": "ok"},
                    "b": {"status": "error", "details": {"error": "DeviceNotRegistered"}},
                    "c": {"status": "error", "details": {"error": "MessageRateExceeded"}},
                }
            },
        )

    batch = await _provider(handler).receipts(["a", "b", "c", "missing"])
    assert set(batch.results) == {"a", "b", "c"}
    assert batch.results["a"].accepted
    assert batch.results["b"].status == SendStatus.INVALID_TOKEN
    assert batch.results["c"].status == SendStatus.PERMANENT
