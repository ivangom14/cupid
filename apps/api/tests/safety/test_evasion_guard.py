"""Phase 13 (B-01, ADR 0028): a suspended person cannot delete the account and sign up again with
the same email (or Apple/Google identity) to evade the suspension. Real PostgreSQL."""

import asyncio
import logging
import uuid
from datetime import timedelta
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.core.config import Settings
from cupid_api.modules.identity.domain.vocabulary import AuthProvider
from cupid_api.modules.safety.application import evasion
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.identity.conftest import ACCEPT, GOOGLE_CLIENT, PASSWORD, TEST_DB, make_settings
from tests.matchmaking.helpers import Bed
from tests.safety.helpers import lift, restrict

A = "/api/v1/account"
EMAIL = "suspendida@example.com"
RETENTION = timedelta(days=180)  # PROVISIONAL default (pending legal review)


@pytest.fixture(autouse=True)
async def clean_key_versions(clean_tables: None) -> None:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE evasion_key_versions"))
    await engine.dispose()


async def ready(bed: Bed, email: str = EMAIL) -> tuple[uuid.UUID, str]:
    result = await bed.h.ready_user(email)
    return uuid.UUID(result["account"]["id"]), result["tokens"]["accessToken"]


async def delete_account(bed: Bed, email: str = EMAIL) -> None:
    """Sign in again (a suspension revoked the sessions) and delete the account over HTTP."""
    login = await bed.h.login(email)
    assert login.status_code == 200, login.text
    token = login.json()["tokens"]["accessToken"]
    r = await bed.h.post(f"{A}/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=token)
    assert r.status_code == 202, r.text


async def suspended_and_deleted(
    bed: Bed, *, hours: int | None = 72, email: str = EMAIL
) -> tuple[uuid.UUID, uuid.UUID]:
    account, _ = await ready(bed, email)
    restriction = await restrict(bed, account, RestrictionKind.SUSPENSION, hours=hours)
    await delete_account(bed, email)
    return account, restriction


async def accounts_with(bed: Bed, email: str) -> int:
    return int(await bed.scalar("SELECT count(*) FROM accounts WHERE email = :e", e=email))


async def try_register(bed: Bed, email: str = EMAIL) -> tuple[int, Any, bool]:
    """(status, body, a verification code was mailed)."""
    bed.h.mail.clear()
    r = await bed.h.register(email)
    return r.status_code, r.content, bool(bed.h.mails_to(email.strip().lower()))


async def test_deleting_a_suspended_account_keeps_only_an_irreversible_guard(bed: Bed) -> None:
    account, restriction = await suspended_and_deleted(bed)
    rows = await bed.sql(
        "SELECT restriction_id, identifier_kind, digest, key_version, status, expires_at,"
        " released_at FROM evasion_guards"
    )
    assert len(rows) == 1
    rid, kind, digest, version, status, expires_at, released_at = rows[0]
    assert (rid, kind, version, status, released_at) == (restriction, "email", "t1", "active", None)
    assert len(digest) == 32 and EMAIL.encode() not in digest
    ends_at = await bed.scalar(
        "SELECT ends_at FROM account_restrictions WHERE id = :r", r=restriction
    )
    assert expires_at == ends_at + RETENTION
    # The account is a tombstone: no email anywhere; the measure keeps its trace.
    assert await bed.scalar("SELECT email FROM accounts WHERE id = :a", a=account) is None
    dump = await bed.sql("SELECT evasion_guards::text FROM evasion_guards")
    assert EMAIL not in str(dump)


async def test_sign_up_is_refused_while_the_suspension_is_in_force(bed: Bed) -> None:
    await suspended_and_deleted(bed)
    status, _body, mailed = await try_register(bed)
    assert status == 202 and not mailed
    assert await accounts_with(bed, EMAIL) == 0
    assert (
        await bed.scalar(
            "SELECT count(*) FROM security_events WHERE event_type = 'register_refused'"
        )
        == 1
    )


@pytest.mark.parametrize("variant", ["  SUSPENDIDA@example.com ", "Suspendida@Example.COM"])
async def test_case_and_spaces_do_not_evade(bed: Bed, variant: str) -> None:
    await suspended_and_deleted(bed)
    status, _, mailed = await try_register(bed, variant)
    assert status == 202 and not mailed
    assert await accounts_with(bed, EMAIL) == 0


async def test_sign_up_is_allowed_once_the_suspension_has_expired(bed: Bed) -> None:
    await suspended_and_deleted(bed, hours=48)
    bed.h.clock.advance(hours=49)
    status, _, mailed = await try_register(bed)
    assert status == 202 and mailed
    assert await accounts_with(bed, EMAIL) == 1
    # The identifier stays until its (provisional) retention ends, without blocking anything.
    assert await bed.scalar("SELECT count(*) FROM evasion_guards WHERE status = 'active'") == 1


async def test_a_revoked_suspension_releases_the_guard_and_never_blocks(bed: Bed) -> None:
    _, restriction = await suspended_and_deleted(bed)
    assert await lift(bed, restriction)
    row = (await bed.sql("SELECT status, digest, released_at FROM evasion_guards"))[0]
    assert row[0] == "released" and row[1] is None and row[2] is not None
    status, _, mailed = await try_register(bed)
    assert status == 202 and mailed
    assert await accounts_with(bed, EMAIL) == 1


async def test_a_permanent_suspension_has_no_artificial_end(bed: Bed) -> None:
    _, restriction = await suspended_and_deleted(bed, hours=None)
    assert await bed.scalar("SELECT expires_at FROM evasion_guards") is None
    bed.h.clock.advance(days=1000)
    async with bed.sm() as s:
        assert await evasion.purge(s, bed.now) == 0
        await s.commit()
    status, _, mailed = await try_register(bed)
    assert status == 202 and not mailed
    # Revoking it (e.g. an upheld appeal) is the only way out, and it releases the guard.
    assert await lift(bed, restriction)
    _, _, mailed = await try_register(bed)
    assert mailed


async def test_several_suspensions_block_until_the_last_one_ends(bed: Bed) -> None:
    account, _ = await ready(bed)
    await restrict(bed, account, RestrictionKind.SUSPENSION, hours=24)
    await restrict(bed, account, RestrictionKind.SUSPENSION, hours=240)
    await restrict(bed, account, RestrictionKind.CONTACT, hours=480)  # not a suspension
    await delete_account(bed)
    assert await bed.scalar("SELECT count(*) FROM evasion_guards") == 2
    bed.h.clock.advance(hours=25)
    assert (await try_register(bed))[2] is False
    bed.h.clock.advance(hours=240)
    assert (await try_register(bed))[2] is True


async def test_old_settled_suspensions_do_not_create_guards(bed: Bed) -> None:
    account, _ = await ready(bed)
    old = await restrict(bed, account, RestrictionKind.SUSPENSION, hours=1)
    revoked = await restrict(bed, account, RestrictionKind.SUSPENSION, hours=100)
    assert await lift(bed, revoked)
    bed.h.clock.advance(hours=2)
    assert old
    await delete_account(bed)
    assert await bed.scalar("SELECT count(*) FROM evasion_guards") == 0
    assert (await try_register(bed))[2] is True


async def test_accounts_without_a_suspension_keep_nothing(bed: Bed) -> None:
    account, _ = await ready(bed)
    other, _ = await ready(bed, "otra@example.com")
    from tests.safety.helpers import block_by_account

    await block_by_account(bed, other, account)  # an ordinary block is NOT a measure
    await restrict(bed, account, RestrictionKind.CONTACT, hours=48)
    await delete_account(bed)
    assert await bed.scalar("SELECT count(*) FROM evasion_guards") == 0
    assert await bed.scalar("SELECT count(*) FROM evasion_key_versions") == 0
    assert (await try_register(bed))[2] is True


async def test_concurrent_sign_ups_cannot_slip_through(bed: Bed) -> None:
    await suspended_and_deleted(bed)
    bed.h.mail.clear()
    results = await asyncio.gather(*(bed.h.register(EMAIL) for _ in range(6)))
    assert {r.status_code for r in results} == {202}
    assert not bed.h.mails_to(EMAIL)
    assert await accounts_with(bed, EMAIL) == 0


async def test_sign_up_racing_the_deletion_never_yields_a_clean_account(bed: Bed) -> None:
    account, _ = await ready(bed)
    await restrict(bed, account, RestrictionKind.SUSPENSION, hours=72)
    login = await bed.h.login(EMAIL)
    token = login.json()["tokens"]["accessToken"]
    deletion, *signups = await asyncio.gather(
        bed.h.post(f"{A}/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=token),
        *(bed.h.register(EMAIL) for _ in range(3)),
    )
    assert deletion.status_code == 202
    assert all(r.status_code == 202 for r in signups)
    # Either the sign-up saw the old account (email still taken) or the committed guard.
    assert await accounts_with(bed, EMAIL) == 0
    assert (await try_register(bed))[2] is False


async def test_the_same_google_identity_cannot_come_back(bed: Bed) -> None:
    h = bed.h
    nonce = (await h.post("/api/v1/auth/oidc/nonce")).json()["nonce"]
    sub = "g-suspended-subject"

    def token(n: str) -> str:
        return h.jwks.token(
            sub=sub,
            aud=GOOGLE_CLIENT,
            iss="https://accounts.google.com",
            nonce=n,
            now=h.clock.now(),
            email=None,
        )

    body = {"idToken": token(nonce), "nonce": nonce, "acceptedDocuments": ACCEPT}
    r = await h.post(f"/api/v1/auth/oidc/{AuthProvider.GOOGLE.value}", body)
    assert r.status_code == 200, r.text
    account = uuid.UUID(r.json()["account"]["id"])
    await restrict(bed, account, RestrictionKind.SUSPENSION, hours=72)
    nonce2 = (await h.post("/api/v1/auth/oidc/nonce")).json()["nonce"]
    r2 = await h.post(
        f"/api/v1/auth/oidc/{AuthProvider.GOOGLE.value}",
        {"idToken": token(nonce2), "nonce": nonce2, "acceptedDocuments": ACCEPT},
    )
    access = r2.json()["tokens"]["accessToken"]
    age = await h.put(f"{A}/age", {"birthDate": "1990-05-17", "confirmsAdult": True}, token=access)
    assert age.status_code in (200, 403), age.text
    deletion = await h.post(f"{A}/deletion", {"confirm": "DELETE"}, token=access)
    assert deletion.status_code == 202, deletion.text
    kinds = await bed.sql("SELECT identifier_kind FROM evasion_guards")
    assert [k[0] for k in kinds] == ["oidc"]
    nonce3 = (await h.post("/api/v1/auth/oidc/nonce")).json()["nonce"]
    again = await h.post(
        f"/api/v1/auth/oidc/{AuthProvider.GOOGLE.value}",
        {"idToken": token(nonce3), "nonce": nonce3, "acceptedDocuments": ACCEPT},
    )
    assert again.status_code == 403
    assert again.json()["code"] == "account_disabled"
    assert await bed.scalar("SELECT count(*) FROM auth_identities") == 0


async def test_the_same_phone_number_cannot_come_back(bed: Bed) -> None:
    """Phase 14B (ADR 0033): the number of a suspended account is guarded like its email."""
    h = bed.h
    result = await h.phone_signup()
    account = uuid.UUID(result["account"]["id"])
    await restrict(bed, account, RestrictionKind.SUSPENSION, hours=72)
    h.clock.advance(seconds=61)
    await h.phone_code()
    again = await h.phone_verify(h.sms_code(), accepted=[])  # sessions were revoked: sign in
    assert again.status_code == 200, again.text
    access = again.json()["tokens"]["accessToken"]
    deletion = await h.post(f"{A}/deletion", {"confirm": "DELETE"}, token=access)
    assert deletion.status_code == 202, deletion.text
    kinds = await bed.sql("SELECT identifier_kind FROM evasion_guards")
    assert [k[0] for k in kinds] == ["phone"]
    h.clock.advance(seconds=61)
    await h.phone_code()
    refused = await h.phone_verify(h.sms_code())
    assert refused.status_code == 403
    assert refused.json()["code"] == "account_disabled"
    assert await bed.scalar("SELECT count(*) FROM accounts WHERE phone IS NOT NULL") == 0


async def test_refused_and_accepted_sign_ups_answer_the_same(bed: Bed) -> None:
    await suspended_and_deleted(bed)
    refused = await bed.h.register(EMAIL)
    fresh = await bed.h.register("nueva@example.com")
    assert refused.status_code == fresh.status_code == 202
    assert refused.content == fresh.content
    assert set(refused.headers) - {"x-request-id"} == set(fresh.headers) - {"x-request-id"}


async def test_neither_the_email_nor_the_digest_reach_the_logs(
    bed: Bed, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    await suspended_and_deleted(bed)
    await try_register(bed)
    digest = bytes((await bed.sql("SELECT digest FROM evasion_guards"))[0][0])
    text_logs = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "sign-up refused" in text_logs
    for needle in (EMAIL, "suspendida", digest.hex(), digest.hex()[:12]):
        assert needle not in text_logs


async def test_purge_removes_guards_after_their_retention_only(bed: Bed) -> None:
    await suspended_and_deleted(bed, hours=24)
    bed.h.clock.advance(hours=25)
    async with bed.sm() as s:
        assert await evasion.purge(s, bed.now) == 0  # suspension over, retention running
        await s.commit()
    bed.h.clock.advance(days=181)
    async with bed.sm() as s:
        assert await evasion.purge(s, bed.now) == 1
        await s.commit()
    assert await bed.scalar("SELECT count(*) FROM evasion_guards") == 0


async def test_purge_removes_released_guards(bed: Bed) -> None:
    _, restriction = await suspended_and_deleted(bed, hours=None)
    await lift(bed, restriction)
    async with bed.sm() as s:
        assert await evasion.purge(s, bed.now) == 1
        await s.commit()


async def test_guards_follow_their_measure_and_never_pin_the_account(bed: Bed) -> None:
    account, restriction = await suspended_and_deleted(bed)
    fks = await bed.sql(
        "SELECT confrelid::regclass::text, confdeltype FROM pg_constraint"
        " WHERE conrelid = 'evasion_guards'::regclass AND contype = 'f'"
    )
    assert fks == [("account_restrictions", "c")]  # bound to the measure, cascades with it
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        with pytest.raises(IntegrityError):
            async with conn.begin_nested():
                await conn.execute(
                    text(
                        "INSERT INTO evasion_guards (id, restriction_id, identifier_kind, digest,"
                        " key_version) VALUES (gen_random_uuid(), gen_random_uuid(), 'email',"
                        " decode(repeat('ab', 32), 'hex'), 't1')"
                    )
                )
        with pytest.raises(IntegrityError):  # an active guard always has a 32-byte digest
            async with conn.begin_nested():
                await conn.execute(
                    text(
                        "INSERT INTO evasion_guards (id, restriction_id, identifier_kind, digest,"
                        " key_version) VALUES (gen_random_uuid(), :r, 'email', NULL, 't1')"
                    ),
                    {"r": restriction},
                )
        await conn.execute(
            text("DELETE FROM account_restrictions WHERE id = :r"), {"r": restriction}
        )
    await engine.dispose()
    assert await bed.scalar("SELECT count(*) FROM evasion_guards") == 0
    assert await bed.scalar("SELECT status FROM accounts WHERE id = :a", a=account) == "deleted"


@pytest.fixture
def no_env_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """pydantic-settings deep-merges dict fields from the environment: isolate explicit keys."""
    monkeypatch.delenv("EVASION_HMAC_KEYS", raising=False)
    monkeypatch.delenv("EVASION_HMAC_ACTIVE_VERSION", raising=False)


def keyed(**keys: str) -> Settings:
    active = list(keys)[-1]
    return make_settings(
        evasion_hmac_keys={v: SecretStr(k) for v, k in keys.items()},
        evasion_hmac_active_version=active,
    )


K1 = "test-only-evasion-key-0123456789-abcdefghijklmnopqrstuv"  # tests/conftest.py's `t1`
K2 = "second-evasion-key-for-rotation-tests-0123456789-abcdef"


async def test_rotation_keeps_old_guards_effective_while_their_key_is_configured(
    bed: Bed,
    no_env_keys: None,
) -> None:
    await suspended_and_deleted(bed)
    rotated = keyed(t1=K1, t2=K2)
    async with bed.sm() as s:
        assert await evasion.refuses_sign_up(s, rotated, [("email", EMAIL)], bed.now)
        await evasion.check_key_versions(s, rotated, bed.now)  # nothing missing
    # New guards are written with the active version.
    other, _ = await ready(bed, "otra@example.com")
    await restrict(bed, other, RestrictionKind.SUSPENSION, hours=72)
    async with bed.sm() as s:
        assert await evasion.guard_deleted_account(s, rotated, other, bed.now) == 1
        await s.commit()
    versions = await bed.sql("SELECT key_version FROM evasion_guards ORDER BY key_version")
    assert [v[0] for v in versions] == ["t1", "t2"]


async def test_a_missing_key_version_refuses_to_start_instead_of_losing_protection(
    bed: Bed,
    no_env_keys: None,
) -> None:
    await suspended_and_deleted(bed)
    dropped = keyed(t2=K2)
    async with bed.sm() as s:
        # Why the start-up check exists: without t1 the guard can no longer match.
        assert not await evasion.refuses_sign_up(s, dropped, [("email", EMAIL)], bed.now)
        with pytest.raises(evasion.EvasionKeyError, match="t1"):
            await evasion.check_key_versions(s, dropped, bed.now)


async def test_a_reused_version_name_with_another_secret_is_detected(
    bed: Bed, no_env_keys: None
) -> None:
    await suspended_and_deleted(bed)
    wrong = keyed(t1=K2)
    async with bed.sm() as s:
        with pytest.raises(evasion.EvasionKeyError, match="different secret"):
            await evasion.check_key_versions(s, wrong, bed.now)


async def test_expired_guards_need_no_key(bed: Bed, no_env_keys: None) -> None:
    await suspended_and_deleted(bed, hours=24)
    bed.h.clock.advance(hours=25)
    async with bed.sm() as s:
        await evasion.check_key_versions(s, keyed(t2=K2), bed.now)  # nothing still blocking


def test_digest_is_keyed_and_distinguishes_kinds() -> None:
    a = evasion.digest(b"k" * 32, "email", EMAIL)
    assert a == evasion.digest(b"k" * 32, "email", EMAIL)
    assert a != evasion.digest(b"j" * 32, "email", EMAIL)
    assert a != evasion.digest(b"k" * 32, "oidc", EMAIL)
    assert len(a) == 32
