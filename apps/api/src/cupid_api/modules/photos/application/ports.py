"""Ports of the photos module. Adapters live in `infrastructure/`."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

from cupid_api.modules.profiles.domain.catalog import PhotoVariant


@dataclass(frozen=True, slots=True)
class ProcessedImage:
    """Both WebP variants (no metadata) plus the dimensions of `full`."""

    full: bytes
    thumb: bytes
    width: int
    height: int


class ObjectStorage(Protocol):
    """Opaque blobs addressed by `(key, variant)`. Keys are random 32-hex strings.

    All methods are blocking (local disk); callers run them in a worker thread.
    """

    def put_atomic(self, key: str, variant: PhotoVariant, data: bytes) -> None:
        """Write so that readers see the whole object or nothing."""

    def open(self, key: str, variant: PhotoVariant) -> bytes | None:
        """The object's bytes, or None if it does not exist."""

    def exists(self, key: str, variant: PhotoVariant) -> bool: ...

    def delete(self, key: str) -> None:
        """Remove every variant of `key`. Idempotent; raises OSError if something cannot go."""

    def iter_keys(self) -> Iterator[tuple[str, float]]:
        """Every stored key with its last-modification time (epoch seconds)."""


class ImageProcessor(Protocol):
    async def process(self, data: bytes, declared_mime: str) -> ProcessedImage:
        """Validate and re-encode. Raises `ImageRejected` for anything not acceptable."""
