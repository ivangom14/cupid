"""Age rules. Always evaluated with the server's UTC date (the device clock never counts)."""

import re
from datetime import date

from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode

ADULT_AGE = 18
MIN_BIRTH_YEAR = 1900
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def age_on(birth: date, today: date) -> int:
    """Completed years. Born on 29 Feb: the birthday counts from 1 March in common years."""
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def parse_birth_date(raw: str, today: date) -> date:
    """Validate an ISO `YYYY-MM-DD` birth date: real, not in the future, plausible, 18+."""
    birth = parse_plausible_birth_date(raw, today)
    if age_on(birth, today) < ADULT_AGE:
        raise _err(AuthErrorCode.UNDERAGE, "You must be at least 18 years old.")
    return birth


def parse_plausible_birth_date(raw: str, today: date) -> date:
    """Format, real date, plausible and not in the future, whatever the age (support tooling)."""
    if not _ISO.fullmatch(raw):
        raise _err(AuthErrorCode.BIRTH_DATE_INVALID, "The birth date must be YYYY-MM-DD.")
    try:
        birth = date.fromisoformat(raw)
    except ValueError:
        raise _err(AuthErrorCode.BIRTH_DATE_INVALID, "The birth date is not a real date.") from None
    if birth.year < MIN_BIRTH_YEAR:
        raise _err(AuthErrorCode.BIRTH_DATE_INVALID, "The birth date is not plausible.")
    if birth > today:
        raise _err(AuthErrorCode.BIRTH_DATE_IN_FUTURE, "The birth date is in the future.")
    return birth


def _err(code: AuthErrorCode, detail: str) -> AuthError:
    return AuthError(422, code, detail)
