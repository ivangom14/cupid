"""Message text rules (contract 09 §3). Pure: no I/O.

`normalize_body` never rewrites more than it must: line breaks, NFC, control and bidi characters,
and the ends. Nothing is collapsed, linkified or interpreted (no HTML, no Markdown).
"""

import unicodedata

MESSAGE_MAX_CHARS = 2000
RAW_BODY_MAX_CHARS = 8000  # accepted by the HTTP/WS schemas before normalising
PREVIEW_MAX_CHARS = 120

_KEPT_CONTROLS = frozenset("\n\t")
# Bidirectional embedding/override (U+202A-U+202E) and isolates (U+2066-U+2069): visual spoofing.
_BIDI_CONTROLS = frozenset(chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A)))


def normalize_body(raw: str) -> str:
    """Canonical stored text: `\\n` line breaks, NFC, no C0/DEL/C1 controls (except `\\n`, `\\t`),
    no bidi controls, trimmed ends. May return an empty string (the caller decides)."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = unicodedata.normalize("NFC", text)
    kept = [
        ch
        for ch in text
        if ch not in _BIDI_CONTROLS and (ch in _KEPT_CONTROLS or unicodedata.category(ch) != "Cc")
    ]
    return "".join(kept).strip()


# Characters that render as blank without being whitespace or `Cf` (D-02): Braille blank, Hangul
# fillers, combining grapheme joiner, Khmer inherent vowels.
_BLANK_LOOKALIKES = frozenset("\u2800\u3164\u115f\u1160\uffa0\u034f\u17b4\u17b5")


def has_visible_text(body: str) -> bool:
    """At least one character that is neither whitespace, an invisible format character (`Cf`:
    zero-width space/joiners, BOM, word joiner...) nor a blank look-alike."""
    return any(
        not ch.isspace() and unicodedata.category(ch) != "Cf" and ch not in _BLANK_LOOKALIKES
        for ch in body
    )


def preview(body: str) -> str:
    """First non-empty line, at most `PREVIEW_MAX_CHARS` characters (ellipsis included)."""
    line = next((ln.strip() for ln in body.split("\n") if ln.strip()), "")
    if len(line) <= PREVIEW_MAX_CHARS:
        return line
    return line[: PREVIEW_MAX_CHARS - 1].rstrip() + "…"
