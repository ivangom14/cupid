"""Devices and push tokens (ADR 0027 §7). Pure: no I/O.

A push token is a delivery address, not a credential, but it is still treated as confidential:
never returned by the API, never logged (only an 8-hex fingerprint), unique across accounts (the
latest authenticated registration on the device wins, so switching accounts on a phone moves the
token and the previous account stops receiving there).
"""

import hashlib
import re
from enum import StrEnum

# Expo push tokens: `ExponentPushToken[...]` (current) or `ExpoPushToken[...]`.
_EXPO_TOKEN = re.compile(r"^Expo(nent)?PushToken\[[A-Za-z0-9_\-]{10,180}\]$")


class PushProviderName(StrEnum):
    EXPO = "expo"


class DevicePlatform(StrEnum):
    IOS = "ios"
    ANDROID = "android"


class PushPermission(StrEnum):
    """What the operating system reported last (the server never assumes it is still granted)."""

    GRANTED = "granted"
    PROVISIONAL = "provisional"  # iOS quiet delivery
    DENIED = "denied"
    UNDETERMINED = "undetermined"


class DeviceStatus(StrEnum):
    ACTIVE = "active"
    SIGNED_OUT = "signed_out"  # its session ended (logout, revocation, suspension, password change)
    INVALID = "invalid"  # the provider said the token is no longer registered
    REPLACED = "replaced"  # the same token was registered by another account
    STALE = "stale"  # not refreshed for `device_stale_after`


DELIVERABLE_PERMISSIONS: frozenset[PushPermission] = frozenset(
    {PushPermission.GRANTED, PushPermission.PROVISIONAL}
)


def valid_token(provider: PushProviderName, token: str) -> bool:
    return provider == PushProviderName.EXPO and bool(_EXPO_TOKEN.match(token))


def token_hash(token: str) -> str:
    """SHA-256 hex of the token: the uniqueness key (the raw token is only read to send)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def fingerprint(token_digest: str) -> str:
    """The only representation allowed in logs."""
    return token_digest[:8]
