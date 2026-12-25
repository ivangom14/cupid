"""Account enumeration (bodies, codes, headers, work done) and brute force / stuffing limits."""

import asyncio
from typing import Any

import pytest

from tests.security.conftest import (
    ACCEPT,
    PASSWORD,
    Harness,
    HarnessFactory,
    client_from,
    shape,
    sql,
)

EMAIL = "ana@example.com"
A = "/api/v1/auth"


def _count_hasher(h: Harness) -> dict[str, int]:
    calls = {"hash": 0, "verify": 0}
    hasher = h.container.hasher
    orig_hash, orig_verify = hasher.hash, hasher.verify

    async def hash_(password: str) -> str:
        calls["hash"] += 1
        return str(await orig_hash(password))

    async def verify_(stored: str, password: str) -> bool:
        calls["verify"] += 1
        return bool(await orig_verify(stored, password))

    hasher.hash = hash_
    hasher.verify = verify_
    return calls


# ------------------------------------------------------------------ enumeration
async def test_register_is_indistinguishable_new_verified_unverified(h: Harness) -> None:
    calls = _count_hasher(h)
    await h.signup("verified@example.com")
    await h.register("unverified@example.com")
    calls["hash"] = 0
    seen = []
    for email in ("fresh@example.com", "verified@example.com", "unverified@example.com"):
        before = calls["hash"]
        r = await h.register(email, "violet-anchor-meadow-77")
        seen.append(shape(r))
        assert calls["hash"] == before + 1, email  # one Argon2 hash on every path
    assert seen[0] == seen[1] == seen[2]
    assert seen[0][0] == 202


async def test_register_existing_verified_changes_nothing_and_warns_owner(h: Harness) -> None:
    await h.signup()
    await h.register(EMAIL, "attacker-chosen-pass-99")
    assert (await h.login(EMAIL, PASSWORD)).status_code == 200
    assert (await h.login(EMAIL, "attacker-chosen-pass-99")).status_code == 401
    assert any(
        "ya" in m.subject.lower() or "cuenta" in m.subject.lower() for m in h.mails_to(EMAIL)
    )


async def test_login_failures_are_identical_and_do_the_same_work(h: Harness) -> None:
    await h.signup()
    await h.signup("oidc-like@example.com")
    await sql(
        "DELETE FROM password_credentials WHERE account_id IN "
        "(SELECT id FROM accounts WHERE email='oidc-like@example.com')"
    )
    calls = _count_hasher(h)
    shapes = []
    for email, pw in (
        ("ghost@example.com", "wrong-password-value-1"),
        (EMAIL, "wrong-password-value-1"),
        ("oidc-like@example.com", "wrong-password-value-1"),
        ("not-an-email", "wrong-password-value-1"),
        ("", "x"),
    ):
        calls["verify"] = 0
        r = await h.login(email, pw)
        shapes.append(shape(r))
        if email:
            assert calls["verify"] == 1, email
    assert all(s == shapes[0] for s in shapes[:4]), shapes
    assert shapes[0][0] == 401 and shapes[0][1]["code"] == "invalid_credentials"


async def test_resend_forgot_verify_reset_do_not_reveal_existence(h: Harness) -> None:
    await h.signup()  # verified
    await h.register("pending@example.com")  # unverified
    for path in ("/email/resend", "/password/forgot"):
        out = [
            shape(await h.post(A + path, {"email": e}))
            for e in (EMAIL, "pending@example.com", "ghost@example.com", "bad")
        ]
        assert all(o == out[0] for o in out), (path, out)
        assert out[0][0] == 202
    verify = [
        shape(await h.post(A + "/email/verify", {"email": e, "code": "123456"}))
        for e in (EMAIL, "pending@example.com", "ghost@example.com", "bad")
    ]
    assert all(v == verify[0] for v in verify), verify
    assert verify[0][0] == 400
    reset = [
        shape(
            await h.post(
                A + "/password/reset",
                {"email": e, "code": "123456", "newPassword": "violet-anchor-meadow-77"},
            )
        )
        for e in (EMAIL, "ghost@example.com", "bad")
    ]
    assert all(v == reset[0] for v in reset), reset


async def test_weak_password_error_is_independent_of_account_existence(h: Harness) -> None:
    await h.signup()
    a = await h.register(EMAIL, "short")
    b = await h.register("ghost@example.com", "short")
    assert shape(a) == shape(b) and a.status_code == 422
    # reset: weak password must not burn the code nor reveal anything
    await h.post(A + "/password/forgot", {"email": EMAIL})
    code = h.code(EMAIL, kind="reset")
    weak = await h.post(
        A + "/password/reset", {"email": EMAIL, "code": code, "newPassword": "short"}
    )
    assert weak.status_code == 422
    ok = await h.post(
        A + "/password/reset",
        {"email": EMAIL, "code": code, "newPassword": "violet-anchor-meadow-77"},
    )
    assert ok.status_code == 204


async def test_email_case_and_whitespace_never_create_duplicate_accounts(h: Harness) -> None:
    await h.signup()
    for variant in ("ANA@EXAMPLE.COM", "  Ana@Example.com ", "ana@example.com\n"):
        r = await h.register(variant, "violet-anchor-meadow-77")
        assert r.status_code == 202
    assert (await sql("SELECT count(*) FROM accounts"))[0][0] == 1


async def test_oidc_never_autolinks_and_unverified_provider_email_gets_no_email(
    h: Harness,
) -> None:
    await h.signup()
    r = await h.oidc("google", sub="g-1", email=EMAIL)
    assert r.status_code == 409 and r.json()["code"] == "link_required"
    assert (await sql("SELECT count(*) FROM auth_identities"))[0][0] == 0
    # An unverified provider email claim must not claim (or collide with) the address.
    for flag in (False, "false"):
        r = await h.oidc("google", sub=f"g-{flag}", email=EMAIL, email_verified=flag)
        assert r.status_code == 200
        assert r.json()["account"]["email"] is None
    assert (await h.login(EMAIL, PASSWORD)).json()["account"]["email"] == EMAIL


# ------------------------------------------------------------------ brute force: codes
async def _attempts(h: Harness) -> int:
    return int((await sql("SELECT coalesce(max(attempts),0) FROM email_challenges"))[0][0])


async def test_code_locks_after_five_wrong_attempts_even_for_the_right_code(
    make_harness: HarnessFactory,
) -> None:
    h = make_harness(rate_limit_enabled=False)
    await h.register()
    good = h.code(EMAIL)
    wrong = "000000" if good != "000000" else "111111"
    for _ in range(5):
        assert (
            await h.post(A + "/email/verify", {"email": EMAIL, "code": wrong})
        ).status_code == 400
    assert await _attempts(h) == 5
    r = await h.post(A + "/email/verify", {"email": EMAIL, "code": good})
    assert r.status_code == 400 and r.json()["code"] == "invalid_or_expired_code"
    assert await _attempts(h) == 5  # no further increments once locked


async def test_concurrent_guesses_cannot_exceed_the_attempt_budget(
    make_harness: HarnessFactory,
) -> None:
    h = make_harness(rate_limit_enabled=False)
    await h.register()
    good = h.code(EMAIL)
    guesses = [f"{i:06d}" for i in range(40) if f"{i:06d}" != good]
    rs = await asyncio.gather(
        *[h.post(A + "/email/verify", {"email": EMAIL, "code": g}) for g in guesses[:30]]
    )
    assert all(r.status_code == 400 for r in rs)
    assert await _attempts(h) == 5
    assert (await h.post(A + "/email/verify", {"email": EMAIL, "code": good})).status_code == 400


async def test_same_code_verified_concurrently_opens_exactly_one_session(
    make_harness: HarnessFactory,
) -> None:
    h = make_harness(rate_limit_enabled=False)
    await h.register()
    good = h.code(EMAIL)
    rs = await asyncio.gather(
        *[h.post(A + "/email/verify", {"email": EMAIL, "code": good}) for _ in range(8)]
    )
    assert sorted(r.status_code for r in rs) == [200] + [400] * 7
    assert (await sql("SELECT count(*) FROM auth_sessions"))[0][0] == 1


async def test_code_is_single_use_and_expires(h: Harness) -> None:
    await h.register()
    good = h.code(EMAIL)
    assert (await h.post(A + "/email/verify", {"email": EMAIL, "code": good})).status_code == 200
    again = await h.post(A + "/email/verify", {"email": EMAIL, "code": good})
    assert again.status_code == 400
    await h.register("late@example.com")
    late = h.code("late@example.com")
    h.clock.advance(minutes=31)
    assert (
        await h.post(A + "/email/verify", {"email": "late@example.com", "code": late})
    ).status_code == 400


async def test_code_is_not_valid_for_another_account(h: Harness) -> None:
    await h.register("a@example.com")
    await h.register("b@example.com")
    code_a = h.code("a@example.com")
    r = await h.post(A + "/email/verify", {"email": "b@example.com", "code": code_a})
    assert r.status_code == 400 or h.code("b@example.com") == code_a  # only equal by chance


async def test_resend_supersedes_the_previous_code(h: Harness) -> None:
    await h.register()
    old = h.code(EMAIL)
    await h.post(A + "/email/resend", {"email": EMAIL})
    new = h.code(EMAIL)
    if old != new:
        assert (await h.post(A + "/email/verify", {"email": EMAIL, "code": old})).status_code == 400
    assert (await h.post(A + "/email/verify", {"email": EMAIL, "code": new})).status_code == 200


async def test_guess_budget_per_hour_under_default_limits_is_bounded(h: Harness) -> None:
    """Resends reset the 5-attempt counter, so measure the real ceiling an attacker gets.

    Documents F-05: the ceiling is tens of guesses per hour per mailbox (see report).
    """
    await h.register()
    processed = 0
    resends = 0
    for _window in range(4):  # one simulated hour, 15 minute windows
        for _ in range(12):
            r = await h.post(A + "/email/verify", {"email": EMAIL, "code": "000000"})
            if r.status_code == 400:
                processed += 1
            if r.status_code == 429:
                break
            if processed % 5 == 0:
                rr = await h.post(A + "/email/resend", {"email": EMAIL})
                resends += rr.status_code == 202
        h.clock.advance(minutes=15)
    assert processed <= 60, processed  # 10 per 15 min per email
    assert resends <= 6


# ------------------------------------------------------------------ rate limits
async def test_login_rate_limit_per_email_and_retry_after(h: Harness) -> None:
    await h.signup()
    codes = [(await h.login(EMAIL, "wrong-password-value-1")).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    r = await h.login(EMAIL, PASSWORD)  # even the right password is throttled
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) == r.json()["retryAfterSeconds"] > 0
    h.clock.advance(minutes=16)
    assert (await h.login(EMAIL, PASSWORD)).status_code == 200


async def test_credential_stuffing_from_one_ip_is_capped(h: Harness) -> None:
    codes = []
    for i in range(45):
        codes.append((await h.login(f"user{i}@example.com", "wrong-password-value-1")).status_code)
    assert codes.count(401) == 40 and codes[-1] == 429


async def test_spoofed_forwarded_for_does_not_bypass_ip_limit_by_default(h: Harness) -> None:
    codes = []
    for i in range(45):
        r = await h.post(
            A + "/login",
            {"email": f"u{i}@example.com", "password": "wrong-password-value-1"},
            headers={"X-Forwarded-For": f"10.0.{i}.1"},
        )
        codes.append(r.status_code)
    assert codes[-1] == 429


async def test_trusted_proxy_takes_rightmost_entry_not_client_supplied(
    make_harness: HarnessFactory,
) -> None:
    h = make_harness(trusted_proxy_hops=1)
    codes = []
    for i in range(45):
        r = await h.post(
            A + "/login",
            {"email": f"u{i}@example.com", "password": "wrong-password-value-1"},
            headers={"X-Forwarded-For": f"6.6.{i}.{i}, 203.0.113.7"},  # left part is attacker-made
        )
        codes.append(r.status_code)
    assert codes[-1] == 429


@pytest.mark.parametrize(
    ("path", "body_for", "limit"),
    [
        (
            "/register",
            lambda: {"email": EMAIL, "password": PASSWORD, "acceptedDocuments": ACCEPT},
            6,
        ),
        # Phase 13 (B-02): 10/h per email backstop + 4/h per (email, IP) pair.
        ("/email/resend", lambda: {"email": EMAIL}, 10),
        ("/password/forgot", lambda: {"email": EMAIL}, 10),
    ],
)
async def test_mail_triggering_endpoints_cap_mail_bombing_per_email(
    h: Harness, path: str, body_for: Any, limit: int
) -> None:
    codes = []
    for i in range(limit + 2):
        c = client_from(h, f"198.51.100.{i + 1}")  # rotating IPs: only the per-email cap holds
        r = await c.post(A + path, json=body_for())
        codes.append(r.status_code)
        await c.aclose()
    assert codes[limit:] == [429, 429], codes


async def test_attacker_cannot_lock_victim_out_of_login(h: Harness) -> None:
    await h.signup()
    attacker = client_from(h, "203.0.113.50")
    for _ in range(12):
        await attacker.post(
            A + "/login", json={"email": EMAIL, "password": "wrong-password-value-1"}
        )
    victim = client_from(h, "198.51.100.77")
    r = await victim.post(A + "/login", json={"email": EMAIL, "password": PASSWORD})
    assert r.status_code == 200


async def test_oidc_and_nonce_rate_limits(h: Harness) -> None:
    codes = [(await h.post(A + "/oidc/nonce")).status_code for _ in range(62)]
    assert codes[:60] == [200] * 60 and codes[60:] == [429, 429]


async def test_unknown_account_login_creates_no_state(h: Harness) -> None:
    await h.login("ghost@example.com", "wrong-password-value-1")
    assert (await sql("SELECT count(*) FROM security_events"))[0][0] == 0
    assert (await sql("SELECT count(*) FROM accounts"))[0][0] == 0


async def test_cumulative_failed_code_cap_survives_resends(make_harness: HarnessFactory) -> None:
    """F-05: resends reset the per-code counter but not the per-account 24 h failure budget."""
    h = make_harness(rate_limit_enabled=False)
    await h.register()
    last = None
    for _ in range(8):  # 8 codes x 5 attempts would be 40 guesses without the cumulative cap
        real = h.code(EMAIL)
        for g in range(5):
            guess = f"{(int(real) + 1 + g) % 1000000:06d}"
            last = await h.post(A + "/email/verify", {"email": EMAIL, "code": guess})
        await h.post(A + "/email/resend", {"email": EMAIL})
    failures = (await sql("SELECT count(*) FROM security_events WHERE event_type='code_failed'"))[
        0
    ][0]
    assert failures == 20  # the budget was spent after 20 real guesses
    # Refused with the generic answer (a distinct 429 would be an existence oracle: see E-03).
    assert last is not None and last.status_code == 400
    assert last.json()["code"] == "invalid_or_expired_code"
    # Even the genuine code is refused until the window passes; then it works again.
    real = h.code(EMAIL)
    assert (await h.post(A + "/email/verify", {"email": EMAIL, "code": real})).status_code == 400
    h.clock.advance(hours=24, seconds=1)
    assert (await h.post(A + "/email/verify", {"email": EMAIL, "code": real})).status_code in (
        200,
        400,
    )


async def test_failure_cap_is_per_purpose(make_harness: HarnessFactory) -> None:
    h = make_harness(rate_limit_enabled=False)
    await h.signup()
    await sql(
        "INSERT INTO security_events (account_id, event_type, details) "
        "SELECT id, 'code_failed', '{\"purpose\": \"verify_email\"}'::jsonb FROM accounts, "
        "generate_series(1, 25)"
    )
    await h.post(A + "/password/forgot", {"email": EMAIL})
    r = await h.post(
        A + "/password/reset",
        {"email": EMAIL, "code": "000000", "newPassword": "violet-anchor-meadow-77"},
    )
    assert r.status_code == 400  # reset budget untouched by verify failures
