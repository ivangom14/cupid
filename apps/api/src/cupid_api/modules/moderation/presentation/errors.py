"""HTTP mapping of the moderation errors to `application/problem+json` with `code`."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from cupid_api.core.errors import problem_response
from cupid_api.modules.moderation.domain.errors import ModerationError
from cupid_api.modules.profiles.domain.errors import ProfileTextNotAllowedError


async def _handle(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ModerationError)  # noqa: S101
    extra: dict[str, object] = {"code": exc.code.value, **exc.extra}
    headers: dict[str, str] = {}
    if exc.retry_after_seconds is not None:
        extra["retryAfterSeconds"] = exc.retry_after_seconds
        headers["Retry-After"] = str(exc.retry_after_seconds)
    return problem_response(
        exc.status, exc.detail, instance=request.url.path, extra=extra, headers=headers or None
    )


async def _text_not_allowed(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ProfileTextNotAllowedError)  # noqa: S101
    return problem_response(
        422,
        "Links and e-mail addresses are not allowed in public texts.",
        instance=request.url.path,
        extra={"code": "profile_text_not_allowed", "field": exc.field},
    )


def register_moderation_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ModerationError, _handle)
    app.add_exception_handler(ProfileTextNotAllowedError, _text_not_allowed)
