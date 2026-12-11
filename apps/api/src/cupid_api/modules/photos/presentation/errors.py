"""HTTP mapping of `PhotoError` to `application/problem+json`."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from cupid_api.core.errors import problem_response
from cupid_api.modules.photos.domain.errors import PhotoError


async def _handle(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, PhotoError)  # noqa: S101
    extra: dict[str, object] = {"code": exc.code.value}
    headers: dict[str, str] = {}
    if exc.issues:
        extra["errors"] = [{"field": i.field, "code": i.code.value} for i in exc.issues]
    if exc.retry_after_seconds is not None:
        extra["retryAfterSeconds"] = exc.retry_after_seconds
        headers["Retry-After"] = str(exc.retry_after_seconds)
    return problem_response(
        exc.status, exc.detail, instance=request.url.path, extra=extra, headers=headers or None
    )


def register_photo_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(PhotoError, _handle)
