"""Pure-ASGI middlewares: request id + access log + error safety net, security headers."""

import logging
import re
import time
import traceback
import uuid
from typing import Any

from sqlalchemy.exc import DBAPIError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from cupid_api.core.errors import problem_response, unhandled_problem
from cupid_api.core.logging import request_id_var

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
access_logger = logging.getLogger("cupid_api.access")
error_logger = logging.getLogger("cupid_api.errors")


def log_unhandled(exc: BaseException) -> None:
    """Log an unhandled error without user data.

    Driver messages can quote row values (`DETAIL: Failing row contains (…)`) or statement
    parameters, so database errors keep only their type, SQLSTATE and stack frames.
    """
    if isinstance(exc, DBAPIError):
        orig = exc.orig
        error_logger.error(
            "unhandled database error",
            extra={
                "error_type": type(orig if orig is not None else exc).__name__,
                "sqlstate": getattr(orig, "sqlstate", None),
                "trace": "".join(traceback.format_tb(exc.__traceback__)),
            },
        )
        return
    error_logger.error("unhandled exception", exc_info=exc)  # stack goes to logs only


def resolve_request_id(incoming: str | None) -> str:
    if incoming and _VALID_REQUEST_ID.fullmatch(incoming):
        return incoming
    return str(uuid.uuid4())


class RequestContextMiddleware:
    """Sets the request id (contextvar + response header), logs access, catches crashes."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = next(
            (v.decode("latin-1") for k, v in scope["headers"] if k == b"x-request-id"), None
        )
        request_id = resolve_request_id(incoming)
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        status = 500
        started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal status, started
            if message["type"] == "http.response.start":
                started = True
                status = message["status"]
                headers: list[Any] = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            try:
                await self.app(scope, receive, send_wrapper)
            except Exception as exc:
                log_unhandled(exc)
                if started:
                    raise
                response = unhandled_problem(scope["path"])
                await response(scope, receive, send_wrapper)
        finally:
            access_logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                },
            )
            request_id_var.reset(token)


class SecurityHeadersMiddleware:
    HEADERS = (
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"DENY"),
        (b"referrer-policy", b"no-referrer"),
        (b"cache-control", b"no-store"),
    )

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                existing = {k.lower() for k, _ in message.get("headers", [])}
                extra = [h for h in self.HEADERS if h[0] not in existing]
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        await self.app(scope, receive, send_wrapper)


class _BodyTooLargeError(Exception):
    pass


class BodySizeLimitMiddleware:
    """Cut oversized request bodies off early with 413, before the app parses them.

    Checks `Content-Length` up front and counts streamed bytes (chunked bodies too). Paths in
    `exempt` (e.g. photo content, which streams and enforces its own larger limit) are skipped.
    """

    def __init__(
        self, app: ASGIApp, max_bytes: int, exempt: tuple[re.Pattern[str], ...] = ()
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.exempt = exempt

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or any(p.match(scope["path"]) for p in self.exempt):
            await self.app(scope, receive, send)
            return
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = -1
                if declared > self.max_bytes:
                    await self._reject(scope, receive, send)
                    return
        received = 0
        too_large = False
        replied = False

        async def limited_receive() -> Message:
            nonlocal received, too_large
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    too_large = True
                    raise _BodyTooLargeError
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal replied
            if too_large:  # whatever the app answers (e.g. «error parsing the body»), it is a 413
                if not replied:
                    replied = True
                    await self._reject(scope, receive, send)
                return
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except _BodyTooLargeError:
            pass
        except Exception:
            if not too_large:
                raise
        if too_large and not replied:
            await self._reject(scope, receive, send)

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send) -> None:
        response = problem_response(413, "The request body is too large.", instance=scope["path"])
        await response(scope, receive, send)
