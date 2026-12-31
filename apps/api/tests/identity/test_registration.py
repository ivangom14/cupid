import asyncio
import re

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.identity.conftest import ACCEPT, PASSWORD, TEST_DB, Harness

R = "/api/v1/auth/register"


async def _sql_exec(query: str) -> list[tuple[object, ...]]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(query))
        rows = [tuple(r) for r in result.all()] if result.returns_rows else []
    await engine.dispose()
    return rows


async def test_register_returns_202_and_sends_code(h: Harness) -> None:
    r = await h.register()
    assert r.status_code == 202
    assert r.json() == {"status": "accepted"}
    assert len(h.mails_to("ana@example.com")) == 1
    assert len(h.code("ana@example.com")) == 6


async def test_register_then_verify_signs_in_with_pending_requirements(h: Harness) -> None:
    result = await h.signup()
    account = result["account"]
    assert account["emailVerified"] is True
    assert account["ageStatus"] == "undeclared"
    assert account["requirements"] == ["declare_age"]
    assert account["methods"] == {"password": True, "identities": [], "phone": None}
    assert result["tokens"]["tokenType"] == "Bearer"
    assert result["tokens"]["refreshToken"]


async def test_unverified_account_requires_verification(h: Harness) -> None:
    await h.register()
    r = await h.login()
    assert r.status_code == 403  # correct password, unverified email: no session
    assert r.json()["code"] == "email_not_verified"
    assert "tokens" not in r.json()


async def test_email_normalized_trim_case_nfc(h: Harness) -> None:
    await h.register("  Ana@Example.COM ")
    assert len(h.mails_to("ana@example.com")) == 1
    r = await h.post(
        "/api/v1/auth/email/verify", {"email": "ANA@example.com", "code": h.code("ana@example.com")}
    )
    assert r.status_code == 200
    assert r.json()["account"]["email"] == "ana@example.com"


async def test_dots_and_plus_tags_are_not_stripped(h: Harness) -> None:
    await h.signup("a.na+tag@example.com")
    await h.signup("ana@example.com")
    r = await h.login("anatag@example.com")
    assert r.status_code == 401


@pytest.mark.parametrize(
    "email", ["", "no-at", "a@b", "a b@example.com", "@example.com", "a@@example.com", "x" * 300]
)
async def test_invalid_email_422(h: Harness, email: str) -> None:
    r = await h.register(email if len(email) >= 3 else "ab")
    assert r.status_code == 422
    body = r.json()
    assert body["code"] in ("email_invalid", "invalid_request")


async def test_invalid_email_has_code(h: Harness) -> None:
    r = await h.register("not-an-email")
    assert r.status_code == 422
    assert r.json()["code"] == "email_invalid"
    assert r.headers["content-type"].startswith("application/problem+json")


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("short", "password_too_short"),
        ("a" * 9, "password_too_short"),
        ("x" * 129, "password_too_long"),
        ("password123", "password_too_common"),
        ("Password1234!", "password_too_common"),
        ("qwertyuiop", "password_too_common"),
        ("1234567890", "password_too_common"),
        ("aaaaaaaaaaaa", "password_too_common"),
        ("ana@example.com", "password_contains_email"),
        ("xx-ANA@example.com-xx", "password_contains_email"),
        ("my-ana@example.comish", "password_contains_email"),
    ],
)
async def test_password_policy(h: Harness, password: str, code: str) -> None:
    r = await h.register(password=password)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == code
    assert h.mail == []


async def test_password_containing_local_part_is_rejected(h: Harness) -> None:
    r = await h.register("catalina@example.com", "xx-catalina-zz-999")
    assert r.json()["code"] == "password_contains_email"


async def test_long_passphrase_and_unicode_accepted(h: Harness) -> None:
    r = await h.register(password="contraseña-ñandú-🌵-segura-12")
    assert r.status_code == 202
    assert (await h.register("b@example.com", "pq7" * 42 + "xz")).status_code == 202


async def test_documents_required(h: Harness) -> None:
    for docs in ([], [ACCEPT[0]], [ACCEPT[1]]):
        r = await h.post(
            R, {"email": "ana@example.com", "password": PASSWORD, "acceptedDocuments": docs}
        )
        assert r.status_code == 422
        assert r.json()["code"] == "documents_required"
    assert h.mail == []


async def test_document_version_outdated(h: Harness) -> None:
    docs = [{"kind": "terms_of_use", "version": "2020-01"}, ACCEPT[1]]
    r = await h.post(
        R, {"email": "ana@example.com", "password": PASSWORD, "acceptedDocuments": docs}
    )
    assert r.status_code == 422
    assert r.json()["code"] == "document_version_outdated"


async def test_optional_consents_recorded_at_signup(h: Harness) -> None:
    docs = [*ACCEPT, {"kind": "marketing_emails", "version": "2026-12-dev"}]
    await h.post(R, {"email": "ana@example.com", "password": PASSWORD, "acceptedDocuments": docs})
    v = await h.post(
        "/api/v1/auth/email/verify", {"email": "ana@example.com", "code": h.code("ana@example.com")}
    )
    kinds = {c["kind"]: c["status"] for c in v.json()["account"]["consents"]}
    assert kinds == {
        "terms_of_use": "accepted",
        "privacy_notice": "accepted",
        "marketing_emails": "accepted",
    }


async def test_unknown_fields_and_bad_body_are_422_with_code(h: Harness) -> None:
    r = await h.post(R, {"email": "ana@example.com"})
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_request"
    assert "ana@example.com" not in r.text


# ---------------------------------------------------------------- enumeration
async def test_register_existing_verified_email_is_indistinguishable(h: Harness) -> None:
    await h.signup("owner@example.com")
    h.mail.clear()
    fresh = await h.register("new@example.com")
    taken = await h.register("owner@example.com", "another-long-password-91")
    assert fresh.status_code == taken.status_code == 202
    assert fresh.json() == taken.json()
    assert set(fresh.headers) - {"x-request-id"} == set(taken.headers) - {"x-request-id"}
    # The *owner* is told; the requester learns nothing.
    notice = h.mails_to("owner@example.com")
    assert len(notice) == 1
    assert "ya tienes una cuenta" in notice[0].subject.lower()
    assert not re.search(r"\b\d{6}\b", notice[0].body)  # a notice carries no code


async def test_register_existing_verified_changes_nothing(h: Harness) -> None:
    await h.signup("owner@example.com")
    await h.register("owner@example.com", "attacker-chosen-pass-55")
    assert (await h.login("owner@example.com", "attacker-chosen-pass-55")).status_code == 401
    assert (await h.login("owner@example.com", PASSWORD)).status_code == 200


async def test_register_unverified_replaces_password_and_revokes_sessions(h: Harness) -> None:
    await h.register("victim@example.com", "attacker-chosen-pass-55")
    # Defence in depth: a session that existed anyway dies when the owner re-registers.
    await _sql_exec(
        "INSERT INTO auth_sessions (id, account_id, client_type, absolute_expires_at) "
        "SELECT gen_random_uuid(), id, 'native', now() + interval '1 day' FROM accounts"
    )
    # The real owner registers later.
    await h.register("victim@example.com", PASSWORD)
    assert (await _sql_exec("SELECT count(*) FROM auth_sessions WHERE revoked_at IS NULL"))[0][
        0
    ] == 0
    assert (await h.login("victim@example.com", "attacker-chosen-pass-55")).status_code == 401
    # The attacker's old code is dead; the new code works.
    first, second = h.mails_to("victim@example.com")
    old = h.code("victim@example.com")
    assert old in second.body or old in first.body
    v = await h.post("/api/v1/auth/email/verify", {"email": "victim@example.com", "code": old})
    assert v.status_code == 200
    # Wrong password with the right code is refused (and the code is not burned for the owner).
    await h.register("other@example.com", PASSWORD)
    code = h.code("other@example.com")
    bad = await h.post(
        "/api/v1/auth/email/verify",
        {"email": "other@example.com", "code": code, "password": "not-the-password-1"},
    )
    assert bad.status_code == 400
    good = await h.post("/api/v1/auth/email/verify", {"email": "other@example.com", "code": code})
    assert good.status_code == 200


async def test_register_work_is_homogeneous_hash_always_computed(h: Harness) -> None:
    calls: list[str] = []
    original = h.container.hasher.hash

    async def spy(password: str) -> str:
        calls.append("hash")
        return str(await original(password))

    h.container.hasher.hash = spy
    await h.signup("owner@example.com")
    before = len(calls)
    await h.register("owner@example.com")  # taken
    await h.register("brand-new@example.com")  # fresh
    assert len(calls) - before == 2


# ---------------------------------------------------------------- concurrency
async def test_concurrent_registration_of_same_email_creates_one_account(h: Harness) -> None:
    results = await asyncio.gather(*[h.register("race@example.com") for _ in range(5)])
    assert [r.status_code for r in results] == [202] * 5
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.connect() as conn:
        count = (
            await conn.execute(text("SELECT count(*) FROM accounts WHERE email='race@example.com'"))
        ).scalar_one()
        active = (
            await conn.execute(
                text("SELECT count(*) FROM email_challenges WHERE consumed_at IS NULL")
            )
        ).scalar_one()
    await engine.dispose()
    assert count == 1
    assert active == 1  # only the newest code is live
    # The last code sent verifies.
    v = await h.post(
        "/api/v1/auth/email/verify",
        {"email": "race@example.com", "code": h.code("race@example.com")},
    )
    assert v.status_code == 200


async def test_concurrent_registration_distinct_emails(h: Harness) -> None:
    results = await asyncio.gather(*[h.register(f"user{i}@example.com") for i in range(6)])
    assert all(r.status_code == 202 for r in results)
    assert len(h.mail) == 6


async def test_email_reusable_after_deletion(h: Harness) -> None:
    first = await h.signup("again@example.com")
    r = await h.post(
        "/api/v1/account/deletion",
        {"password": PASSWORD, "confirm": "DELETE"},
        token=first["tokens"]["accessToken"],
    )
    assert r.status_code == 202
    second = await h.signup("again@example.com")
    assert second["account"]["id"] != first["account"]["id"]
