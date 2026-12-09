"""Enumeration oracles: bodies, codes, headers and *effects* must not depend on the account."""

from collections.abc import Callable
from typing import Any

import pytest

from cupid_api.modules.identity.infrastructure.rate_limiter import InMemoryRateLimiter
from tests.security.conftest import PASSWORD, Harness, HarnessFactory

A = "/api/v1/auth"
KNOWN = "known@example.com"
UNKNOWN = "ghost@example.com"


async def _burn_reset_codes(h: Harness, email: str, rounds: int) -> list[int]:
    """The attacker's loop: request a reset (new code), try 5 wrong codes; repeat."""
    statuses: list[int] = []
    for _ in range(rounds):
        await h.post(A + "/password/forgot", {"email": email})
        for g in range(5):
            r = await h.post(
                A + "/password/reset",
                {
                    "email": email,
                    "code": f"{(g + 1) * 111111 % 1000000:06d}",
                    "newPassword": PASSWORD + "!",
                },
            )
            statuses.append(r.status_code)
    return statuses


async def _burn_verify_codes(h: Harness, email: str, rounds: int) -> list[int]:
    statuses: list[int] = []
    for _ in range(rounds):
        await h.post(A + "/email/resend", {"email": email})
        for g in range(5):
            r = await h.post(
                A + "/email/verify",
                {"email": email, "code": f"{(g + 1) * 111111 % 1000000:06d}", "password": PASSWORD},
            )
            statuses.append(r.status_code)
    return statuses


@pytest.mark.parametrize("burn", [_burn_reset_codes, _burn_verify_codes])
async def test_cumulative_code_cap_is_not_an_account_existence_oracle(
    make_harness: HarnessFactory, burn: Callable[..., Any]
) -> None:
    h = make_harness(rate_limit_enabled=False)
    await h.signup(KNOWN) if burn is _burn_reset_codes else await h.register(KNOWN)
    known = await burn(h, KNOWN, 6)
    unknown = await burn(h, UNKNOWN, 6)
    assert known == unknown, (set(known), set(unknown))
    assert set(known) == {400}


async def test_blocked_known_account_still_answers_like_an_unknown_one_with_right_code(
    make_harness: HarnessFactory,
) -> None:
    """Once the guess budget is spent even the genuine code is refused, indistinguishably."""
    h = make_harness(rate_limit_enabled=False)
    await h.register(KNOWN)
    await _burn_verify_codes(h, KNOWN, 5)
    await h.post(A + "/email/resend", {"email": KNOWN})
    real = h.code(KNOWN)
    blocked = await h.post(
        A + "/email/verify", {"email": KNOWN, "code": real, "password": PASSWORD}
    )
    ghost = await h.post(
        A + "/email/verify", {"email": UNKNOWN, "code": real, "password": PASSWORD}
    )
    assert blocked.status_code == ghost.status_code == 400
    b, g = blocked.json(), ghost.json()
    for body in (b, g):
        body.pop("requestId")
    assert b == g
    h.clock.advance(hours=24, seconds=1)
    ok = await h.post(A + "/email/verify", {"email": KNOWN, "code": real, "password": PASSWORD})
    assert ok.status_code in (200, 400)


async def test_rate_limit_answers_do_not_depend_on_account_existence(h: Harness) -> None:
    """The per-mailbox counters hit known and unknown emails identically (same code/headers)."""
    await h.signup(KNOWN)
    h.container.limiter = InMemoryRateLimiter()  # setup hits must not count
    bodies: tuple[tuple[str, Callable[[str], dict[str, Any]]], ...] = (
        (
            "/register",
            lambda e: {
                "email": e,
                "password": PASSWORD + "x",
                "acceptedDocuments": [
                    {"kind": "terms_of_use", "version": "2026-12-dev"},
                    {"kind": "privacy_notice", "version": "2026-12-dev"},
                ],
            },
        ),
        ("/email/resend", lambda e: {"email": e}),
        ("/password/forgot", lambda e: {"email": e}),
    )
    for path, body in bodies:
        seen: dict[str, list[int]] = {}
        for email in (KNOWN, UNKNOWN):
            seen[email] = [
                (
                    await h.post(A + path, body(email), headers={"X-Forwarded-For": "1.1.1.1"})
                ).status_code
                for _ in range(8)
            ]
        assert seen[KNOWN] == seen[UNKNOWN], path
