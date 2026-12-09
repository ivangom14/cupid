"""HTTP mapping of `AuthError` to `application/problem+json` (with `code`, `retryAfterSeconds`)."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from cupid_api.core.errors import problem_response
from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode
from cupid_api.modules.identity.presentation.cookies import clear_refresh_cookie


async def _handle(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AuthError)  # noqa: S101
    extra: dict[str, object] = {"code": exc.code.value}
    headers: dict[str, str] = {}
    if exc.retry_after_seconds is not None:
        extra["retryAfterSeconds"] = exc.retry_after_seconds
        headers["Retry-After"] = str(exc.retry_after_seconds)
    if exc.status == 401 and exc.code in (
        AuthErrorCode.NOT_AUTHENTICATED,
        AuthErrorCode.TOKEN_EXPIRED,
    ):
        headers["WWW-Authenticate"] = "Bearer"
    response = problem_response(
        exc.status, exc.detail, instance=request.url.path, extra=extra, headers=headers or None
    )
    if exc.clear_refresh_cookie:
        clear_refresh_cookie(response, request.app.state.settings)
    return response


def register_identity_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AuthError, _handle)
