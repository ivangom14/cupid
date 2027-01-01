from datetime import date
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.modules.identity.domain.age import age_on, parse_birth_date
from cupid_api.modules.identity.domain.errors import AuthError
from tests.identity.conftest import OTHER_PASSWORD, PASSWORD, TEST_DB, Harness

A = "/api/v1/account"
EMAIL = "ana@example.com"


async def _sql(query: str) -> list[tuple[Any, ...]]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(query))
        rows = [tuple(r) for r in result.all()] if result.returns_rows else []
    await engine.dispose()
    return rows


# ================================================================ forgot / reset
async def test_forgot_is_202_and_identical_for_unknown(h: Harness) -> None:
    await h.signup()
    h.mail.clear()
    known = await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    unknown = await h.post("/api/v1/auth/password/forgot", {"email": "ghost@example.com"})
    garbage = await h.post("/api/v1/auth/password/forgot", {"email": "garbage"})
    assert known.status_code == unknown.status_code == garbage.status_code == 202
    assert known.json() == unknown.json() == garbage.json()
    assert len(h.mails_to(EMAIL)) == 1
    assert h.mails_to("ghost@example.com") == []


async def test_reset_changes_password_revokes_all_sessions(h: Harness) -> None:
    t1 = (await h.signup())["tokens"]
    t2 = (await h.login()).json()["tokens"]
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    code = h.code(EMAIL, kind="reset")
    r = await h.post(
        "/api/v1/auth/password/reset", {"email": EMAIL, "code": code, "newPassword": OTHER_PASSWORD}
    )
    assert r.status_code == 204
    for t in (t1, t2):
        assert (await h.get(A, token=t["accessToken"])).status_code == 401
        refresh = await h.post("/api/v1/auth/refresh", {"refreshToken": t["refreshToken"]})
        assert refresh.status_code == 401
    assert (await h.login(password=PASSWORD)).status_code == 401
    assert (await h.login(password=OTHER_PASSWORD)).status_code == 200
    assert any("ha cambiado" in m.subject for m in h.mails_to(EMAIL))


async def test_reset_code_single_use_and_expiry(h: Harness) -> None:
    await h.signup()
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    code = h.code(EMAIL, kind="reset")
    body = {"email": EMAIL, "code": code, "newPassword": OTHER_PASSWORD}
    assert (await h.post("/api/v1/auth/password/reset", body)).status_code == 204
    again = await h.post("/api/v1/auth/password/reset", body)
    assert again.status_code == 400
    assert again.json()["code"] == "invalid_or_expired_code"
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    code2 = h.code(EMAIL, kind="reset")
    h.clock.advance(minutes=16)
    expired = await h.post(
        "/api/v1/auth/password/reset", {"email": EMAIL, "code": code2, "newPassword": PASSWORD}
    )
    assert expired.status_code == 400


async def test_reset_with_weak_password_does_not_burn_the_code(h: Harness) -> None:
    await h.signup()
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    code = h.code(EMAIL, kind="reset")
    weak = await h.post(
        "/api/v1/auth/password/reset", {"email": EMAIL, "code": code, "newPassword": "password123"}
    )
    assert weak.status_code == 422
    assert weak.json()["code"] == "password_too_common"
    ok = await h.post(
        "/api/v1/auth/password/reset", {"email": EMAIL, "code": code, "newPassword": OTHER_PASSWORD}
    )
    assert ok.status_code == 204


async def test_reset_wrong_code_limited_to_five_attempts(h: Harness) -> None:
    await h.signup()
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    real = h.code(EMAIL, kind="reset")
    bad = "000000" if real != "000000" else "000001"
    for _ in range(5):
        r = await h.post(
            "/api/v1/auth/password/reset",
            {"email": EMAIL, "code": bad, "newPassword": OTHER_PASSWORD},
        )
        assert r.status_code == 400
    locked = await h.post(
        "/api/v1/auth/password/reset", {"email": EMAIL, "code": real, "newPassword": OTHER_PASSWORD}
    )
    assert locked.status_code == 400


async def test_reset_unknown_email_is_the_generic_400(h: Harness) -> None:
    r = await h.post(
        "/api/v1/auth/password/reset",
        {"email": "ghost@example.com", "code": "123456", "newPassword": OTHER_PASSWORD},
    )
    assert r.status_code == 400
    assert r.json()["code"] == "invalid_or_expired_code"


async def test_verify_code_cannot_be_used_to_reset_password(h: Harness) -> None:
    await h.register()
    verify_code = h.code(EMAIL)
    r = await h.post(
        "/api/v1/auth/password/reset",
        {"email": EMAIL, "code": verify_code, "newPassword": OTHER_PASSWORD},
    )
    assert r.status_code == 400  # purposes are bound into the HMAC


async def test_reset_verifies_email_of_unverified_account(h: Harness) -> None:
    await h.register()
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    code = h.code(EMAIL, kind="reset")
    r = await h.post(
        "/api/v1/auth/password/reset", {"email": EMAIL, "code": code, "newPassword": OTHER_PASSWORD}
    )
    assert r.status_code == 204
    login = await h.login(password=OTHER_PASSWORD)
    assert login.json()["account"]["emailVerified"] is True


async def test_reset_gives_a_social_only_account_a_password(h: Harness) -> None:
    await h.oidc()
    await h.post("/api/v1/auth/password/forgot", {"email": "maria@example.com"})
    code = h.code("maria@example.com", kind="reset")
    r = await h.post(
        "/api/v1/auth/password/reset",
        {"email": "maria@example.com", "code": code, "newPassword": OTHER_PASSWORD},
    )
    assert r.status_code == 204
    login = await h.login("maria@example.com", OTHER_PASSWORD)
    assert login.status_code == 200
    assert login.json()["account"]["methods"]["password"] is True
    assert len(login.json()["account"]["methods"]["identities"]) == 1


async def test_forgot_disabled_account_sends_nothing(h: Harness) -> None:
    await h.signup()
    await _sql("UPDATE accounts SET status='disabled', disabled_at=now()")
    h.mail.clear()
    assert (await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})).status_code == 202
    assert h.mail == []


# ================================================================ change password
async def test_change_password_revokes_other_sessions_keeps_current(h: Harness) -> None:
    a = (await h.signup())["tokens"]
    b = (await h.login()).json()["tokens"]
    r = await h.put(
        f"{A}/password",
        {"currentPassword": PASSWORD, "newPassword": OTHER_PASSWORD},
        token=a["accessToken"],
    )
    assert r.status_code == 204
    assert (await h.get(A, token=a["accessToken"])).status_code == 200
    assert (await h.get(A, token=b["accessToken"])).status_code == 401
    assert (await h.login(password=OTHER_PASSWORD)).status_code == 200
    assert (await h.login(password=PASSWORD)).status_code == 401


async def test_change_password_wrong_current_401_policy_422_no_credential_409(h: Harness) -> None:
    a = (await h.signup())["tokens"]
    wrong = await h.put(
        f"{A}/password",
        {"currentPassword": "nope-nope-nope-1", "newPassword": OTHER_PASSWORD},
        token=a["accessToken"],
    )
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "invalid_credentials"
    weak = await h.put(
        f"{A}/password",
        {"currentPassword": PASSWORD, "newPassword": "short"},
        token=a["accessToken"],
    )
    assert weak.status_code == 422
    assert weak.json()["code"] == "password_too_short"
    mail_in_pw = await h.put(
        f"{A}/password",
        {"currentPassword": PASSWORD, "newPassword": "xx-ana@example.com-xx"},
        token=a["accessToken"],
    )
    assert mail_in_pw.json()["code"] == "password_contains_email"
    social = await h.oidc()  # social-only account
    r = await h.put(
        f"{A}/password",
        {"currentPassword": PASSWORD, "newPassword": OTHER_PASSWORD},
        token=social.json()["tokens"]["accessToken"],
    )
    assert r.status_code == 409
    assert r.json()["code"] == "no_password_credential"


async def test_change_password_is_rate_limited_per_account(h: Harness) -> None:
    a = (await h.signup())["tokens"]
    last = None
    for _ in range(11):
        last = await h.put(
            f"{A}/password",
            {"currentPassword": "nope-nope-nope-1", "newPassword": OTHER_PASSWORD},
            token=a["accessToken"],
        )
    assert last is not None
    assert last.status_code == 429


# ================================================================ age
def test_age_rules_leap_and_boundaries() -> None:
    today = date(2026, 12, 9)
    assert age_on(date(2008, 12, 9), today) == 18
    assert age_on(date(2008, 12, 10), today) == 17
    # Born 29 Feb: turns 18 on 1 Mar in a common year.
    assert age_on(date(2008, 2, 29), date(2026, 2, 28)) == 17
    assert age_on(date(2008, 2, 29), date(2026, 3, 1)) == 18
    assert age_on(date(2008, 2, 29), date(2028, 2, 29)) == 20


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("2008-12-10", "underage"),
        ("2010-01-01", "underage"),
        ("2026-12-10", "birth_date_in_future"),
        ("2099-01-01", "birth_date_in_future"),
        ("2023-02-29", "birth_date_invalid"),
        ("1999-13-01", "birth_date_invalid"),
        ("1999-1-1", "birth_date_invalid"),
        ("19990101", "birth_date_invalid"),
        ("1999/01/01", "birth_date_invalid"),
        ("hola-mundo", "birth_date_invalid"),
        ("1850-01-01", "birth_date_invalid"),
        ("０２０２-01-01", "birth_date_invalid"),
    ],
)
def test_parse_birth_date_errors(raw: str, code: str) -> None:
    with pytest.raises(AuthError) as exc:
        parse_birth_date(raw, date(2026, 12, 9))
    assert exc.value.code == code


def test_parse_birth_date_accepts_leap_and_exactly_18() -> None:
    assert parse_birth_date("2008-12-09", date(2026, 12, 9)) == date(2008, 12, 9)
    assert parse_birth_date("2000-02-29", date(2026, 12, 9)) == date(2000, 2, 29)
    assert parse_birth_date("1900-01-01", date(2026, 12, 9)) == date(1900, 1, 1)


async def test_declare_age_ok_records_adult_declaration(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    r = await h.put(
        f"{A}/age", {"birthDate": "1990-05-17", "confirmsAdult": True}, token=t["accessToken"]
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ageStatus"] == "declared"
    assert body["birthDate"] == "1990-05-17"
    assert body["requirements"] == []
    assert {c["kind"] for c in body["consents"]} >= {"adult_declaration"}


async def test_age_uses_server_utc_date_exactly_18(make_harness: Any) -> None:
    h = make_harness()
    t = (await h.signup())["tokens"]
    day = {"birthDate": "2008-12-09", "confirmsAdult": True}
    assert (await h.put(f"{A}/age", day, token=t["accessToken"])).status_code == 200


async def test_age_one_day_short_rejected_and_not_stored(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    r = await h.put(
        f"{A}/age", {"birthDate": "2008-12-10", "confirmsAdult": True}, token=t["accessToken"]
    )
    assert r.status_code == 422
    assert r.json()["code"] == "underage"
    acct = (await h.get(A, token=t["accessToken"])).json()
    assert acct["ageStatus"] == "undeclared"
    assert acct["birthDate"] is None
    # Phase 15: the under-18 declaration locks further attempts, even once old enough.
    h.clock.advance(days=1)
    fresh = (await h.login()).json()["tokens"]["accessToken"]
    again = await h.put(f"{A}/age", {"birthDate": "2008-12-10", "confirmsAdult": True}, token=fresh)
    assert again.status_code == 403
    assert again.json()["code"] == "age_declaration_locked"


async def test_age_requires_adult_confirmation(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    r = await h.put(
        f"{A}/age", {"birthDate": "1990-05-17", "confirmsAdult": False}, token=t["accessToken"]
    )
    assert r.status_code == 422
    assert r.json()["code"] == "adult_confirmation_required"


@pytest.mark.parametrize("raw", ["2099-01-01", "2023-02-29", "nonsense1", "2000-1-01"])
async def test_age_validation_over_http(h: Harness, raw: str) -> None:
    t = (await h.signup())["tokens"]
    r = await h.put(f"{A}/age", {"birthDate": raw, "confirmsAdult": True}, token=t["accessToken"])
    assert r.status_code == 422
    assert r.json()["code"] in ("birth_date_in_future", "birth_date_invalid")


async def test_birth_date_is_locked_once_declared(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    first = {"birthDate": "1990-05-17", "confirmsAdult": True}
    assert (await h.put(f"{A}/age", first, token=t["accessToken"])).status_code == 200
    again = await h.put(f"{A}/age", first, token=t["accessToken"])
    assert again.status_code == 200  # same date is idempotent
    other = await h.put(
        f"{A}/age", {"birthDate": "1985-01-01", "confirmsAdult": True}, token=t["accessToken"]
    )
    assert other.status_code == 409
    assert other.json()["code"] == "birth_date_locked"
    assert (await h.get(A, token=t["accessToken"])).json()["birthDate"] == "1990-05-17"


async def test_age_requires_auth(h: Harness) -> None:
    r = await h.put(f"{A}/age", {"birthDate": "1990-05-17", "confirmsAdult": True})
    assert r.status_code == 401


# ================================================================ consents
async def test_legal_documents_catalog(h: Harness) -> None:
    r = await h.get("/api/v1/legal/documents")
    assert r.status_code == 200
    docs = {d["kind"]: d for d in r.json()["documents"]}
    assert set(docs) == {
        "terms_of_use",
        "privacy_notice",
        "adult_declaration",
        "sensitive_profile_data",
        "marketing_emails",
    }
    assert all(d["version"] == "2026-12-dev" and d["provisional"] for d in docs.values())
    assert docs["terms_of_use"]["required"] and docs["privacy_notice"]["required"]
    assert not docs["sensitive_profile_data"]["required"]
    assert not docs["marketing_emails"]["required"]


async def test_grant_and_withdraw_optional_consent(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    grant = await h.put(
        f"{A}/consents",
        {"decisions": [{"kind": "marketing_emails", "version": "2026-12-dev", "granted": True}]},
        token=t["accessToken"],
    )
    assert grant.status_code == 200
    states = {c["kind"]: c for c in grant.json()["consents"]}
    assert states["marketing_emails"]["status"] == "accepted"
    assert states["marketing_emails"]["required"] is False
    withdraw = await h.put(
        f"{A}/consents",
        {"decisions": [{"kind": "marketing_emails", "version": "2026-12-dev", "granted": False}]},
        token=t["accessToken"],
    )
    assert {c["kind"]: c for c in withdraw.json()["consents"]}["marketing_emails"][
        "status"
    ] == "withdrawn"
    history = await _sql(
        "SELECT status FROM consent_records WHERE kind='marketing_emails' ORDER BY id"
    )
    assert history == [("accepted",), ("withdrawn",)]  # append-only


async def test_cannot_withdraw_required_documents(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    for kind in ("terms_of_use", "privacy_notice"):
        r = await h.put(
            f"{A}/consents",
            {"decisions": [{"kind": kind, "version": "2026-12-dev", "granted": False}]},
            token=t["accessToken"],
        )
        assert r.status_code == 409
        assert r.json()["code"] == "consent_required_for_service"


async def test_consent_version_must_be_current_and_request_is_atomic(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    r = await h.put(
        f"{A}/consents",
        {
            "decisions": [
                {"kind": "marketing_emails", "version": "2026-12-dev", "granted": True},
                {"kind": "sensitive_profile_data", "version": "1999-01", "granted": True},
            ]
        },
        token=t["accessToken"],
    )
    assert r.status_code == 422
    assert r.json()["code"] == "document_version_outdated"
    assert (await _sql("SELECT count(*) FROM consent_records WHERE kind='marketing_emails'"))[0][
        0
    ] == 0


async def test_adult_declaration_cannot_be_accepted_without_age(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    r = await h.put(
        f"{A}/consents",
        {"decisions": [{"kind": "adult_declaration", "version": "2026-12-dev", "granted": True}]},
        token=t["accessToken"],
    )
    assert r.status_code == 422


async def test_new_document_version_creates_accept_documents_requirement(h: Harness) -> None:
    t = (await h.ready_user())["tokens"]
    # Simulate a newer legal text: stored consents are now for an older version.
    await _sql("UPDATE consent_records SET version='2026-06' WHERE kind='privacy_notice'")
    acct = (await h.get(A, token=t["accessToken"])).json()
    assert acct["requirements"] == ["accept_documents"]
    state = {c["kind"]: c for c in acct["consents"]}["privacy_notice"]
    assert state["current"] is False
    ok = await h.put(
        f"{A}/consents",
        {"decisions": [{"kind": "privacy_notice", "version": "2026-12-dev", "granted": True}]},
        token=t["accessToken"],
    )
    assert ok.json()["requirements"] == []


# ================================================================ deletion
async def test_delete_account_with_password(h: Harness) -> None:
    result = await h.ready_user()
    t = result["tokens"]
    t2 = (await h.login()).json()["tokens"]
    wrong = await h.post(
        f"{A}/deletion",
        {"password": "nope-nope-nope-1", "confirm": "DELETE"},
        token=t["accessToken"],
    )
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "invalid_credentials"
    missing = await h.post(f"{A}/deletion", {"confirm": "DELETE"}, token=t["accessToken"])
    assert missing.status_code == 401
    h.mail.clear()
    r = await h.post(
        f"{A}/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=t["accessToken"]
    )
    assert r.status_code == 202
    body = r.json()
    assert (body["status"], body["storageCleanupPending"]) == ("deleted", False)
    assert len(body["receiptToken"]) >= 40
    # Sessions are gone, sign-in is impossible.
    for token in (t["accessToken"], t2["accessToken"]):
        assert (await h.get(A, token=token)).status_code == 401
    assert (
        await h.post("/api/v1/auth/refresh", {"refreshToken": t["refreshToken"]})
    ).status_code == 401
    assert (await h.login()).status_code == 401
    assert any("eliminado" in m.subject for m in h.mails_to(EMAIL))


async def test_deletion_requires_literal_confirmation(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    for body in (
        {"password": PASSWORD},
        {"password": PASSWORD, "confirm": "delete"},
        {"password": PASSWORD, "confirm": "yes"},
    ):
        r = await h.post(f"{A}/deletion", body, token=t["accessToken"])
        assert r.status_code == 422


async def test_deletion_leaves_a_tombstone_without_personal_data(h: Harness) -> None:
    result = await h.ready_user()
    account_id = result["account"]["id"]
    t = result["tokens"]
    await h.post("/api/v1/auth/oidc/nonce")
    await h.put(
        f"{A}/consents",
        {"decisions": [{"kind": "marketing_emails", "version": "2026-12-dev", "granted": True}]},
        token=t["accessToken"],
    )
    await h.post("/api/v1/auth/password/forgot", {"email": EMAIL})
    r = await h.post(
        f"{A}/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=t["accessToken"]
    )
    assert r.status_code == 202
    row = (
        await _sql(
            f"SELECT email, birth_date, status, deleted_at IS NOT NULL, email_verified_at FROM accounts WHERE id='{account_id}'"
        )
    )[0]
    assert row == (None, None, "deleted", True, None)
    assert (
        await _sql(f"SELECT count(*) FROM password_credentials WHERE account_id='{account_id}'")
    )[0][0] == 0
    assert (await _sql(f"SELECT count(*) FROM email_challenges WHERE account_id='{account_id}'"))[
        0
    ][0] == 0
    assert (await _sql(f"SELECT count(*) FROM auth_identities WHERE account_id='{account_id}'"))[0][
        0
    ] == 0
    assert (await _sql("SELECT count(*) FROM auth_refresh_tokens"))[0][0] == 0
    # Consents (proof of compliance, no personal data) and events remain.
    assert (await _sql(f"SELECT count(*) FROM consent_records WHERE account_id='{account_id}'"))[0][
        0
    ] >= 4
    events = {
        e[0]
        for e in await _sql(
            f"SELECT event_type FROM security_events WHERE account_id='{account_id}'"
        )
    }
    assert "account_deleted" in events


async def test_deletion_social_only_needs_recent_sign_in(h: Harness) -> None:
    r = await h.oidc()
    t = r.json()["tokens"]
    h.clock.advance(minutes=11)
    old = await h.post(
        f"{A}/deletion",
        {"confirm": "DELETE"},
        token=(await h.post("/api/v1/auth/refresh", {"refreshToken": t["refreshToken"]})).json()[
            "tokens"
        ]["accessToken"],
    )
    assert old.status_code == 403
    assert old.json()["code"] == "reauthentication_required"
    fresh = (await h.oidc(sub="g-123")).json()["tokens"]["accessToken"]
    done = await h.post(f"{A}/deletion", {"confirm": "DELETE"}, token=fresh)
    assert done.status_code == 202


async def test_deletion_is_rate_limited_per_account(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    last = None
    for _ in range(6):
        last = await h.post(
            f"{A}/deletion",
            {"password": "nope-nope-nope-1", "confirm": "DELETE"},
            token=t["accessToken"],
        )
    assert last is not None
    assert last.status_code == 429
