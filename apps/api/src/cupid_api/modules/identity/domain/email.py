"""Email normalization and validation (syntax only, no DNS)."""

import unicodedata

from email_validator import EmailNotValidError, validate_email

from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode

MAX_EMAIL_LENGTH = 254


def normalize_email(raw: str) -> str:
    """Trim, NFC, lower-case. Dots and `+tags` are never stripped (they may be significant)."""
    return unicodedata.normalize("NFC", raw.strip()).lower()


def parse_email(raw: str) -> str:
    """Return the normalized email or raise `email_invalid`."""
    candidate = normalize_email(raw)
    if not candidate or len(candidate) > MAX_EMAIL_LENGTH:
        raise _invalid()
    try:
        result = validate_email(candidate, check_deliverability=False, allow_quoted_local=False)
    except EmailNotValidError:
        raise _invalid() from None
    normalized = normalize_email(result.normalized)
    if len(normalized) > MAX_EMAIL_LENGTH:
        raise _invalid()
    return normalized


def try_parse_email(raw: str) -> str | None:
    try:
        return parse_email(raw)
    except AuthError:
        return None


def mask_email(email: str) -> str:
    """`alice@example.com` -> `a***@example.com` (for hints; never the full address)."""
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}" if domain else "***"


def _invalid() -> AuthError:
    return AuthError(422, AuthErrorCode.EMAIL_INVALID, "The email address is not valid.")
