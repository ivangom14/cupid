"""Access tokens: short-lived HS256 JWTs (PyJWT). Revocation is enforced against the DB."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from cupid_api.modules.identity.application.ports import AccessClaims
from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode

_REQUIRED = ["exp", "iat", "sub", "sid", "iss", "aud"]


def _not_authenticated(code: AuthErrorCode = AuthErrorCode.NOT_AUTHENTICATED) -> AuthError:
    return AuthError(401, code, "Authentication required.")


class JwtTokenIssuer:
    def __init__(self, *, secret: bytes, issuer: str, audience: str, ttl_seconds: int) -> None:
        self._secret = secret
        self._issuer = issuer
        self._audience = audience
        self._ttl = timedelta(seconds=ttl_seconds)

    def issue(self, account_id: UUID, session_id: UUID, now: datetime) -> tuple[str, datetime]:
        expires_at = now + self._ttl
        payload = {
            "iss": self._issuer,
            "aud": self._audience,
            "sub": str(account_id),
            "sid": str(session_id),
            "iat": int(now.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        return jwt.encode(payload, self._secret, algorithm="HS256"), expires_at

    def verify(self, token: str, now: datetime) -> AccessClaims:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=["HS256"],  # never trust the token's `alg` header
                audience=self._audience,
                issuer=self._issuer,
                # Time claims are checked below against the injectable clock.
                options={
                    "require": _REQUIRED,
                    "verify_exp": False,
                    "verify_iat": False,
                    "verify_nbf": False,
                },
            )
            account_id = UUID(str(claims["sub"]))
            session_id = UUID(str(claims["sid"]))
            issued_at = datetime.fromtimestamp(int(claims["iat"]), UTC)
            expires_at = datetime.fromtimestamp(int(claims["exp"]), UTC)
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError, OSError):
            raise _not_authenticated() from None
        if expires_at <= now:
            raise _not_authenticated(AuthErrorCode.TOKEN_EXPIRED)
        return AccessClaims(account_id, session_id, issued_at, expires_at)
