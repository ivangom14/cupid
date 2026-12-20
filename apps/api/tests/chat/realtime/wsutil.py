"""Small client helpers over `websockets` (no content is ever asserted from logs here)."""

import asyncio
import json
from typing import Any, cast

from websockets.asyncio.client import ClientConnection, connect
from websockets.typing import Origin

from tests.chat.realtime.conftest import Live

ORIGIN = "http://localhost:8081"  # the allowed origin of the test settings


async def open_socket(
    live: Live, *, origin: str | None = None, path_suffix: str = "", **kwargs: Any
) -> ClientConnection:
    return await connect(
        live.url + path_suffix,
        origin=cast("Origin | None", origin),
        max_size=2**20,
        open_timeout=5,
        **kwargs,
    )


async def send_json(ws: ClientConnection, frame: dict[str, Any]) -> None:
    await ws.send(json.dumps(frame))


async def frame(ws: ClientConnection, wait: float = 3.0) -> dict[str, Any]:
    data = json.loads(await asyncio.wait_for(ws.recv(), wait))
    assert isinstance(data, dict)
    return data


async def silence(ws: ClientConnection, seconds: float = 0.4) -> None:
    """No frame arrives (and the socket stays open) for `seconds`."""
    try:
        data = await asyncio.wait_for(ws.recv(), seconds)
    except TimeoutError:
        return
    msg = f"unexpected frame: {str(data)[:80]}"
    raise AssertionError(msg)


async def ready(live: Live, token: str, *, origin: str | None = None) -> ClientConnection:
    ws = await open_socket(live, origin=origin)
    await send_json(ws, {"type": "auth", "token": token})
    got = await frame(ws)
    assert got["type"] == "ready", got
    return ws


async def closed_with(ws: ClientConnection, wait: float = 5.0) -> int:
    """Drain until the socket closes; returns the close code."""
    await asyncio.wait_for(ws.wait_closed(), wait)
    assert ws.close_code is not None
    return int(ws.close_code)


def send_frame(conv: str, cid: str, body: str = "hola") -> dict[str, Any]:
    return {"type": "message.send", "conversationId": conv, "clientMessageId": cid, "body": body}
