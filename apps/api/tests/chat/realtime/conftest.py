"""WebSocket tests (Phase 9B): a REAL uvicorn server in the test's event loop serving the same
application (and fake clock, PostgreSQL) as the HTTP client; clients are `websockets`.

`bed` comes from the chat conftest (its `clean_tables` autouse fixture). Rate limiting is off by
default (`make_bed(rate_limit_enabled=True)` turns it on). The periodic loops never run in
tests (`app_env == "test"`): tests call `hub.sweep()` / `outbox.poll()` themselves.
"""

import asyncio
import socket
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import pytest
import uvicorn

from cupid_api.modules.chat.realtime.hub import ChatHub
from cupid_api.modules.chat.realtime.triggers import OutboxReader
from tests.chat.conftest import *  # noqa: F403  (fixtures)
from tests.matchmaking.helpers import Bed


@dataclass
class Live:
    bed: Bed
    port: int
    server: uvicorn.Server

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/api/v1/chat/socket"

    @property
    def hub(self) -> ChatHub:
        hub: ChatHub = self.bed.h.app.state.chat_hub
        return hub

    @property
    def outbox(self) -> OutboxReader:
        outbox: OutboxReader = self.bed.h.app.state.chat_outbox
        return outbox


async def start_server(bed: Bed) -> Live:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    config = uvicorn.Config(bed.h.app, lifespan="off", log_level="warning", ws_max_size=65536)
    server = uvicorn.Server(config)
    live = Live(bed, port, server)
    live._task = asyncio.create_task(server.serve(sockets=[sock]))  # type: ignore[attr-defined]
    for _ in range(500):
        if server.started:
            return live
        await asyncio.sleep(0.01)
    msg = "uvicorn did not start"
    raise RuntimeError(msg)


async def stop_server(live: Live) -> None:
    live.server.should_exit = True
    await asyncio.wait_for(live._task, 10)  # type: ignore[attr-defined]


@pytest.fixture
async def live(bed: Bed) -> AsyncIterator[Live]:
    server = await start_server(bed)
    try:
        yield server
    finally:
        await server.hub.shutdown()
        await stop_server(server)


@pytest.fixture
async def make_live(make_bed: Any) -> AsyncIterator[Any]:
    started: list[Live] = []

    async def factory(**overrides: Any) -> Live:
        server = await start_server(make_bed(**overrides))
        started.append(server)
        return server

    yield factory
    for server in started:
        await server.hub.shutdown()
        await stop_server(server)
