from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from cupid_api.modules.identity.infrastructure.rate_limiter import InMemoryRateLimiter
from tests.identity.conftest import Harness, HarnessFactory

LOGIN = "/api/v1/auth/login"


async def _login(h: Harness, email: str, **kwargs: Any) -> httpx.Response:
    return await h.post(LOGIN, {"email": email, "password": "wrong-wrong-wrong-1"}, **kwargs)


async def test_login_per_email_limit_returns_429_with_retry_after(h: Harness) -> None:
    for _ in range(10):
        assert (await _login(h, "ana@example.com")).status_code == 401
    r = await _login(h, "ana@example.com")
    assert r.status_code == 429
    body = r.json()
    assert body["code"] == "rate_limited"
    assert isinstance(body["retryAfterSeconds"], int)
    assert 1 <= body["retryAfterSeconds"] <= 900
    assert r.headers["retry-after"] == str(body["retryAfterSeconds"])
    assert r.headers["content-type"].startswith("application/problem+json")
    assert body["requestId"]
    h.clock.advance(seconds=body["retryAfterSeconds"] + 1)
    assert (await _login(h, "ana@example.com")).status_code == 401


async def test_limit_applies_equally_to_unknown_emails(h: Harness) -> None:
    for _ in range(10):
        await _login(h, "ghost@example.com")
    r = await _login(h, "ghost@example.com")
    assert r.status_code == 429  # no existence signal


async def test_email_key_is_normalized(h: Harness) -> None:
    for i in range(10):
        await _login(h, ["ana@example.com", " ANA@example.com", "Ana@Example.com"][i % 3])
    assert (await _login(h, "ana@EXAMPLE.com")).status_code == 429


async def test_per_ip_limit_across_many_emails(h: Harness) -> None:
    for i in range(40):
        assert (await _login(h, f"user{i}@example.com")).status_code == 401
    assert (await _login(h, "another@example.com")).status_code == 429


async def test_forwarded_for_is_ignored_by_default(h: Harness) -> None:
    """trusted_proxy_hops=0: a spoofed X-Forwarded-For cannot evade the per-IP limit."""
    for i in range(40):
        await _login(h, f"user{i}@example.com", headers={"X-Forwarded-For": f"9.9.9.{i}"})
    r = await _login(h, "x@example.com", headers={"X-Forwarded-For": "8.8.8.8"})
    assert r.status_code == 429


async def test_forwarded_for_honoured_behind_one_trusted_proxy(
    make_harness: HarnessFactory,
) -> None:
    h = make_harness(trusted_proxy_hops=1)
    for i in range(40):
        await _login(h, f"user{i}@example.com", headers={"X-Forwarded-For": "1.1.1.1"})
    blocked = await _login(h, "u@example.com", headers={"X-Forwarded-For": "1.1.1.1"})
    assert blocked.status_code == 429
    # A different real client (the entry the proxy appended) is not affected.
    other = await _login(h, "u2@example.com", headers={"X-Forwarded-For": "6.6.6.6, 2.2.2.2"})
    assert other.status_code == 401
    # Spoofed leftmost entries do not help: the trusted (rightmost) one counts.
    again = await _login(h, "u3@example.com", headers={"X-Forwarded-For": "7.7.7.7, 1.1.1.1"})
    assert again.status_code == 429


async def test_global_email_cap_holds_across_ips(make_harness: HarnessFactory) -> None:
    """F-03: the per-email cap is high (100/15 min) so it cannot lock the owner out cheaply."""
    h = make_harness(trusted_proxy_hops=1)
    for i in range(100):
        r = await _login(h, "ana@example.com", headers={"X-Forwarded-For": f"5.5.{i // 250}.{i}"})
        assert r.status_code == 401
    r = await _login(h, "ana@example.com", headers={"X-Forwarded-For": "5.5.9.200"})
    assert r.status_code == 429


async def test_register_forgot_resend_verify_reset_are_limited(h: Harness) -> None:
    async def hammer(path: str, payload: dict[str, Any], allowed: int) -> int:
        last = 0
        for _ in range(allowed + 1):
            last = (await h.post(path, payload)).status_code
        return last

    reg = {
        "email": "a@example.com",
        "password": "horse-staple-lantern-42",
        "acceptedDocuments": [
            {"kind": "terms_of_use", "version": "2026-12-dev"},
            {"kind": "privacy_notice", "version": "2026-12-dev"},
        ],
    }
    assert await hammer("/api/v1/auth/register", reg, 6) == 429
    assert await hammer("/api/v1/auth/password/forgot", {"email": "b@example.com"}, 5) == 429
    assert await hammer("/api/v1/auth/email/resend", {"email": "c@example.com"}, 5) == 429
    assert (
        await hammer("/api/v1/auth/email/verify", {"email": "d@example.com", "code": "123456"}, 10)
        == 429
    )
    reset = {"email": "e@example.com", "code": "123456", "newPassword": "violet-anchor-meadow-77"}
    assert await hammer("/api/v1/auth/password/reset", reset, 10) == 429


async def test_rate_limited_forgot_still_hides_existence(h: Harness) -> None:
    await h.signup("known@example.com")
    for _ in range(5):
        await h.post("/api/v1/auth/password/forgot", {"email": "known@example.com"})
        await h.post("/api/v1/auth/password/forgot", {"email": "unknown@example.com"})
    a = await h.post("/api/v1/auth/password/forgot", {"email": "known@example.com"})
    b = await h.post("/api/v1/auth/password/forgot", {"email": "unknown@example.com"})
    assert a.status_code == b.status_code == 429
    assert a.json()["code"] == b.json()["code"]


async def test_rate_limit_can_be_disabled(make_harness: HarnessFactory) -> None:
    h = make_harness(rate_limit_enabled=False)
    for _ in range(15):
        assert (await _login(h, "ana@example.com")).status_code == 401


async def test_nonce_endpoint_is_limited(h: Harness) -> None:
    codes = [(await h.post("/api/v1/auth/oidc/nonce")).status_code for _ in range(61)]
    assert codes[:60] == [200] * 60
    assert codes[60] == 429


def test_sliding_window_unit() -> None:
    limiter = InMemoryRateLimiter()
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    assert [limiter.hit("k", 3, 60, t0 + timedelta(seconds=i)) for i in range(3)] == [None] * 3
    retry = limiter.hit("k", 3, 60, t0 + timedelta(seconds=10))
    assert retry == 50
    assert limiter.hit("other", 3, 60, t0) is None
    assert limiter.hit("k", 3, 60, t0 + timedelta(seconds=61)) is None
    # Denied attempts are not counted (no self-extending lockout).
    limiter2 = InMemoryRateLimiter()
    for i in range(3):
        limiter2.hit("k", 2, 60, t0 + timedelta(seconds=i))
    assert limiter2.hit("k", 2, 60, t0 + timedelta(seconds=59)) is not None
    assert limiter2.hit("k", 2, 60, t0 + timedelta(seconds=61)) is None


def test_disabled_limiter_never_blocks() -> None:
    limiter = InMemoryRateLimiter(enabled=False)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    assert all(limiter.hit("k", 1, 60, now) is None for _ in range(10))
