"""Ports (interfaces) the identity use cases depend on. Adapters live in `infrastructure/`."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True, slots=True)
class OutboundEmail:
    to: str
    subject: str
    body: str
    """Plain-text part (always present: some clients and filters only read it)."""
    html: str | None = None
    """Optional HTML alternative (Phase 14 branded templates)."""
    kind: str = "generic"
    """Template name for logs/metrics (`verification_code`, …). Never the address or the body."""

    def __repr__(self) -> str:  # never leak the address or the body (codes) into logs
        return f"OutboundEmail(subject={self.subject!r})"


class EmailSender(Protocol):
    async def send(self, message: OutboundEmail) -> None: ...


@dataclass(frozen=True, slots=True)
class OutboundSms:
    """Phase 14B: one SMS. Composed when sending; never stored, never logged."""

    to: str
    """E.164."""
    body: str
    kind: str = "phone_code"

    def __repr__(self) -> str:  # never leak the number or the body (code) into logs
        return f"OutboundSms(kind={self.kind!r})"


class SmsDeliveryError(Exception):
    """The provider refused or could not take the message. Carries no number, body or code."""


class SmsSender(Protocol):
    """Port of the SMS provider (ADR 0033): swap providers without touching the use cases."""

    async def send(self, message: OutboundSms) -> None: ...


class Clock(Protocol):
    def now(self) -> datetime:
        """Timezone-aware UTC."""
        ...


class PasswordHasher(Protocol):
    dummy_hash: str
    """A valid hash of a random password, used to equalize timing for unknown accounts."""

    async def hash(self, password: str) -> str: ...

    async def verify(self, password_hash: str, password: str) -> bool: ...

    def needs_rehash(self, password_hash: str) -> bool: ...


class BreachedPasswordChecker(Protocol):
    async def is_breached(self, password: str) -> bool: ...


@dataclass(frozen=True, slots=True)
class AccessClaims:
    account_id: UUID
    session_id: UUID
    issued_at: datetime
    expires_at: datetime


class TokenIssuer(Protocol):
    def issue(self, account_id: UUID, session_id: UUID, now: datetime) -> tuple[str, datetime]: ...

    def verify(self, token: str, now: datetime) -> AccessClaims:
        """Raise `AuthError` 401 `token_expired` / `not_authenticated`."""
        ...


@dataclass(frozen=True, slots=True)
class OidcClaims:
    subject: str
    email: str | None
    email_verified: bool
    nonce: str | None


class OidcVerificationError(Exception):
    """The ID token is not acceptable (signature, iss, aud, exp, ...). Carries no token data."""


class OidcVerifier(Protocol):
    async def verify(self, id_token: str, audiences: list[str]) -> OidcClaims: ...


class RateLimiter(Protocol):
    def hit(self, key: str, limit: int, window_seconds: int, now: datetime) -> int | None:
        """Count one attempt. Return None if allowed, else seconds until it is allowed again."""
        ...


class RegistrationGuard(Protocol):
    """Phase 13 (B-01): a check another module (safety) registers to refuse a NEW account.

    `identifiers` are `(kind, value)` pairs: `("email", normalized)` or `("oidc", "p:subject")`.
    Called inside the sign-up transaction after the email lookup took its row lock, so a deletion
    committing concurrently is already visible. Must not commit; must not reveal anything itself.
    """

    async def refuses(
        self, session: AsyncSession, identifiers: list[tuple[str, str]], now: datetime
    ) -> bool: ...
