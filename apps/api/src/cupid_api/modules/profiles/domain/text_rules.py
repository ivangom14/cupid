"""Reliable automatic checks of PUBLIC profile texts (Phase 8, ADR 0023).

Links and e-mail addresses are the usual route of spam, scams and premature contact details, so
they are rejected on input. There are NO word lists (legitimate uses) and no filter ever suspends
anybody: this is a plain validation of what a person types.
"""

import re

_EMAIL = re.compile(r"[\w.+-]+\s?@\s?[\w-]+(?:\.[\w-]+)+", re.UNICODE)
_SCHEME = re.compile(r"\b(?:https?|ftp)\s?:\s?//\S*", re.IGNORECASE)
_WWW = re.compile(r"\bwww\s?\.\s?[\w-]+", re.IGNORECASE)
_DOMAIN_PATH = re.compile(
    r"\b[a-z0-9-]+\.(?:com|net|org|es|io|ly|me|co|app|xyz|info|link|gl|to|cc)/\S*", re.IGNORECASE
)
_PATTERNS = (_SCHEME, _WWW, _EMAIL, _DOMAIN_PATH)


def contains_link_or_email(text: str | None) -> bool:
    return bool(text) and any(p.search(text or "") for p in _PATTERNS)
