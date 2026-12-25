"""Opening, authenticating and protecting the socket (contract 09 §5)."""

import asyncio
import json
import uuid
from dataclasses import replace

import pytest
from websockets.exceptions import InvalidStatus

from cupid_api.modules.chat.domain.policy import POLICY
from tests.chat.helpers import chat_ctx, connected
from tests.chat.realtime.conftest import Live
from tests.chat.realtime.wsutil import (
    ORIGIN,
    closed_with,
    frame,
    open_socket,
    ready,
    send_frame,
    send_json,
    silence,
)

pytestmark = pytest.mark.db


async def test_authenticated_connection_is_ready(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    ws = await open_socket(live)
    await send_json(ws, {"type": "auth", "token": ana.token})
    assert await frame(ws) == {"type": "ready", "heartbeatSeconds": 25, "policyVersion": "chat-1"}
    await send_json(ws, {"type": "ping"})
    assert await frame(ws) == {"type": "pong"}
    await ws.close()


async def test_no_auth_in_time_closes_4408(live: Live) -> None:
    chat_ctx(live.bed).policy = replace(POLICY, auth_timeout_seconds=1)
    ws = await open_socket(live)
    assert await closed_with(ws) == 4408


@pytest.mark.parametrize("token", ["not-a-token", "a" * 3000])
async def test_invalid_token_closes_4401(live: Live, token: str) -> None:
    ws = await open_socket(live)
    await send_json(ws, {"type": "auth", "token": token})
    assert await closed_with(ws) == 4401


async def test_first_frame_must_be_auth(live: Live) -> None:
    ws = await open_socket(live)
    await send_json(ws, {"type": "ping"})
    assert await closed_with(ws) == 4401


@pytest.mark.parametrize("first", ["not json", '{"type":"nope"}', "[]"])
async def test_garbage_first_frame_closes_4400(live: Live, first: str) -> None:
    ws = await open_socket(live)
    await ws.send(first)
    assert await closed_with(ws) == 4400


async def test_a_token_in_the_url_is_ignored(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    chat_ctx(live.bed).policy = replace(POLICY, auth_timeout_seconds=1)
    ws = await open_socket(live, path_suffix=f"?token={ana.token}&access_token={ana.token}")
    assert await closed_with(ws) == 4408  # still needs the first frame


async def test_origin_not_allowed_is_refused_before_the_handshake(live: Live) -> None:
    with pytest.raises(InvalidStatus) as err:
        await open_socket(live, origin="https://evil.example")
    assert err.value.response.status_code == 403


async def test_allowed_origin_and_no_origin_are_accepted(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    with_origin = await ready(live, ana.token, origin=ORIGIN)
    without = await ready(live, ana.token)
    await with_origin.close()
    await without.close()


async def test_invalid_frames_get_an_error_then_4400_after_five(live: Live) -> None:
    ana, _, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    bad = [
        "not json",
        '{"type":"nope"}',
        json.dumps(send_frame(conv, "not-a-uuid")),
        json.dumps({**send_frame(conv, str(uuid.uuid4())), "extra": 1}),  # extra field
    ]
    for raw in bad:
        await ws.send(raw)
        assert await frame(ws) == {"type": "error", "code": "invalid_frame"}
    await ws.send(b"\x00\x01")  # binary
    assert await closed_with(ws) == 4400


async def test_a_second_auth_frame_is_invalid(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    ws = await ready(live, ana.token)
    await send_json(ws, {"type": "auth", "token": ana.token})
    assert (await frame(ws))["code"] == "invalid_frame"


async def test_frame_over_16_kib_closes_1009(live: Live) -> None:
    ana, _, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    await ws.send(json.dumps(send_frame(conv, str(uuid.uuid4()), "x" * 17000)))
    assert await closed_with(ws) == 1009


async def test_frame_over_the_server_limit_closes_1009(live: Live) -> None:
    ana, _, conv = await connected(live.bed)
    ws = await ready(live, ana.token)
    await ws.send(json.dumps(send_frame(conv, str(uuid.uuid4()), "x" * 70000)))
    assert await closed_with(ws) == 1009


async def test_the_sixth_socket_replaces_the_oldest(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    sockets = [await ready(live, ana.token) for _ in range(5)]
    sixth = await ready(live, ana.token)
    assert await closed_with(sockets[0]) == 4409
    for other in sockets[1:]:
        await silence(other, 0.2)
    assert live.hub.total == 5
    for ws in [*sockets[1:], sixth]:
        await ws.close()


async def test_unknown_close_reasons_carry_no_text(live: Live) -> None:
    ws = await open_socket(live)
    await send_json(ws, {"type": "auth", "token": "x"})
    await closed_with(ws)
    assert ws.close_reason in (None, "")  # nothing about why the token failed


async def test_idle_socket_is_closed(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    chat_ctx(live.bed).policy = replace(POLICY, idle_timeout_seconds=1)
    ws = await ready(live, ana.token)
    assert await closed_with(ws) == 1001


async def test_connection_limits_per_account_and_per_ip(make_live: object) -> None:
    live: Live = await make_live(rate_limit_enabled=True)  # type: ignore[operator]
    ana, _, _ = await connected(live.bed)
    chat_ctx(live.bed).policy = replace(
        POLICY, connections_per_account_per_minute=3, connections_per_ip_per_minute=100
    )
    kept = [await ready(live, ana.token) for _ in range(3)]
    ws = await open_socket(live)
    await send_json(ws, {"type": "auth", "token": ana.token})
    assert await closed_with(ws) == 4429
    chat_ctx(live.bed).policy = replace(
        POLICY, connections_per_account_per_minute=100, connections_per_ip_per_minute=4
    )
    ws = await open_socket(live)  # the 5th from this IP within the minute (4 so far)
    assert await closed_with(ws) == 4429
    for k in kept:
        await k.close()
    await asyncio.sleep(0)


async def test_global_connection_ceiling(live: Live) -> None:
    ana, _, _ = await connected(live.bed)
    live.hub.max_connections = 1
    first = await ready(live, ana.token)
    second = await open_socket(live)
    assert await closed_with(second) == 4429
    await first.close()


async def test_unauthenticated_sockets_count_toward_the_ceiling(live: Live) -> None:
    """B-07: a socket that never authenticates still takes one of the global slots."""
    ana, _, _ = await connected(live.bed)
    live.hub.max_connections = 1
    silent = await open_socket(live)
    for _ in range(200):
        if live.hub.pending:
            break
        await asyncio.sleep(0.01)
    assert live.hub.total == 0 and len(live.hub.pending) == 1
    assert await closed_with(await open_socket(live)) == 4429
    await silent.close()
    for _ in range(200):
        if not live.hub.pending:
            break
        await asyncio.sleep(0.01)
    kept = await ready(live, ana.token)  # the slot is free again
    assert live.hub.total == 1 and not live.hub.pending
    await kept.close()
