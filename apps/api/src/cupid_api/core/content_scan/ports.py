"""Port of a content scanner. Implementations must never log or retain the content."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ScanResult:
    flagged: bool
    labels: tuple[str, ...] = ()


class ContentScanner(Protocol):
    async def scan_image(self, data: bytes, *, content_type: str) -> ScanResult: ...

    async def scan_text(self, text: str) -> ScanResult: ...
