"""Automated content screening port (Phase 15, ADR 0035).

Disabled by default: nothing is scanned or sent anywhere. No real provider exists (it needs the
owner's authorisation, a data processing agreement and a DPIA). `scan_text` is part of the port
but is not wired to any flow yet.
"""

from cupid_api.core.content_scan.adapters import (
    FAKE_IMAGE_MARKER,
    FAKE_TEXT_MARKER,
    DisabledScanner,
    FakeScanner,
    build_content_scanner,
)
from cupid_api.core.content_scan.ports import ContentScanner, ScanResult

__all__ = [
    "FAKE_IMAGE_MARKER",
    "FAKE_TEXT_MARKER",
    "ContentScanner",
    "DisabledScanner",
    "FakeScanner",
    "ScanResult",
    "build_content_scanner",
]
