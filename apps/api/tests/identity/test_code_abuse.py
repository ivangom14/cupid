"""Phase 13 (B-02): someone who only knows an email cannot block the owner's password recovery
(or email verification) for 24 h, and brute force stays bounded. Real PostgreSQL."""

from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.identity.conftest import TEST_DB, Harness, HarnessFactory

A = "/api/v1/auth"
EMAIL = "ana@example.com"
NEW_PASSWORD = "violet-anchor-meadow-77"
OWNER_IP = "198.51.100.10"


def client_from(h: Harness, ip: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=h.app, client=(ip, 5000), raise_app_exceptions=False),
        base_url="http://test",
    )


async def scalar(statement: str) -> Any:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.connect() as conn:
        value = (await conn.execute(text(statement))).scalar()
    await engine.dispose()
    return value


def wrong(real: str, i: int) -> str:
    return f"{(int(real) + 1 + i) % 1000000:06d}"


async def burn_reset_budget(h: Harness, ip: str, guesses: int) -> list[int]:
    """An attacker on `ip` asks for codes and guesses, as fast as the per-code limit allows."""
    attacker = client_from(h, ip)
    codes: list[int] = []
    try:
        done = 0
        while done < guesses:
            await attacker.post(A + "/password/forgot", json={"email": EMAIL})
            real = h.code(EMAIL, kind="reset")  # (the attacker never sees it: used to miss)
            for _ in range(min(5, guesses - done)):
                r = await attacker.post(
                    A + "/password/reset",
                    json={"email": EMAIL, "code": wrong(real, done), "newPassword": NEW_PASSWORD},
                )
                codes.append(r.status_code)
                done += 1
    finally:
        await attacker.aclose()
    return codes


@pytest.fixture
def h(make_harness: HarnessFactory) -> Harness:
    return make_harness(rate_limit_enabled=False)


async def test_a_third_party_cannot_block_the_owners_recovery(h: Harness) -> None:
    await h.signup()
    attacker_codes = await burn_reset_budget(h, "203.0.113.66", 25)
    assert set(attacker_codes) == {400}
    # The attacker's own source is out of budget for 24 h ...
    assert (
        await scalar("SELECT count(*) FROM security_events WHERE event_type = 'code_failed'") == 20
    )
    # ... but the owner, from their device, still recovers the account with the genuine code.
    owner = client_from(h, OWNER_IP)
    await owner.post(A + "/password/forgot", json={"email": EMAIL})
    real = h.code(EMAIL, kind="reset")
    r = await owner.post(
        A + "/password/reset", json={"email": EMAIL, "code": real, "newPassword": NEW_PASSWORD}
    )
    await owner.aclose()
    assert r.status_code == 204, r.text
    assert (await h.login(EMAIL, NEW_PASSWORD)).status_code == 200


async def test_verification_is_protected_the_same_way(h: Harness) -> None:
    await h.register()
    attacker = client_from(h, "203.0.113.67")
    for i in range(25):
        if i % 5 == 0:
            await attacker.post(A + "/email/resend", json={"email": EMAIL})
        await attacker.post(
            A + "/email/verify",
            json={"email": EMAIL, "code": wrong(h.code(EMAIL), i), "password": "x" * 12},
        )
    await attacker.aclose()
    owner = client_from(h, OWNER_IP)
    await owner.post(A + "/email/resend", json={"email": EMAIL})
    from tests.identity.conftest import PASSWORD

    r = await owner.post(
        A + "/email/verify", json={"email": EMAIL, "code": h.code(EMAIL), "password": PASSWORD}
    )
    await owner.aclose()
    assert r.status_code == 200, r.text


async def test_each_source_keeps_its_own_24h_budget(h: Harness) -> None:
    await h.signup()
    await burn_reset_budget(h, "203.0.113.68", 20)
    # Same source: even the genuine code is refused (generic answer, no oracle).
    attacker = client_from(h, "203.0.113.68")
    await attacker.post(A + "/password/forgot", json={"email": EMAIL})
    real = h.code(EMAIL, kind="reset")
    r = await attacker.post(
        A + "/password/reset", json={"email": EMAIL, "code": real, "newPassword": NEW_PASSWORD}
    )
    await attacker.aclose()
    assert r.status_code == 400 and r.json()["code"] == "invalid_or_expired_code"


async def test_distributed_guessing_hits_the_per_account_backstop(h: Harness) -> None:
    """Brute force stays bounded: at most 60 wrong guesses a day per account and purpose. (This
    backstop CAN delay the owner, but only for an attacker with >= 3 sources: documented.)"""
    await h.signup()
    for n in range(3):
        await burn_reset_budget(h, f"203.0.113.{70 + n}", 20)
    assert (
        await scalar("SELECT count(*) FROM security_events WHERE event_type = 'code_failed'") == 60
    )
    fourth = await burn_reset_budget(h, "203.0.113.80", 5)
    assert fourth == [400] * 5
    assert (
        await scalar("SELECT count(*) FROM security_events WHERE event_type = 'code_failed'") == 60
    )  # no further guess was even evaluated


async def test_failure_events_never_store_the_ip(h: Harness) -> None:
    await h.signup()
    await burn_reset_budget(h, "203.0.113.99", 3)
    details = await scalar(
        "SELECT string_agg(details::text, ' ') FROM security_events"
        " WHERE event_type = 'code_failed'"
    )
    assert "203.0.113.99" not in details and '"src"' in details


async def test_one_source_cannot_exhaust_the_owners_code_requests(
    make_harness: HarnessFactory,
) -> None:
    h = make_harness()  # rate limits ON
    await h.signup()
    attacker = client_from(h, "203.0.113.120")
    statuses = [
        (await attacker.post(A + "/password/forgot", json={"email": EMAIL})).status_code
        for _ in range(8)
    ]
    await attacker.aclose()
    assert statuses[:4] == [202] * 4 and set(statuses[4:]) == {429}
    owner = client_from(h, OWNER_IP)
    r = await owner.post(A + "/password/forgot", json={"email": EMAIL})
    await owner.aclose()
    assert r.status_code == 202
