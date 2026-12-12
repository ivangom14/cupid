"""Assignment-bound signed media URLs (contract §4).

HMAC-SHA-256 over `assignmentId|slot|position|variant|exp|photoId` with a key DERIVED differently
from the one of `/media/photos` (a signature of one never opens the other). `exp` is aligned to
half-TTL steps (stable, cacheable URLs) and never exceeds the assignment's own expiry. The media
endpoint additionally checks in the database, on every request, that the assignment is open and
current, the pair active, the account active and the photo `ready` at that position.
"""

import hashlib
import hmac
from datetime import UTC, datetime
from uuid import UUID

from cupid_api.modules.profiles.domain.catalog import PhotoVariant

MEDIA_PATH = "/api/v1/media/assignments"


class AssignmentMediaSigner:
    def __init__(self, key: bytes, ttl_seconds: int) -> None:
        self._key = key
        self._ttl = ttl_seconds
        self._interval = max(1, ttl_seconds // 2)

    def expires_at(self, now: datetime, assignment_expires_at: datetime) -> datetime:
        """`min(aligned now + [TTL/2, TTL], assignment expiry)`."""
        step = int(now.timestamp()) // self._interval
        aligned = datetime.fromtimestamp((step + 2) * self._interval, tz=UTC)
        return min(aligned, assignment_expires_at)

    def _mac(
        self,
        assignment_id: UUID,
        slot: str,
        position: int,
        variant: PhotoVariant,
        exp: int,
        photo_id: UUID,
    ) -> str:
        message = f"{assignment_id}|{slot}|{position}|{variant.value}|{exp}|{photo_id}".encode()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    def sign(
        self,
        assignment_id: UUID,
        slot: str,
        position: int,
        variant: PhotoVariant,
        photo_id: UUID,
        exp: datetime,
    ) -> str:
        """Relative URL (path + query)."""
        stamp = int(exp.timestamp())
        sig = self._mac(assignment_id, slot, position, variant, stamp, photo_id)
        return (
            f"{MEDIA_PATH}/{assignment_id}/{slot}/{position}/{variant.value}?exp={stamp}&sig={sig}"
        )

    def in_window(self, exp: int, now: datetime) -> bool:
        stamp = int(now.timestamp())
        return stamp < exp <= stamp + 2 * self._ttl

    def verify(
        self,
        assignment_id: UUID,
        slot: str,
        position: int,
        variant: PhotoVariant,
        photo_id: UUID,
        exp: int,
        sig: str,
        now: datetime,
    ) -> bool:
        if not self.in_window(exp, now):
            return False
        expected = self._mac(assignment_id, slot, position, variant, exp, photo_id).encode()
        return hmac.compare_digest(expected, sig.lower().encode())

    @staticmethod
    def max_age(exp: int, now: datetime) -> int:
        return max(0, exp - int(now.timestamp()))
