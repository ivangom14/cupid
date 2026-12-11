"""Locality search normalisation (shared by the loader, the query and the tests)."""

import unicodedata


def normalize_search(text: str) -> str:
    """Lower-case, accent-free, single-spaced form used for `localities.search_name`."""
    # Control characters (NUL included) never match a place name: drop them before the query.
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cs"))
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.split())
