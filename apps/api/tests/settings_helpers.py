"""Shared settings values for tests (Phase 13, B-03: development needs an explicit secret)."""

from pydantic import SecretStr

# Test-only value: development no longer falls back to the public built-in secret.
DEV_TEST_SECRET = SecretStr("development-test-secret-0123456789-abcdefghijklmnop")
