"""Administrative second factor (ADR 0034): parameters and code formats. Pure; the TOTP maths
and the encryption are `cryptography`'s (no own cryptography)."""

import base64
import hashlib
import secrets
from datetime import timedelta

ISSUER = "cupii"
SECRET_BYTES = 20
NONCE_BYTES = 12
DIGITS = 6
STEP_SECONDS = 30
STEP_WINDOW = 1  # accept the previous, current and next step
MAX_FAILURES = 5
LOCK_DURATION = timedelta(minutes=15)  # first lock; each further lock within a day doubles it
LOCK_ESCALATION_WINDOW = timedelta(hours=24)
MAX_LOCK_DURATION = timedelta(hours=24)
RECOVERY_CODES = 10
RECOVERY_BYTES = 10  # 80 random bits
ATTEMPTS_PER_MINUTE = 10


def lock_duration(previous_locks: int) -> timedelta:
    """15 min, then doubled for every earlier lock in the last 24 h, up to 24 h (second security
    review, Phase 15: a fixed lock allowed ~480 guesses a day with a stolen password)."""
    factor: int = 2 ** min(max(previous_locks, 0), 10)
    escalated: timedelta = LOCK_DURATION * factor
    return min(escalated, MAX_LOCK_DURATION)


def normalize_totp(code: str) -> str | None:
    """Six ASCII digits (spaces ignored), else None."""
    text = code.replace(" ", "")
    return text if len(text) == DIGITS and text.isascii() and text.isdigit() else None


def new_recovery_code() -> str:
    """16 base32 characters shown as XXXX-XXXX-XXXX-XXXX."""
    raw = base64.b32encode(secrets.token_bytes(RECOVERY_BYTES)).decode()
    return "-".join(raw[i : i + 4] for i in range(0, len(raw), 4))


def recovery_hash(code: str) -> bytes:
    """SHA-256 of the normalised code (enough for 80 random bits)."""
    normalized = code.replace("-", "").replace(" ", "").upper()
    return hashlib.sha256(normalized.encode()).digest()
