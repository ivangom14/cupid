"""Phase 14 (ADR 0032): controlled test accounts `*full@example.com`.

Pattern (valid and excluded variants), public sign-up refusal, no mail ever, login with the
shared development password through the normal Argon2id path, CLI-style management without
duplicates, the persistent flag and its DB CHECK, and the environment gate (never production).
"""

from collections.abc import AsyncIterator
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.core.config import SHARED_TEST_ACCOUNT_PASSWORD
from cupid_api.modules.identity.application import test_accounts
from cupid_api.modules.identity.application.ports import OutboundEmail
from cupid_api.modules.identity.domain.email import parse_email
from cupid_api.modules.identity.domain.test_accounts import is_test_account_email
from cupid_api.modules.identity.infrastructure.email_senders import (
    MemoryEmailSender,
    SuppressingEmailSender,
)
from tests.identity.conftest import TEST_DB, Harness, HarnessFactory, make_settings

# The ten owner's accounts are only an example: ANY address of the pattern qualifies.
TEN = [
    "nuriafull@example.com",
    "juanfull@example.com",
    "laurafull@example.com",
    "carlosfull@example.com",
    "marta.full@example.com",
    "pablofull@example.com",
    "elenafull@example.com",
    "davidfull@example.com",
    "sofiafull@example.com",
    "alvarofull@example.com",
]
VALID = [*TEN, "nuevafull@example.com", "full@example.com", "a-b_c.full@example.com"]
EXCLUDED = [
    "nuriafull@example.co",  # look-alike domains
    "nuriafull@examp1e.com",
    "nuriafull@example.com.es",
    "nuriafull@example.org",
    "nuriafull@mail.example.com",  # subdomain
    "nuriafull@sub.example.com",
    "nuriafull@exampleexample.com",
    "nuriafull@xexample.com",
    "fullnuria@example.com",  # `full` elsewhere in the local part
    "nuriafuller@example.com",
    "nuria.full.x@example.com",
    "nuriafull+tag@example.com",  # sub-addressing never makes a separate controlled account
    "nuria+full@example.com",
    "nuriaful@example.com",
    "nuriafulll@example.com",
    "nuria@example.com",
    "nuriafull@",
    "full",
    "",
]


def test_pattern_accepts_every_address_ending_in_full_at_example_com() -> None:
    for email in VALID:
        assert is_test_account_email(parse_email(email)), email


def test_pattern_after_normalization_case_and_spaces() -> None:
    assert is_test_account_email(parse_email("  NuriaFULL@Example.COM "))
    # Callers must normalize first: raw upper case is not silently accepted here.
    assert not is_test_account_email("NuriaFull@example.com")
    assert not is_test_account_email(None)


def test_pattern_rejects_every_variant() -> None:
    for email in EXCLUDED:
        assert not is_test_account_email(email), email
    # Unicode look-alikes survive NFC/lower-case as different characters: never matched.
    for email in ("nuriafuIl@example.com", "nuriafull@exаmple.com", "nuriaｆull@example.com"):
        assert not is_test_account_email(email.lower()), email


@pytest.fixture
async def sm() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _ensure(h: Harness, sm: async_sessionmaker[AsyncSession], email: str) -> Any:
    async with sm() as session:
        return await test_accounts.ensure_test_account(
            session, h.container.settings, h.container.hasher, email, h.clock.now()
        )


async def test_public_sign_up_with_the_pattern_is_refused(h: Harness) -> None:
    for email in ("nuevafull@example.com", "NuriaFull@Example.com"):
        r = await h.register(email)
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "email_reserved"
    assert h.mail == []
    # A look-alike is an ordinary address: normal sign-up (and it DOES get its email).
    r = await h.register("nuriafull@example.org")
    assert r.status_code == 202
    assert len(h.mails_to("nuriafull@example.org")) == 1


async def test_oidc_sign_up_with_a_pattern_email_is_refused(h: Harness) -> None:
    r = await h.oidc("google", sub="g-test", email="juanfull@example.com")
    assert r.status_code == 422
    assert r.json()["code"] == "email_reserved"


async def test_ten_accounts_sign_in_with_the_shared_password_and_get_no_mail(
    h: Harness, sm: async_sessionmaker[AsyncSession]
) -> None:
    for email in TEN:
        _account_id, created = await _ensure(h, sm, email)
        assert created
    for email in TEN:
        r = await h.login(email, SHARED_TEST_ACCOUNT_PASSWORD)
        assert r.status_code == 200, (email, r.text)
        body = r.json()
        assert body["account"]["emailVerified"] is True  # verified without any code
        token = body["tokens"]["accessToken"]
        # Normal flows that would send mail to anyone else: nothing is sent to them.
        await h.post("/api/v1/auth/password/forgot", {"email": email})
        await h.post("/api/v1/auth/email/resend", {"email": email})
        await h.register(email)
        r = await h.put(
            "/api/v1/account/password",
            {"currentPassword": SHARED_TEST_ACCOUNT_PASSWORD, "newPassword": "otra-clave-larga-1"},
            token=token,
        )
        assert r.status_code == 204, r.text
    assert h.mail == []
    # Wrong password: same generic answer as for everyone.
    r = await h.login(TEN[0], "no-es-la-clave")
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_credentials"


async def test_a_normal_user_does_receive_every_email(h: Harness) -> None:
    await h.ready_user("ana@example.com")
    kinds = [m.kind for m in h.mails_to("ana@example.com")]
    assert kinds == ["verification_code"]
    await h.post("/api/v1/auth/password/forgot", {"email": "ana@example.com"})
    assert h.mails_to("ana@example.com")[-1].kind == "password_reset_code"
    assert h.mails_to("ana@example.com")[-1].html  # branded HTML alternative


async def test_ensure_is_idempotent_and_adopts_without_duplicates(
    h: Harness, sm: async_sessionmaker[AsyncSession]
) -> None:
    first, created = await _ensure(h, sm, "laurafull@example.com")
    again, created_again = await _ensure(h, sm, "LauraFull@example.com")
    assert created and not created_again
    assert first == again
    async with sm() as session:
        count = await session.scalar(
            text("SELECT count(*) FROM accounts WHERE email = 'laurafull@example.com'")
        )
        flagged = await session.scalar(
            text("SELECT is_test_account FROM accounts WHERE email = 'laurafull@example.com'")
        )
    assert count == 1 and flagged is True


async def test_password_reset_by_the_operator_revokes_sessions(
    h: Harness, sm: async_sessionmaker[AsyncSession]
) -> None:
    await _ensure(h, sm, "davidfull@example.com")
    r = await h.login("davidfull@example.com", SHARED_TEST_ACCOUNT_PASSWORD)
    token = r.json()["tokens"]["accessToken"]
    async with sm() as session:
        await test_accounts.reset_test_account_password(
            session,
            h.container.settings,
            h.container.hasher,
            "davidfull@example.com",
            h.clock.now(),
        )
    assert (await h.get("/api/v1/account", token=token)).status_code == 401


async def test_operator_refuses_addresses_outside_the_pattern(
    h: Harness, sm: async_sessionmaker[AsyncSession]
) -> None:
    for email in ("ana@example.com", "nuriafull@example.org", "fullnuria@example.com"):
        with pytest.raises(test_accounts.TestAccountError):
            await _ensure(h, sm, email)


async def test_the_flag_cannot_be_set_on_an_ordinary_address(
    h: Harness, sm: async_sessionmaker[AsyncSession]
) -> None:
    await h.signup("ana@example.com")
    async with sm() as session:
        with pytest.raises(IntegrityError):
            await session.execute(
                text("UPDATE accounts SET is_test_account = true WHERE email = 'ana@example.com'")
            )
            await session.commit()


async def test_production_never_allows_test_accounts(
    make_harness: HarnessFactory, sm: async_sessionmaker[AsyncSession]
) -> None:
    # A flagged account in an environment where they are disabled can neither sign in nor
    # refresh (production: the gate is hard-wired off).
    h = make_harness()
    await _ensure(h, sm, "pablofull@example.com")
    blocked = make_harness(test_accounts_enabled=False)
    r = await blocked.login("pablofull@example.com", SHARED_TEST_ACCOUNT_PASSWORD)
    assert r.status_code == 403
    assert r.json()["code"] == "account_disabled"
    async with sm() as session:
        with pytest.raises(test_accounts.TestAccountError):
            await test_accounts.ensure_test_account(
                session,
                blocked.container.settings,
                blocked.container.hasher,
                "otrafull@example.com",
                blocked.clock.now(),
            )


def test_settings_gate_per_environment() -> None:
    from tests.security.review2.conftest import production_settings

    assert make_settings().test_accounts_allowed  # test
    assert not make_settings(test_accounts_enabled=False).test_accounts_allowed
    assert not production_settings().test_accounts_allowed  # production: hard-wired off
    assert not production_settings(app_env="staging").test_accounts_allowed  # opt-in only
    with pytest.raises(ValidationError, match="never enabled in production"):
        production_settings(test_accounts_enabled=True)
    with pytest.raises(ValidationError, match="TEST_ACCOUNT_PASSWORD"):
        production_settings(app_env="staging", test_accounts_enabled=True)
    with pytest.raises(ValidationError, match="TEST_ACCOUNT_PASSWORD"):
        production_settings(
            app_env="staging",
            test_accounts_enabled=True,
            test_account_password=SHARED_TEST_ACCOUNT_PASSWORD,
        )
    staging = production_settings(
        app_env="staging", test_accounts_enabled=True, test_account_password="clave-propia-staging"
    )
    assert staging.test_accounts_password() == "clave-propia-staging"
    with pytest.raises(RuntimeError):
        production_settings().test_accounts_password()


async def test_suppressing_sender_drops_only_the_pattern() -> None:
    inner = MemoryEmailSender()
    sender = SuppressingEmailSender(inner)
    for to in ["juanfull@example.com", "Marta.Full@example.com", "ana@example.com", "x@cupii.app"]:
        await sender.send(OutboundEmail(to, "s", "b"))
    assert [m.to for m in inner.outbox] == ["ana@example.com", "x@cupii.app"]
