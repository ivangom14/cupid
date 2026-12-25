"""Wiring of the real-time layer: hub as notifier, listeners, signal, route, OpenAPI frames and
the background loops (`realtime_lifespan`)."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket

from cupid_api.core.jobs import Job, jobs_of
from cupid_api.modules.chat.realtime.endpoint import SOCKET_PATH, serve
from cupid_api.modules.chat.realtime.frames import install_openapi_frames
from cupid_api.modules.chat.realtime.hub import DEFAULT_MAX_CONNECTIONS, ChatHub
from cupid_api.modules.chat.realtime.triggers import (
    ChatSafetyListener,
    ChatSocketsLifecycle,
    OutboxReader,
)
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.application.signals import (
    subscribe_sessions_revoked,
    unsubscribe_sessions_revoked,
)

logger = logging.getLogger("cupid_api.chat.realtime")

OUTBOX_EVERY_SECONDS = 2.0


def install_realtime(app: FastAPI, identity: IdentityContainer) -> ChatHub:
    """Called by `install_chat`. Returns the hub (also in `app.state.chat_hub`)."""
    max_connections = getattr(
        app.state.settings, "chat_ws_max_connections", DEFAULT_MAX_CONNECTIONS
    )
    hub = ChatHub(app, max_connections=max_connections)
    outbox = OutboxReader(hub)
    app.state.chat_hub = hub
    app.state.chat_outbox = outbox

    async def chat_socket(websocket: WebSocket) -> None:
        await serve(app, hub, websocket)

    app.add_api_websocket_route(SOCKET_PATH, chat_socket, name="chat_socket")
    app.state.safety.listeners.append(ChatSafetyListener(hub, outbox))
    lifecycle = ChatSocketsLifecycle(hub)
    # FIRST of all: it must read the conversations before connections/chat delete them.
    identity.listeners.insert(0, lifecycle)
    app.state.chat_sockets_lifecycle = lifecycle  # strong reference
    subscribe_sessions_revoked(hub.on_sessions_revoked)
    install_openapi_frames(app)
    return hub


async def _sweep_loop(hub: ChatHub, every: float, job: Job) -> None:
    while True:
        await asyncio.sleep(every)
        try:
            with job.run():
                await hub.sweep()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("chat sweep failed", extra={"error": type(exc).__name__})


async def _outbox_loop(outbox: OutboxReader, job: Job) -> None:
    while True:
        try:
            with job.run():
                await outbox.poll()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("chat outbox failed", extra={"error": type(exc).__name__})
        await asyncio.sleep(OUTBOX_EVERY_SECONDS)


@asynccontextmanager
async def realtime_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Background loops: sweep every `revalidate_every_seconds` and the outbox reader. Off with
    `app_env == "test"` or an interval of 0 (tests call `sweep()` / `poll()` directly)."""
    hub: ChatHub = app.state.chat_hub
    outbox: OutboxReader = app.state.chat_outbox
    every = hub.ctx.policy.revalidate_every_seconds
    tasks: list[asyncio.Task[None]] = []
    if app.state.settings.app_env != "test" and every > 0:
        try:
            await outbox.ensure_started()
        except Exception as exc:
            logger.error("chat outbox start failed", extra={"error": type(exc).__name__})
        jobs = jobs_of(app)
        sweep_job = jobs.register("chat-sweep", every)
        outbox_job = jobs.register("chat-outbox", OUTBOX_EVERY_SECONDS)
        tasks = [
            asyncio.create_task(_sweep_loop(hub, every, sweep_job), name="chat-sweep"),
            asyncio.create_task(_outbox_loop(outbox, outbox_job), name="chat-outbox"),
        ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        unsubscribe_sessions_revoked(hub.on_sessions_revoked)
        await hub.shutdown()
