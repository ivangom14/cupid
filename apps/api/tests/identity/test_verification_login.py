import asyncio
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.identity.conftest import PASSWORD, TEST_DB, Harness, HarnessFactory

VERIFY = "/api/v1/auth/email/verify"
EMAIL = "ana@example.com"


async def _fetch(query: str) -> list[tuple[Any, ...]]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.connect() as conn:
        rows = [tuple(r) for r in (await conn.execute(text(query))).all()]
    await engine.dispose()
    return rows


# ---------------------------------------------------------------- verification
async def test_wrong_code_generic_400(h: Harness) -> None:
    await h.register()
    r = await h.post(
        VERIFY, {"email": EMAIL, "code": "000000" if h.code(EMAIL) != "000000" else "111111"}
    )
    assert r.status_code == 400
    assert r.json()["code"] == "invalid_or_expired_code"


async def test_unknown_email_gets_the_same_400(h: Harness) -> None:
    await h.register()
    unknown = await h.post(VERIFY, {"email": "ghost@example.com", "code": "123456"})
    wrong = await h.post(
        VERIFY, {"email": EMAIL, "code": "123456" if h.code(EMAIL) != "123456" else "654321"}
    )
    assert unknown.status_code == wrong.status_code == 400
    strip = {"requestId", "instance"}
    assert {k: v for k, v in unknown.json().items() if k not in strip} == {
        k: v for k, v in wrong.json().items() if k not in strip
    }


async def test_malformed_email_and_code_do_not_crash(h: Harness) -> None:
    for payload in (
        {"email": "nonsense", "code": "123456"},
        {"email": EMAIL, "code": "abcd"},
        {"email": EMAIL, "code": "1" * 12},
    ):
        r = await h.post(VERIFY, payload)
        assert r.status_code == 400


async def test_code_is_single_use(h: Harness) -> None:
    await h.register()
    code = h.code(EMAIL)
    assert (await h.post(VERIFY, {"email": EMAIL, "code": code})).status_code == 200
    again = await h.post(VERIFY, {"email": EMAIL, "code": code})
    assert again.status_code == 400


async def test_code_expires(h: Harness) -> None:
    await h.register()
    code = h.code(EMAIL)
    h.clock.advance(minutes=31)
    assert (await h.post(VERIFY, {"email": EMAIL, "code": code})).status_code == 400


async def test_code_valid_just_before_expiry(h: Harness) -> None:
    await h.register()
    code = h.code(EMAIL)
    h.clock.advance(minutes=29, seconds=59)
    assert (await h.post(VERIFY, {"email": EMAIL, "code": code})).status_code == 200


async def test_five_attempts_lock_the_code_even_for_the_right_one(h: Harness) -> None:
    await h.register()
    real = h.code(EMAIL)
    bad = "000000" if real != "000000" else "000001"
    for _ in range(5):
        assert (await h.post(VERIFY, {"email": EMAIL, "code": bad})).status_code == 400
    # Locked: the genuine code no longer works until a new one is requested.
    assert (await h.post(VERIFY, {"email": EMAIL, "code": real})).status_code == 400
    await h.post("/api/v1/auth/email/resend", {"email": EMAIL})
    assert (await h.post(VERIFY, {"email": EMAIL, "code": h.code(EMAIL)})).status_code == 200


async def test_concurrent_wrong_guesses_never_exceed_five_attempts(
    make_harness: HarnessFactory,
) -> None:
    h = make_harness(rate_limit_enabled=False)  # isolate the per-code attempt limit
    await h.register()
    real = h.code(EMAIL)
    guesses = [f"{i:06d}" for i in range(100000, 100012) if f"{i:06d}" != real]
    results = await asyncio.gather(*[h.post(VERIFY, {"email": EMAIL, "code": g}) for g in guesses])
    assert all(r.status_code == 400 for r in results)
    rows = await _fetch("SELECT attempts FROM email_challenges")
    assert rows == [(5,)]
    assert (await h.post(VERIFY, {"email": EMAIL, "code": real})).status_code == 400


async def test_concurrent_use_of_correct_code_succeeds_once(h: Harness) -> None:
    await h.register()
    code = h.code(EMAIL)
    results = await asyncio.gather(
        *[h.post(VERIFY, {"email": EMAIL, "code": code}) for _ in range(4)]
    )
    assert sorted(r.status_code for r in results) == [200, 400, 400, 400]


async def test_resend_supersedes_previous_code(h: Harness) -> None:
    await h.register()
    old = h.code(EMAIL)
    h.mail.clear()
    r = await h.post("/api/v1/auth/email/resend", {"email": EMAIL})
    assert r.status_code == 202
    new = h.code(EMAIL)
    assert (await h.post(VERIFY, {"email": EMAIL, "code": old})).status_code == (
        200 if old == new else 400
    )


async def test_resend_is_silent_for_unknown_and_verified(h: Harness) -> None:
    unknown = await h.post("/api/v1/auth/email/resend", {"email": "ghost@example.com"})
    assert unknown.status_code == 202
    assert h.mail == []
    await h.signup()
    h.mail.clear()
    known = await h.post("/api/v1/auth/email/resend", {"email": EMAIL})
    assert known.status_code == 202
    assert known.json() == unknown.json()
    assert h.mail == []


async def test_code_is_stored_hashed_not_plain(h: Harness) -> None:
    await h.register()
    code = h.code(EMAIL)
    rows = await _fetch("SELECT code_hash FROM email_challenges")
    blob = bytes(rows[0][0])
    assert len(blob) == 32
    assert code.encode() not in blob
    assert blob != code.encode()


async def test_verify_disabled_account_403(h: Harness) -> None:
    await h.register()
    code = h.code(EMAIL)
    await _fetch("SELECT 1")
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE accounts SET status='disabled', disabled_at=now()"))
    await engine.dispose()
    r = await h.post(VERIFY, {"email": EMAIL, "code": code})
    assert r.status_code == 403
    assert r.json()["code"] == "account_disabled"


# ---------------------------------------------------------------- login
async def test_login_success(h: Harness) -> None:
    await h.signup()
    r = await h.login()
    assert r.status_code == 200
    body = r.json()
    assert body["account"]["email"] == EMAIL
    assert body["tokens"]["refreshToken"]
    assert body["tokens"]["accessTokenExpiresAt"] == "2026-12-09T12:10:00Z"


async def test_login_wrong_password_and_unknown_email_are_identical(h: Harness) -> None:
    await h.signup()
    wrong = await h.login(EMAIL, "not-the-right-password-1")
    unknown = await h.login("ghost@example.com", PASSWORD)
    malformed = await h.login("garbage", PASSWORD)
    assert wrong.status_code == unknown.status_code == malformed.status_code == 401
    for r in (wrong, unknown, malformed):
        assert r.json()["code"] == "invalid_credentials"
    strip = ("requestId",)
    norm = [
        {k: v for k, v in r.json().items() if k not in strip} for r in (wrong, unknown, malformed)
    ]
    assert norm[0] == norm[1] == norm[2]


async def test_login_always_runs_one_argon2_verification(h: Harness) -> None:
    await h.signup()
    calls: list[str] = []
    original = h.container.hasher.verify

    async def spy(password_hash: str, password: str) -> bool:
        calls.append(password_hash)
        return bool(await original(password_hash, password))

    h.container.hasher.verify = spy
    await h.login(EMAIL, "wrong-password-value-1")
    await h.login("ghost@example.com", "wrong-password-value-1")
    assert len(calls) == 2
    assert calls[1] == h.container.hasher.dummy_hash


async def test_login_unverified_is_refused_with_correct_password_only(h: Harness) -> None:
    await h.register()
    r = await h.login()
    assert r.status_code == 403
    assert r.json()["code"] == "email_not_verified"
    # Still verified-with-pending-requirements flows: declare_age is pending after verification.
    await h.post("/api/v1/auth/email/verify", {"email": EMAIL, "code": h.code(EMAIL)})
    ok = await h.login()
    assert ok.status_code == 200
    assert ok.json()["account"]["requirements"] == ["declare_age"]


async def test_login_disabled_only_reveals_with_correct_password(h: Harness) -> None:
    await h.signup()
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE accounts SET status='disabled', disabled_at=now()"))
    await engine.dispose()
    good = await h.login(EMAIL, PASSWORD)
    bad = await h.login(EMAIL, "wrong-password-value-1")
    assert good.status_code == 403
    assert good.json()["code"] == "account_disabled"
    assert bad.status_code == 401
    assert bad.json()["code"] == "invalid_credentials"


async def test_login_rehashes_when_parameters_change(h: Harness) -> None:
    await h.signup()
    before = (await _fetch("SELECT password_hash FROM password_credentials"))[0][0]
    from cupid_api.modules.identity.infrastructure.hasher import Argon2PasswordHasher

    h.container.hasher = Argon2PasswordHasher(time_cost=2, memory_cost_kib=16, parallelism=1)
    assert (await h.login()).status_code == 200
    after = (await _fetch("SELECT password_hash FROM password_credentials"))[0][0]
    assert before != after
    assert "m=16,t=2" in str(after)
    assert (await h.login()).status_code == 200


async def test_password_is_argon2id_and_not_plain(h: Harness) -> None:
    await h.signup()
    stored = str((await _fetch("SELECT password_hash FROM password_credentials"))[0][0])
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored


async def test_login_for_social_only_account_is_generic(h: Harness) -> None:
    r = await h.oidc()
    assert r.status_code == 200
    login = await h.login("maria@example.com", PASSWORD)
    assert login.status_code == 401
    assert login.json()["code"] == "invalid_credentials"


async def test_login_password_case_sensitive_and_nfkc(h: Harness) -> None:
    await h.signup()
    assert (await h.login(EMAIL, PASSWORD.upper())).status_code == 401
    fullwidth = "pass-fullwidth-9".translate({c: c + 0xFEE0 for c in range(0x21, 0x7F)})
    await h.signup("uni@example.com", fullwidth)  # fullwidth -> NFKC
    assert (await h.login("uni@example.com", "pass-fullwidth-9")).status_code == 200
