"""Phone numbers as a sign-in method (Phase 14B, ADR 0033).

Parsing and validation use `phonenumbers` (Google's libphonenumber metadata), never ad-hoc rules.
The canonical form is E.164 (`+34612345678`). Only numbers that can receive SMS (mobile or
"fixed line or mobile") of an allowed region are accepted: premium, toll-free, shared-cost and
VoIP numbers are refused, which also limits SMS pumping (toll fraud).
"""

import re
from collections.abc import Collection

import phonenumbers
from phonenumbers import NumberParseException, PhoneNumberType

from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode

E164_SQL_PATTERN = r"^\+[1-9][0-9]{6,14}$"
_E164 = re.compile(E164_SQL_PATTERN)
_SMS_TYPES = {PhoneNumberType.MOBILE, PhoneNumberType.FIXED_LINE_OR_MOBILE}
_REGION = re.compile(r"^[A-Z]{2}$")


def _invalid() -> AuthError:
    return AuthError(422, AuthErrorCode.PHONE_INVALID, "Enter a valid mobile number.")


def parse_phone(raw: str, region: str | None, allowed_regions: Collection[str]) -> str:
    """Normalize to E.164 or raise 422 `phone_invalid` / `phone_not_supported`.

    `region` (ISO 3166-1 alpha-2) is the country picked in the app; a number written with its own
    `+` prefix wins over it. The region of the *number* must be in `allowed_regions`.
    """
    text = (raw or "").strip()
    if not text or len(text) > 32:
        raise _invalid()
    default = (region or "").strip().upper() or None
    if default is not None and not _REGION.match(default):
        raise _invalid()
    try:
        number = phonenumbers.parse(text, default)
    except NumberParseException:
        raise _invalid() from None
    if not phonenumbers.is_valid_number(number):
        raise _invalid()
    if phonenumbers.number_type(number) not in _SMS_TYPES:
        raise _invalid()
    number_region = phonenumbers.region_code_for_number(number)
    if number_region not in {r.upper() for r in allowed_regions}:
        raise AuthError(
            422, AuthErrorCode.PHONE_NOT_SUPPORTED, "Numbers from this country are not supported."
        )
    e164 = phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
    if not _E164.match(e164):  # defensive: the library always returns E.164 here
        raise _invalid()
    return e164


def try_parse_phone(raw: str, region: str | None, allowed_regions: Collection[str]) -> str | None:
    try:
        return parse_phone(raw, region, allowed_regions)
    except AuthError:
        return None


def mask_phone(e164: str) -> str:
    """`+34612345678` -> `+34 ••• ••• 678` (shown to the owner; never logged)."""
    try:
        number = phonenumbers.parse(e164, None)
        prefix = f"+{number.country_code}"
    except NumberParseException:
        prefix = e164[:3]
    # Non-breaking spaces: the hint never wraps in the middle on narrow screens.
    nbsp = "\u00a0"
    return f"{prefix}{nbsp}•••{nbsp}•••{nbsp}{e164[-3:]}"


def region_of(e164: str) -> str | None:
    try:
        return phonenumbers.region_code_for_number(phonenumbers.parse(e164, None))
    except NumberParseException:
        return None
