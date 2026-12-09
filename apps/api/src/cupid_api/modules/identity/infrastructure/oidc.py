"""OIDC ID-token verification for Apple and Google with PyJWT + JWKS.

Checks signature (RS256 only), `iss`, `aud`, `exp`, `iat`; the nonce is compared by the service.
Time claims use the injectable clock (not PyJWT's wall clock).
"""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Protocol

import jwt

from cupid_api.modules.identity.application.ports import (
    Clock,
    OidcClaims,
    OidcVerificationError,
)

APPLE_ISSUERS = ("https://appleid.apple.com",)
APPLE_JWKS_URL = "https://appleid.apple.com/auth/keys"
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
_LEEWAY_SECONDS = 60


class SigningKey(Protocol):
    @property
    def key(self) -> Any: ...


class KeyResolver(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> SigningKey: ...


class JwksOidcVerifier:
    def __init__(
        self,
        *,
        issuers: Sequence[str],
        clock: Clock,
        jwks_url: str | None = None,
        key_resolver: KeyResolver | None = None,
    ) -> None:
        if key_resolver is None:
            if jwks_url is None:
                msg = "jwks_url or key_resolver is required"
                raise ValueError(msg)
            key_resolver = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=3600, timeout=5)
        self._resolver = key_resolver
        self._issuers = list(issuers)
        self._clock = clock

    async def verify(self, id_token: str, audiences: list[str]) -> OidcClaims:
        try:
            return await asyncio.to_thread(self._verify, id_token, audiences)
        except OidcVerificationError:
            raise
        except Exception:
            # Any failure (network, malformed token, bad claims) is just "not acceptable".
            raise OidcVerificationError from None

    def _verify(self, id_token: str, audiences: list[str]) -> OidcClaims:
        if not audiences:
            raise OidcVerificationError
        signing_key = self._resolver.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=audiences,
            issuer=self._issuers,
            options={
                "require": ["exp", "iat", "iss", "aud", "sub"],
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
            },
        )
        now = self._clock.now().timestamp()
        expires_at = datetime.fromtimestamp(float(claims["exp"]), UTC).timestamp()
        issued_at = datetime.fromtimestamp(float(claims["iat"]), UTC).timestamp()
        if expires_at + _LEEWAY_SECONDS <= now or issued_at - _LEEWAY_SECONDS > now:
            raise OidcVerificationError
        subject = claims["sub"]
        if not isinstance(subject, str) or not subject or len(subject) > 255:
            raise OidcVerificationError
        email = claims.get("email")
        nonce = claims.get("nonce")
        return OidcClaims(
            subject=subject,
            email=email.strip().lower() if isinstance(email, str) and email.strip() else None,
            email_verified=_truthy(claims.get("email_verified")),
            nonce=nonce if isinstance(nonce, str) else None,
        )


def _truthy(value: object) -> bool:
    return value is True or (isinstance(value, str) and value.lower() == "true")
