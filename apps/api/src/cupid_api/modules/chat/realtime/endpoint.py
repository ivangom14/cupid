"""`GET /api/v1/chat/socket` (WebSocket), contract 09 §5.

Order of defences: `Origin` (before accepting) → IP limit → global ceiling → first frame `auth`
within 10 s → admission (live session, requirements, suspension, `contact`) → per-account
connection limit → `ready`. Afterwards every operation re-runs the admission with the stored
token and then calls EXACTLY the services and limits of the HTTP routes. Content is never logged.
"""

import asyncio
import contextlib
import logging
import uuid

from fastapi import FastAPI, WebSocket
from pydantic import ValidationError

from cupid_api.modules.chat.application import limits, messages, reading
from cupid_api.modules.chat.application.errors import ChatError
from cupid_api.modules.chat.presentation.mapping import to_message
from cupid_api.modules.chat.realtime import frames as f
from cupid_api.modules.chat.realtime.frames import Close
from cupid_api.modules.chat.realtime.hub import ChatHub, Connection

logger = logging.getLogger("cupid_api.chat.realtime")

SOCKET_PATH = "/api/v1/chat/socket"


def _client_ip(ws: WebSocket, trusted_hops: int) -> str:
    if trusted_hops > 0:
        parts = [p.strip() for p in ws.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(parts) >= trusted_hops:
            return parts[-trusted_hops]
    return ws.client.host if ws.client else "unknown"


class _Gone(Exception):
    """The peer left or sent something that ends the socket (already closed or to close)."""


async def _receive(ws: WebSocket, wait_seconds: float, max_bytes: int) -> str | None:
    """Next text frame. None = a frame that is not valid text (binary); raises `_Gone` on
    disconnect or timeout (`asyncio.TimeoutError` propagates to the caller)."""
    message = await asyncio.wait_for(ws.receive(), wait_seconds)
    if message["type"] == "websocket.disconnect":
        raise _Gone
    text = message.get("text")
    raw = message.get("bytes")
    size = len(text.encode("utf-8")) if text is not None else len(raw or b"")
    if size > max_bytes:
        await ws.close(code=Close.TOO_BIG)
        raise _Gone
    return text if isinstance(text, str) else None


async def serve(app: FastAPI, hub: ChatHub, ws: WebSocket) -> None:
    ctx = hub.ctx
    policy = ctx.policy
    settings = ctx.settings
    # 1. Origin: a browser always sends its page's origin; native iOS/Android (React Native) send
    # the API's own origin (e.g. https://TS_HOST:8443), so it must be in CORS_ORIGINS too. Not
    # allowed ⇒ refused before the handshake completes (HTTP 403). No cookies on the socket.
    origin = ws.headers.get("origin")
    if origin is not None and origin not in settings.cors_origins:
        # The origin is not personal data; without this line a misconfigured CORS_ORIGINS only
        # shows up as an app that keeps «Reconectando…».
        logger.warning("chat socket refused: origin not in CORS_ORIGINS", extra={"origin": origin})
        await ws.close(code=1008)
        return
    await ws.accept()
    now = hub.now()
    ip = _client_ip(ws, settings.trusted_proxy_hops)
    limiter = hub.identity.limiter
    if (
        hub.full
        or limiter.hit(f"chat:ws:ip:{ip}", policy.connections_per_ip_per_minute, 60, now)
        is not None
    ):
        await ws.close(code=Close.TOO_MANY)
        return
    conn: Connection | None = None
    hub.pending.add(ws)  # no await since the ceiling check
    try:
        conn = await _authenticate(hub, ws, ip)
        if conn is None:
            return
        await _loop(hub, ws, conn)
    except (_Gone, asyncio.CancelledError):
        pass
    except Exception as exc:  # never the exception text: it could carry content
        logger.error("chat socket failed", extra={"error": type(exc).__name__})
        if conn is not None:
            await hub.close(conn, 1011, "error")
    finally:
        hub.pending.discard(ws)
        if conn is not None:
            hub.unregister(conn)
            conn.closing = True


async def _authenticate(hub: ChatHub, ws: WebSocket, ip: str) -> Connection | None:
    policy = hub.ctx.policy
    try:
        raw = await _receive(ws, policy.auth_timeout_seconds, policy.max_frame_bytes)
    except TimeoutError:
        await ws.close(code=Close.AUTH_TIMEOUT)
        return None
    try:
        frame = f.ChatClientFrame.model_validate_json(raw if raw is not None else b"\xff").root
    except ValidationError:
        await ws.close(code=Close.PROTOCOL)
        return None
    if not isinstance(frame, f.ChatAuthFrame):
        await ws.close(code=Close.UNAUTHENTICATED)
        return None
    verdict = await hub.admit(frame.token)
    if isinstance(verdict, Close):
        await ws.close(code=verdict)
        return None
    if (
        hub.identity.limiter.hit(
            f"chat:ws:acc:{verdict.account_id}",
            policy.connections_per_account_per_minute,
            60,
            hub.now(),
        )
        is not None
    ):
        await ws.close(code=Close.TOO_MANY)
        return None
    conn = Connection(
        ws=ws,
        account_id=verdict.account_id,
        session_id=verdict.session_id,
        token=frame.token,
        token_expires_at=verdict.token_expires_at,
        ip=ip,
    )
    hub.pending.discard(ws)  # `register` counts it before its first await
    await hub.register(conn)
    with contextlib.suppress(Exception):  # the outbox reader starts with the first socket
        await hub.app.state.chat_outbox.ensure_started()
    await hub.send(
        conn,
        f.ChatReadyFrame(heartbeat_seconds=policy.heartbeat_seconds, policy_version=policy.version),
    )
    return conn


async def _loop(hub: ChatHub, ws: WebSocket, conn: Connection) -> None:
    policy = hub.ctx.policy
    while not conn.closing:
        try:
            raw = await _receive(ws, policy.idle_timeout_seconds, policy.max_frame_bytes)
        except TimeoutError:
            await hub.close(conn, Close.GOING_AWAY, "idle")
            return
        try:
            frame = f.ChatClientFrame.model_validate_json(raw if raw is not None else b"\xff").root
        except ValidationError:
            conn.invalid_frames += 1
            if conn.invalid_frames >= policy.max_invalid_frames:
                await hub.close(conn, Close.PROTOCOL, "invalid frames")
                return
            await hub.send(conn, f.ChatErrorFrame(code="invalid_frame"))
            continue
        if isinstance(frame, f.ChatPingFrame):
            await hub.send(conn, f.ChatPongFrame())
        elif isinstance(frame, f.ChatAuthFrame):
            conn.invalid_frames += 1  # already authenticated: not allowed again
            await hub.send(conn, f.ChatErrorFrame(code="invalid_frame"))
            if conn.invalid_frames >= policy.max_invalid_frames:
                await hub.close(conn, Close.PROTOCOL, "invalid frames")
                return
        else:
            # Rate limit FIRST (D-03): a limited frame never costs a database admission.
            ref = (
                frame.client_message_id
                if isinstance(frame, f.ChatSendFrame)
                else frame.conversation_id
            )
            try:
                if isinstance(frame, f.ChatSendFrame):
                    limits.enforce_send(hub.ctx, conn.account_id, hub.now())
                else:
                    limits.enforce_read(hub.ctx, conn.account_id, hub.now())
            except ChatError as exc:
                await hub.send(conn, _error(exc, ref))
                continue
            verdict = await hub.recheck(conn)
            if verdict is not None:
                await hub.close(conn, verdict, "revalidated")
                return
            await _operation(hub, conn, frame)


def _error(exc: ChatError, ref: uuid.UUID) -> f.ChatErrorFrame:
    return f.ChatErrorFrame(
        code=exc.code.value, ref=ref, retry_after_seconds=exc.retry_after_seconds
    )


async def _operation(
    hub: ChatHub, conn: Connection, frame: f.ChatSendFrame | f.ChatReadFrame
) -> None:
    ctx = hub.ctx
    now = hub.now()
    ref = frame.client_message_id if isinstance(frame, f.ChatSendFrame) else frame.conversation_id
    try:
        if isinstance(frame, f.ChatSendFrame):
            async with hub.sessions()() as session:
                result = await messages.send_message(
                    session,
                    ctx,
                    conn.account_id,
                    frame.conversation_id,
                    frame.client_message_id,
                    frame.body,
                    now,
                )
            await hub.send(
                conn,
                f.ChatAckFrame(
                    ref=frame.client_message_id,
                    message=to_message(result.message, result.ref, conn.account_id),
                    replayed=result.replayed,
                ),
            )
        else:
            async with hub.sessions()() as session:
                await reading.mark_read(
                    session, ctx, conn.account_id, frame.conversation_id, frame.up_to_seq, now
                )
    except ChatError as exc:
        await hub.send(conn, _error(exc, ref))
    except Exception as exc:  # never the text: it could carry the message
        logger.error("chat operation failed", extra={"error": type(exc).__name__})
        await hub.send(conn, f.ChatErrorFrame(code="internal_error", ref=ref))
