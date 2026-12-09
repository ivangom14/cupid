"""Breached-password checkers. The HIBP adapter uses k-anonymity: only 5 hash chars leave."""

import asyncio
import hashlib
import logging
import urllib.request

logger = logging.getLogger("cupid_api.identity")


class NullBreachedPasswordChecker:
    async def is_breached(self, password: str) -> bool:
        return False


class HibpRangeChecker:
    """Optional (disabled by default). Fails open: an outage never blocks sign-up."""

    URL = "https://api.pwnedpasswords.com/range/"

    def __init__(self, timeout_seconds: float = 2.0) -> None:
        self._timeout = timeout_seconds

    async def is_breached(self, password: str) -> bool:
        digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
        prefix, suffix = digest[:5], digest[5:]
        try:
            body = await asyncio.to_thread(self._fetch, prefix)
        except Exception:
            logger.warning("breached-password lookup unavailable")
            return False
        return any(line.split(":", 1)[0].strip() == suffix for line in body.splitlines())

    def _fetch(self, prefix: str) -> str:
        request = urllib.request.Request(  # noqa: S310 - fixed https URL
            self.URL + prefix, headers={"Add-Padding": "true", "User-Agent": "cupii-api"}
        )
        with urllib.request.urlopen(request, timeout=self._timeout) as response:  # noqa: S310
            return str(response.read().decode())
