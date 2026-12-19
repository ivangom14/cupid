"""Signed media URLs of recommendations and matches (ADR 0020 §7).

HMAC-SHA-256 over `kind|handle|side|position|variant|exp|photoId` with a key derived ONLY for this
surface (`Settings.connection_media_signing_key`). `exp` is aligned to half-TTL steps (stable,
cacheable URLs) and never exceeds the opportunity's expiry. The serving endpoint additionally checks
in the database, on EVERY request, that the recommendation/match is still authorised.

* `kind = recommendations`: `handle` = participant id, `side = other` (the photo of the person
  recommended to that participant).
* `kind = matches`: `handle` = match id, `side` ∈ {`low`, `high`} (the member of the match).
"""

import hashlib
import hmac
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from cupid_api.modules.profiles.domain.catalog import PhotoVariant

MEDIA_PATH = "/api/v1/media/connections"


class MediaKind(StrEnum):
    RECOMMENDATIONS = "recommendations"
    MATCHES = "matches"


class MediaSide(StrEnum):
    OTHER = "other"
    LOW = "low"
    HIGH = "high"


class ConnectionMediaSigner:
    def __init__(self, key: bytes, ttl_seconds: int) -> None:
        self._key = key
        self._ttl = ttl_seconds
        self._interval = max(1, ttl_seconds // 2)

    def expires_at(self, now: datetime, limit: datetime | None = None) -> datetime:
        """`min(aligned now + [TTL/2, TTL], limit)`."""
        step = int(now.timestamp()) // self._interval
        aligned = datetime.fromtimestamp((step + 2) * self._interval, tz=UTC)
        return aligned if limit is None else min(aligned, limit)

    def _mac(
        self,
        kind: MediaKind,
        handle: UUID,
        side: MediaSide,
        position: int,
        variant: PhotoVariant,
        exp: int,
        photo_id: UUID,
    ) -> str:
        message = (
            f"{kind.value}|{handle}|{side.value}|{position}|{variant.value}|{exp}|{photo_id}"
        ).encode()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    def sign(
        self,
        kind: MediaKind,
        handle: UUID,
        side: MediaSide,
        position: int,
        variant: PhotoVariant,
        photo_id: UUID,
        exp: datetime,
    ) -> str:
        """Relative URL (path + query)."""
        stamp = int(exp.timestamp())
        sig = self._mac(kind, handle, side, position, variant, stamp, photo_id)
        return (
            f"{MEDIA_PATH}/{kind.value}/{handle}/{side.value}/{position}/{variant.value}"
            f"?exp={stamp}&sig={sig}"
        )

    def in_window(self, exp: int, now: datetime) -> bool:
        stamp = int(now.timestamp())
        return stamp < exp <= stamp + 2 * self._ttl

    def verify(
        self,
        kind: MediaKind,
        handle: UUID,
        side: MediaSide,
        position: int,
        variant: PhotoVariant,
        photo_id: UUID,
        exp: int,
        sig: str,
        now: datetime,
    ) -> bool:
        if not self.in_window(exp, now):
            return False
        expected = self._mac(kind, handle, side, position, variant, exp, photo_id).encode()
        return hmac.compare_digest(expected, sig.lower().encode())

    @staticmethod
    def max_age(exp: int, now: datetime) -> int:
        return max(0, exp - int(now.timestamp()))
