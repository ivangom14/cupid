"""Phase 15: public web account deletion, receipts and their status (Google Play requirement)."""

import logging
import re
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import text

from cupid_api.modules.identity import maintenance
from tests.identity.conftest import (
    PASSWORD,
    PHONE_E164,
    PHONE_NATIONAL,
    Harness,
    HarnessFactory,
)

W = "/api/v1/account-deletion"
EMAIL = "ana@example.com"


async def scalar(h: Harness, sql: str, **params: Any) -> Any:
    async with h.app.state.sessionmaker() as s:
        return (await s.execute(text(sql), params)).scalar_one()


async def run_sql(h: Harness, sql: str, **params: Any) -> None:
    async with h.app.state.sessionmaker() as s:
        await s.execute(text(sql), params)
        await s.commit()


def deletion_code(h: Harness, email: str = EMAIL) -> str:
    for message in reversed(h.mails_to(email)):
        if message.kind == "account_deletion_code":
            found = re.search(r"\b(\d{6})\b", message.body)
            assert found
            return found.group(1)
    raise AssertionError("no deletion code")


def sent_codes(h: Harness) -> int:
    return sum(m.kind == "account_deletion_code" for m in h.mail)


async def request_code(h: Harness, email: str = EMAIL) -> Any:
    return await h.post(f"{W}/requests", {"email": email})


async def confirm(h: Harness, code: str, email: str = EMAIL) -> Any:
    return await h.post(f"{W}/confirm", {"email": email, "code": code, "confirm": True})


async def test_email_flow_deletes_and_gives_a_receipt(
    h: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    result = await h.ready_user(EMAIL)
    token = result["tokens"]["accessToken"]
    r = await request_code(h, " ANA@example.com ")
    assert r.status_code == 202 and r.json() == {"status": "accepted"}
    code = deletion_code(h)
    wrong = "000000" if code != "000000" else "111111"
    bad = await confirm(h, wrong)
    assert (bad.status_code, bad.json()["code"]) == (400, "invalid_code")
    done = await confirm(h, code)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "completed"
    receipt = done.json()["receiptToken"]
    # Deleted accounts no longer authenticate.
    assert (await h.get("/api/v1/account", token=token)).status_code == 401
    assert (await h.login(EMAIL)).status_code == 401
    again = await confirm(h, code)
    assert (again.status_code, again.json()["code"]) == (400, "invalid_code")
    status = await h.post(f"{W}/status", {"receiptToken": receipt})
    assert status.status_code == 200 and status.json()["status"] == "completed"
    assert status.json()["deletedAt"]
    assert (await h.post(f"{W}/status", {"receiptToken": "x" * 43})).status_code == 404
    row = await scalar(
        h, "SELECT channel || octet_length(token_hash) FROM account_deletion_receipts"
    )
    assert row == "web32"
    assert any(m.kind == "account_deleted" for m in h.mails_to(EMAIL))
    assert receipt not in caplog.text and code not in caplog.text and EMAIL not in caplog.text


async def test_no_enumeration_and_wrong_codes_look_the_same(h: Harness) -> None:
    await h.signup(EMAIL)
    await h.register("unverified@example.com")
    known = await request_code(h)
    unknown = await request_code(h, "nobody@example.com")
    unverified = await request_code(h, "unverified@example.com")
    invalid = await request_code(h, "not-an-email")
    answers = {(r.status_code, r.content) for r in (known, unknown, unverified, invalid)}
    assert len(answers) == 1
    assert sent_codes(h) == 1
    a = await confirm(h, "123456", "nobody@example.com")
    b = await confirm(h, "000000" if deletion_code(h) != "000000" else "111111")
    for r in (a, b):
        assert (r.status_code, r.json()["code"]) == (400, "invalid_code")
    assert a.json()["detail"] == b.json()["detail"]
    missing = await h.post(f"{W}/confirm", {"email": EMAIL, "code": deletion_code(h)})
    assert missing.status_code == 422
    assert (await h.post(f"{W}/requests", {})).status_code == 422
    both = {"email": EMAIL, "phone": PHONE_NATIONAL}
    assert (await h.post(f"{W}/requests", both)).status_code == 422


async def test_expired_code_and_attempt_budget(h: Harness) -> None:
    await h.signup(EMAIL)
    await request_code(h)
    code = deletion_code(h)
    h.clock.advance(minutes=h.app.state.settings.verification_code_ttl_minutes + 1)
    assert (await confirm(h, code)).json()["code"] == "invalid_code"
    h.clock.advance(minutes=30)
    await request_code(h)
    code = deletion_code(h)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(h.app.state.settings.code_max_attempts):
        await confirm(h, wrong)
    assert (await confirm(h, code)).json()["code"] == "invalid_code"


async def test_rate_limits_apply_to_known_and_unknown_alike(h: Harness) -> None:
    await h.signup(EMAIL)
    for email in (EMAIL, "nobody@example.com"):
        codes = [(await request_code(h, email)).status_code for _ in range(4)]
        assert codes == [202, 202, 202, 429]
    assert sent_codes(h) == 1  # the persistent cooldown is silent
    for minutes in (2, 2, 2, 2, 2, 2):
        h.clock.advance(hours=1, minutes=minutes)
        assert (await request_code(h)).status_code == 202
    assert sent_codes(h) == 5  # daily cap per account, silently


async def test_phone_flow_and_it_never_changes_the_sign_in_answers(h: Harness) -> None:
    result = await h.phone_signup()
    token = result["tokens"]["accessToken"]
    h.clock.advance(hours=2)
    before = len(h.sms)
    unknown = await h.post(f"{W}/requests", {"phone": "623 456 789", "region": "ES"})
    known = await h.post(f"{W}/requests", {"phone": PHONE_NATIONAL, "region": "ES"})
    assert (unknown.status_code, unknown.content) == (known.status_code, known.content)
    assert known.status_code == 202 and len(h.sms) == before + 1
    code = h.sms_code()
    # A deletion code sent does not make the sign-in endpoint answer differently (no oracle).
    assert (await h.phone_code()).status_code == 202
    h.clock.advance(seconds=1)
    bad = await h.post(
        f"{W}/confirm",
        {"phone": "623 456 789", "region": "ES", "code": code, "confirm": True},
    )
    assert bad.json()["code"] == "invalid_code"
    done = await h.post(f"{W}/confirm", {"phone": PHONE_E164, "code": code, "confirm": True})
    assert done.status_code == 200, done.text
    assert (await h.get("/api/v1/account", token=token)).status_code == 401
    assert await scalar(h, "SELECT status FROM accounts") == "deleted"
    again = await h.post(f"{W}/confirm", {"phone": PHONE_E164, "code": code, "confirm": True})
    assert again.json()["code"] == "invalid_code"


async def test_disabled_accounts_can_delete_on_the_web(h: Harness) -> None:
    result = await h.signup(EMAIL)
    async with h.app.state.sessionmaker() as s:
        await maintenance.disable_account(
            s, __import__("uuid").UUID(result["account"]["id"]), h.clock.now()
        )
    assert (await request_code(h)).status_code == 202
    assert (await confirm(h, deletion_code(h))).status_code == 200
    assert await scalar(h, "SELECT status FROM accounts") == "deleted"


async def test_test_accounts_never_receive_codes(h: Harness) -> None:
    await h.signup(EMAIL)
    await run_sql(
        h,
        "UPDATE accounts SET email = 'anafull@example.com', is_test_account = true",
    )
    assert (await request_code(h, "anafull@example.com")).status_code == 202
    assert sent_codes(h) == 0
    assert (
        await scalar(h, "SELECT count(*) FROM email_challenges WHERE purpose='delete_account'") == 0
    )


async def test_app_deletion_returns_a_receipt_and_receipts_expire(
    make_harness: HarnessFactory,
) -> None:
    h = make_harness()
    result = await h.signup(EMAIL)
    r = await h.post(
        "/api/v1/account/deletion",
        {"password": PASSWORD, "confirm": "DELETE"},
        token=result["tokens"]["accessToken"],
    )
    assert r.status_code == 202
    receipt = r.json()["receiptToken"]
    status = await h.post(f"{W}/status", {"receiptToken": receipt})
    assert status.json()["status"] == "completed"
    assert await scalar(h, "SELECT channel FROM account_deletion_receipts") == "app"
    h.clock.advance(days=31)
    assert (await h.post(f"{W}/status", {"receiptToken": receipt})).status_code == 404
    async with h.app.state.sessionmaker() as s:
        counts = await maintenance.purge(s, h.clock.now() + timedelta(seconds=1))
    assert counts["deletion_receipts"] == 1
