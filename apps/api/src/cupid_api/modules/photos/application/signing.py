"""Signed, short-lived media URLs (HMAC-SHA-256 of `photoId|variant|exp`).

`exp` is aligned to half-TTL intervals so that URLs are stable (cacheable) within an interval and
every URL is valid between TTL/2 and TTL when issued. The signature is only half the check: the
media endpoint also verifies in the database that the photo is still available.
"""

import hashlib
import hmac
import uuid
from datetime import UTC, datetime

from cupid_api.modules.profiles.domain.catalog import PhotoVariant

MEDIA_PATH = "/api/v1/media/photos"


class MediaUrlSigner:
    def __init__(self, key: bytes, ttl_seconds: int) -> None:
        self._key = key
        self._ttl = ttl_seconds
        self._interval = max(1, ttl_seconds // 2)

    def expires_at(self, now: datetime) -> datetime:
        step = int(now.timestamp()) // self._interval
        return datetime.fromtimestamp((step + 2) * self._interval, tz=UTC)

    def _mac(self, photo_id: uuid.UUID, variant: PhotoVariant, exp: int) -> str:
        message = f"{photo_id}|{variant.value}|{exp}".encode()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    def sign(self, photo_id: uuid.UUID, variant: PhotoVariant, now: datetime) -> str:
        """Relative URL (path + query) for `variant`, valid until `expires_at(now)`."""
        exp = int(self.expires_at(now).timestamp())
        sig = self._mac(photo_id, variant, exp)
        return f"{MEDIA_PATH}/{photo_id}/{variant.value}?exp={exp}&sig={sig}"

    def verify(
        self, photo_id: uuid.UUID, variant: PhotoVariant, exp: int, sig: str, now: datetime
    ) -> bool:
        if exp <= int(now.timestamp()) or exp > int(now.timestamp()) + 2 * self._ttl:
            return False
        expected = self._mac(photo_id, variant, exp).encode()
        return hmac.compare_digest(expected, sig.lower().encode())

    def max_age(self, exp: int, now: datetime) -> int:
        return max(0, exp - int(now.timestamp()))
