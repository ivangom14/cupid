"""Refresh cookie, client type detection and the CSRF check for cookie-based refresh (web)."""

from datetime import datetime

from fastapi import Request, Response

from cupid_api.core.config import Settings
from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode, ClientType

COOKIE_NAME = "cupii_rt"
COOKIE_PATH = "/api/v1/auth"
CLIENT_HEADER = "X-Cupii-Client"


def client_type_of(request: Request) -> ClientType:
    value = request.headers.get(CLIENT_HEADER, "").strip().lower()
    return ClientType.WEB if value == "web" else ClientType.NATIVE


def set_refresh_cookie(
    response: Response, settings: Settings, token: str, expires_at: datetime, now: datetime
) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=max(0, int((expires_at - now).total_seconds())),
        path=COOKIE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="strict",
    )


def clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        COOKIE_NAME,
        path=COOKIE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="strict",
    )


def check_csrf(request: Request, settings: Settings) -> None:
    """Required whenever the refresh token travels in the cookie.

    1. `X-Cupii-Client: web` must be present (a custom header forces a CORS preflight, so a
       cross-site form/`fetch` without credentials-mode CORS approval cannot send it).
    2. `Origin` must be present and one of the configured CORS origins.
    SameSite=Strict on the cookie is the first layer; these two are defence in depth.
    """
    origin = request.headers.get("origin")
    if (
        client_type_of(request) != ClientType.WEB
        or origin is None
        or origin not in settings.cors_origins
    ):
        raise AuthError(403, AuthErrorCode.CSRF_CHECK_FAILED, "Cross-site request rejected.")


def client_ip(request: Request, trusted_hops: int) -> str:
    """Peer address, or the N-th entry from the right of X-Forwarded-For (N trusted proxies)."""
    if trusted_hops > 0:
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= trusted_hops:
            return parts[-trusted_hops]
    return request.client.host if request.client else "unknown"


def device_label(user_agent: str | None, client_type: ClientType) -> str | None:
    """Coarse, non-identifying label for the session list (never the raw user agent)."""
    ua = (user_agent or "").lower()
    system = next(
        (
            label
            for needle, label in (
                ("iphone", "iPhone"),
                ("ipad", "iPad"),
                ("android", "Android"),
                ("windows", "Windows"),
                ("macintosh", "Mac"),
                ("mac os", "Mac"),
                ("cros", "ChromeOS"),
                ("linux", "Linux"),
            )
            if needle in ua
        ),
        None,
    )
    if client_type == ClientType.WEB:
        return f"Navegador en {system}" if system else "Navegador web"
    return system or "App móvil"
