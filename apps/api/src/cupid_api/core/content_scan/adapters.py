"""Local adapters only: nothing here opens a network connection."""

from cupid_api.core.config import Settings
from cupid_api.core.content_scan.ports import ContentScanner, ScanResult

FAKE_IMAGE_MARKER = b"CUPII-TEST-FLAG"
FAKE_TEXT_MARKER = "cupii-test-flag"
_CLEAN = ScanResult(flagged=False)
_FLAGGED = ScanResult(flagged=True, labels=("test_marker",))


class DisabledScanner:
    """Default: never flags and does nothing with the content."""

    async def scan_image(self, data: bytes, *, content_type: str) -> ScanResult:
        return _CLEAN

    async def scan_text(self, text: str) -> ScanResult:
        return _CLEAN


class FakeScanner:
    """Deterministic test double (the settings refuse it outside `test`)."""

    async def scan_image(self, data: bytes, *, content_type: str) -> ScanResult:
        return _FLAGGED if FAKE_IMAGE_MARKER in data else _CLEAN

    async def scan_text(self, text: str) -> ScanResult:
        return _FLAGGED if FAKE_TEXT_MARKER in text else _CLEAN


def build_content_scanner(settings: Settings) -> ContentScanner:
    return FakeScanner() if settings.content_scan_provider == "fake" else DisabledScanner()
