"""Password policy: length 10-128, no composition rules, no common passwords, not the email."""

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode

MIN_LENGTH = 10
MAX_LENGTH = 128
_COMMON_FILE = Path(__file__).with_name("common_passwords.txt")
_TRAILING_NON_LETTERS = re.compile(r"[^a-z]+$")
_NON_ALNUM = re.compile(r"[^a-z0-9]")


def normalize_password(password: str) -> str:
    """NFKC so visually identical passwords hash identically across keyboards/platforms."""
    return unicodedata.normalize("NFKC", password)


@lru_cache(maxsize=1)
def _common() -> frozenset[str]:
    lines = _COMMON_FILE.read_text(encoding="utf-8").splitlines()
    return frozenset(x.strip().casefold() for x in lines if x.strip() and not x.startswith("#"))


def _is_common(password: str) -> bool:
    folded = password.casefold()
    common = _common()
    if folded in common:
        return True
    squashed = _NON_ALNUM.sub("", folded)
    base = _TRAILING_NON_LETTERS.sub("", folded)
    if squashed in common or base in common:
        return True
    # Single repeated character or a tiny alphabet (aaaaaaaaaa, 1212121212).
    return len(set(squashed or folded)) <= 2


def validate_password(password: str, email: str | None) -> None:
    """Raise `AuthError` (422, specific code) if the password is not acceptable."""
    pw = normalize_password(password)
    if len(pw) < MIN_LENGTH:
        raise _err(AuthErrorCode.PASSWORD_TOO_SHORT, "Password must have at least 10 characters.")
    if len(pw) > MAX_LENGTH:
        raise _err(AuthErrorCode.PASSWORD_TOO_LONG, "Password must have at most 128 characters.")
    if email:
        folded = pw.casefold()
        local = email.split("@", 1)[0]
        if email in folded or (len(local) >= 4 and local in folded):
            raise _err(
                AuthErrorCode.PASSWORD_CONTAINS_EMAIL, "Password must not contain the email."
            )
    if _is_common(pw):
        raise _err(AuthErrorCode.PASSWORD_TOO_COMMON, "That password is too common.")


def _err(code: AuthErrorCode, detail: str) -> AuthError:
    return AuthError(422, code, detail)
