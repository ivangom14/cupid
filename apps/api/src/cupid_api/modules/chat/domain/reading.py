"""Read cursors (contract 09 §3). Pure."""


def advance_read(old: int, up_to: int, last_seq: int) -> int:
    """Monotonic read cursor: never moves back, never beyond the last message."""
    return min(max(old, up_to), last_seq)
