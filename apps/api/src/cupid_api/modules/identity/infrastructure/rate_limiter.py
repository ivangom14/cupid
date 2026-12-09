"""In-memory sliding-window rate limiter (per process; see ADR 0013 for the scale-out plan)."""

import threading
from collections import deque
from datetime import datetime
from math import ceil

_MAX_KEYS = 50_000


class InMemoryRateLimiter:
    def __init__(self, *, enabled: bool = True) -> None:
        self._enabled = enabled
        self._hits: dict[str, deque[float]] = {}
        self._windows: dict[str, int] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int, now: datetime) -> int | None:
        if not self._enabled:
            return None
        ts = now.timestamp()
        with self._lock:
            if len(self._hits) > _MAX_KEYS:
                self._sweep(ts)
            bucket = self._hits.setdefault(key, deque())
            self._windows[key] = window_seconds
            while bucket and bucket[0] <= ts - window_seconds:
                bucket.popleft()
            if len(bucket) >= limit:
                return max(1, ceil(bucket[0] + window_seconds - ts))
            bucket.append(ts)
            return None

    def _sweep(self, ts: float) -> None:
        for key in [
            k
            for k, bucket in self._hits.items()
            if not bucket or bucket[-1] <= ts - self._windows.get(k, 0)
        ]:
            self._hits.pop(key, None)
            self._windows.pop(key, None)
