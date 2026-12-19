"""HTTP mapping of `ConnectionError_` to `application/problem+json` with `code`."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from cupid_api.core.errors import problem_response
from cupid_api.modules.connections.application.errors import ConnectionError_


async def _handle(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ConnectionError_)  # noqa: S101
    extra: dict[str, object] = {"code": exc.code.value}
    headers: dict[str, str] = {}
    if exc.retry_after_seconds is not None:
        extra["retryAfterSeconds"] = exc.retry_after_seconds
        headers["Retry-After"] = str(exc.retry_after_seconds)
    if exc.match_id is not None:
        extra["matchId"] = str(exc.match_id)
    return problem_response(
        exc.status, exc.detail, instance=request.url.path, extra=extra, headers=headers or None
    )


def register_connections_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ConnectionError_, _handle)
