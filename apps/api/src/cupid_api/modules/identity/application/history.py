"""Opaque cursor of the consent history (the last record id seen; records are append-only)."""

import base64
import binascii

from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode


def encode_history_cursor(record_id: int) -> str:
    return base64.urlsafe_b64encode(f"c1:{record_id}".encode()).decode().rstrip("=")


def decode_history_cursor(cursor: str | None) -> int | None:
    if cursor is None:
        return None
    invalid = AuthError(422, AuthErrorCode.INVALID_REQUEST, "Invalid cursor.")
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise invalid from None
    prefix, _, value = raw.partition(":")
    if prefix != "c1" or not value.isascii() or not value.isdigit() or len(value) > 18:
        raise invalid
    return int(value)
