"""Internal justification of a measure or a resolution (ADR 0035). Moderators only: it is never
copied into the audit log, never logged and never shown to the affected person."""

JUSTIFICATION_MIN = 10
JUSTIFICATION_MAX = 1000


def clean_justification(text: str | None) -> str | None:
    """Trimmed, without control characters (newline and tab kept). None when the result is
    missing or outside 10..1000 characters."""
    if text is None:
        return None
    kept = "".join(ch for ch in text if ch in "\n\t" or ch.isprintable()).strip()
    return kept if JUSTIFICATION_MIN <= len(kept) <= JUSTIFICATION_MAX else None
