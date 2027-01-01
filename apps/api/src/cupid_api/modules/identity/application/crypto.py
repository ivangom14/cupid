"""Hashing and random-token helpers (no custom cryptography: stdlib hmac/hashlib/secrets)."""

import hashlib
import hmac
import secrets
from uuid import UUID


class SecretCodec:
    """Keyed digests for codes and rate-limit keys, plain SHA-256 for high-entropy tokens."""

    def __init__(self, key: bytes) -> None:
        self._key = key

    def _hmac(self, label: str, *parts: str) -> bytes:
        message = "\x1f".join((label, *parts)).encode()
        return hmac.new(self._key, message, hashlib.sha256).digest()

    def code_digest(self, purpose: str, account_id: UUID, code: str) -> bytes:
        return self._hmac("code", purpose, str(account_id), code)

    def dummy_code_digest(self, purpose: str, code: str) -> bytes:
        """Same work as `code_digest` for unknown accounts (timing homogeneity)."""
        return self._hmac("code", purpose, "-", code)

    def phone_hash(self, e164: str) -> bytes:
        """Phase 14B: keyed digest of a number (challenges never store the number itself)."""
        return self._hmac("phone", e164)

    def phone_code_digest(self, purpose: str, phone_hash: bytes, code: str) -> bytes:
        return self._hmac("phone-code", purpose, phone_hash.hex(), code)

    def rate_key(self, value: str) -> str:
        return self._hmac("rate", value).hex()[:32]

    @staticmethod
    def token_hash(token: str) -> bytes:
        return hashlib.sha256(token.encode()).digest()

    @staticmethod
    def new_refresh_token() -> str:
        return secrets.token_urlsafe(32)  # 256 bits

    @staticmethod
    def new_receipt_token() -> str:
        return secrets.token_urlsafe(32)  # Phase 15: deletion receipt (only its hash is stored)

    @staticmethod
    def new_nonce() -> str:
        return secrets.token_urlsafe(32)

    @staticmethod
    def new_code() -> str:
        return f"{secrets.randbelow(10**6):06d}"

    @staticmethod
    def equal(a: bytes, b: bytes) -> bool:
        return hmac.compare_digest(a, b)

    @staticmethod
    def equal_text(a: str, b: str) -> bool:
        return hmac.compare_digest(a.encode(), b.encode())
