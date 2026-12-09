"""Domain error carried to the HTTP layer as an RFC 9457 problem with a stable `code`."""

from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode


class AuthError(Exception):
    """An expected identity failure. `detail` is a neutral English sentence (never user data)."""

    def __init__(
        self,
        status: int,
        code: AuthErrorCode,
        detail: str,
        *,
        retry_after_seconds: int | None = None,
        clear_refresh_cookie: bool = False,
    ) -> None:
        super().__init__(f"{status} {code}")  # never include user data in the message
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after_seconds = retry_after_seconds
        self.clear_refresh_cookie = clear_refresh_cookie


def invalid_or_expired_code() -> AuthError:
    return AuthError(
        400, AuthErrorCode.INVALID_OR_EXPIRED_CODE, "The code is invalid or has expired."
    )


def invalid_credentials() -> AuthError:
    return AuthError(401, AuthErrorCode.INVALID_CREDENTIALS, "Invalid credentials.")


def rate_limited(retry_after_seconds: int) -> AuthError:
    return AuthError(
        429,
        AuthErrorCode.RATE_LIMITED,
        "Too many attempts. Try again later.",
        retry_after_seconds=retry_after_seconds,
    )
