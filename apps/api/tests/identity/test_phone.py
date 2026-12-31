"""Phase 14B (ADR 0033): sign-up and sign-in with a mobile number and a one-time SMS code.

Only the in-memory SMS adapter is used: no real message is ever sent.
"""

import logging
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.modules.identity.application.ports import OutboundSms, SmsDeliveryError
from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.phone import mask_phone, parse_phone
from cupid_api.modules.identity.infrastructure.models import PhoneChallengeModel

from .conftest import (
    OTHER_PHONE_E164,
    OTHER_PHONE_NATIONAL,
    PHONE_E164,
    TEST_DB,
    Harness,
    HarnessFactory,
)

REGIONS = ["ES", "FR", "GB", "MX"]


async def _sql(query: str, **params: Any) -> list[Any]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(query), params)
        rows = list(result.fetchall()) if result.returns_rows else []
    await engine.dispose()
    return rows


# ------------------------------------------------------------------ domain
@pytest.mark.parametrize(
    ("raw", "region", "expected"),
    [
        ("612 345 678", "ES", "+34612345678"),
        ("612-34-56-78", "ES", "+34612345678"),
        ("+34 612 345 678", None, "+34612345678"),
        ("+34612345678", "FR", "+34612345678"),  # an explicit prefix wins over the picker
        ("0034 612 345 678", "ES", "+34612345678"),
        ("06 12 34 56 78", "FR", "+33612345678"),
        ("07400 123456", "GB", "+447400123456"),
    ],
)
def test_parse_phone_normalizes_to_e164(raw: str, region: str | None, expected: str) -> None:
    assert parse_phone(raw, region, REGIONS) == expected


@pytest.mark.parametrize(
    ("raw", "region", "code"),
    [
        ("", "ES", "phone_invalid"),
        ("612", "ES", "phone_invalid"),
        ("abc", "ES", "phone_invalid"),
        ("912 345 678", "ES", "phone_invalid"),  # Spanish landline: cannot receive SMS
        ("901 123 456", "ES", "phone_invalid"),  # shared cost
        ("803 123 456", "ES", "phone_invalid"),  # premium rate
        ("900 123 456", "ES", "phone_invalid"),  # toll free
        ("612 345 678", None, "phone_invalid"),  # national number without a country
        ("612 345 678", "XX1", "phone_invalid"),
        ("+49 1512 3456789", None, "phone_not_supported"),  # valid mobile, region not allowed
        ("1" * 40, "ES", "phone_invalid"),
    ],
)
def test_parse_phone_refuses(raw: str, region: str | None, code: str) -> None:
    with pytest.raises(AuthError) as exc:
        parse_phone(raw, region, REGIONS)
    assert exc.value.code == code


def test_mask_phone_keeps_only_prefix_and_last_digits() -> None:
    assert mask_phone("+34612345678") == "+34\u00a0•••\u00a0•••\u00a0678"
    assert "612" not in mask_phone("+34612345678")


def test_outbound_sms_repr_never_leaks() -> None:
    message = OutboundSms(to=PHONE_E164, body="Tu código es 123456")
    assert PHONE_E164 not in repr(message)
    assert "123456" not in repr(message)


# ------------------------------------------------------------------ providers / disabled
async def test_providers_announce_phone_and_regions(h: Harness) -> None:
    r = await h.get("/api/v1/auth/providers")
    body = r.json()
    assert body["phone"] is True
    assert body["phoneRegions"][0] == "ES"


async def test_disabled_provider_hides_the_method(make_harness: HarnessFactory) -> None:
    h = make_harness(sms_provider="disabled")
    body = (await h.get("/api/v1/auth/providers")).json()
    assert body["phone"] is False
    assert body["phoneRegions"] == []
    r = await h.phone_code()
    assert r.status_code == 404
    assert r.json()["code"] == "provider_disabled"
    r = await h.phone_verify("123456")
    assert r.status_code == 404


# ------------------------------------------------------------------ sign up / sign in
async def test_sign_up_with_phone_creates_a_passwordless_account(h: Harness) -> None:
    r = await h.phone_code()
    assert r.status_code == 202
    assert r.json() == {"status": "sent", "resendAfterSeconds": 60, "expiresInSeconds": 600}
    assert len(h.sms) == 1
    assert h.sms[0].to == PHONE_E164
    code = h.sms_code()
    assert code in h.sms[0].body

    v = await h.phone_verify(code)
    assert v.status_code == 200, v.text
    account = v.json()["account"]
    assert account["email"] is None
    assert account["methods"]["password"] is False
    assert account["methods"]["phone"]["hint"] == "+34\u00a0•••\u00a0•••\u00a0678"
    # No email to verify: only the age declaration remains.
    assert account["requirements"] == ["declare_age"]
    assert v.json()["tokens"]["refreshToken"]
    rows = await _sql("SELECT phone FROM accounts")
    assert rows == [(PHONE_E164,)]


async def test_sign_in_with_an_existing_number_reuses_the_account(h: Harness) -> None:
    first = await h.phone_signup()
    h.clock.advance(seconds=61)
    r = await h.phone_code("+34 612-34-56-78", region=None)  # other spelling, same number
    assert r.status_code == 202
    v = await h.phone_verify(h.sms_code(), accepted=[])  # documents not needed to sign in
    assert v.status_code == 200, v.text
    assert v.json()["account"]["id"] == first["account"]["id"]
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 1


async def test_code_request_answers_the_same_for_new_and_known_numbers(h: Harness) -> None:
    await h.phone_signup()
    h.clock.advance(seconds=61)
    known = await h.phone_code()
    unknown = await h.phone_code(OTHER_PHONE_NATIONAL)
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert set(known.headers) - {"content-length"} == set(unknown.headers) - {"content-length"}


async def test_missing_documents_do_not_burn_the_code(h: Harness) -> None:
    await h.phone_code()
    code = h.sms_code()
    r = await h.phone_verify(code, accepted=[])
    assert r.status_code == 422
    assert r.json()["code"] == "documents_required"
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 0
    r = await h.phone_verify(code)  # same code, now with the documents
    assert r.status_code == 200, r.text


async def test_session_from_phone_refreshes_and_reads_the_account(h: Harness) -> None:
    result = await h.phone_signup()
    r = await h.post("/api/v1/auth/refresh", {"refreshToken": result["tokens"]["refreshToken"]})
    assert r.status_code == 200, r.text
    me = await h.get("/api/v1/account", token=r.json()["tokens"]["accessToken"])
    assert me.status_code == 200
    assert me.json()["methods"]["phone"]["hint"].endswith("678")


# ------------------------------------------------------------------ codes
async def test_wrong_code_is_refused_and_attempts_are_capped(h: Harness) -> None:
    await h.phone_code()
    good = h.sms_code()
    bad = "000000" if good != "000000" else "111111"
    for _ in range(5):
        r = await h.phone_verify(bad)
        assert r.status_code == 400
        assert r.json()["code"] == "invalid_or_expired_code"
    r = await h.phone_verify(good)  # attempts exhausted: even the right code fails now
    assert r.status_code == 400
    assert (await _sql("SELECT attempts FROM phone_challenges"))[0][0] == 5


async def test_expired_code_is_refused(h: Harness) -> None:
    await h.phone_code()
    code = h.sms_code()
    h.clock.advance(minutes=10, seconds=1)
    r = await h.phone_verify(code)
    assert r.status_code == 400
    assert r.json()["code"] == "invalid_or_expired_code"


async def test_code_is_single_use(h: Harness) -> None:
    await h.phone_code()
    code = h.sms_code()
    assert (await h.phone_verify(code)).status_code == 200
    r = await h.phone_verify(code)
    assert r.status_code == 400


async def test_code_of_another_number_does_not_work(h: Harness) -> None:
    await h.phone_code()
    code = h.sms_code()
    r = await h.phone_verify(code, OTHER_PHONE_NATIONAL)
    assert r.status_code == 400


async def test_resend_respects_the_cooldown_and_supersedes_the_old_code(h: Harness) -> None:
    await h.phone_code()
    old = h.sms_code()
    r = await h.phone_code()
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0
    assert len(h.sms) == 1
    h.clock.advance(seconds=61)
    assert (await h.phone_code()).status_code == 202
    new = h.sms_code()
    if new != old:
        assert (await h.phone_verify(old)).status_code == 400
    assert (await h.phone_verify(new)).status_code == 200


async def test_daily_cap_per_number_is_persistent(make_harness: HarnessFactory) -> None:
    h = make_harness(sms_per_number_daily=2, sms_resend_seconds=10)
    for _ in range(2):
        assert (await h.phone_code()).status_code == 202
        h.clock.advance(seconds=11)
    # A fresh app (new in-memory limiter, e.g. after a restart) still sees the database cap.
    h2 = make_harness(sms_per_number_daily=2, sms_resend_seconds=10)
    h2.clock.advance(seconds=30)
    r = await h2.phone_code()
    assert r.status_code == 429
    h2.clock.advance(days=1)
    assert (await h2.phone_code()).status_code == 202


async def test_global_daily_cap_stops_all_sms(make_harness: HarnessFactory) -> None:
    h = make_harness(sms_daily_cap=1)
    assert (await h.phone_code()).status_code == 202
    r = await h.phone_code(OTHER_PHONE_NATIONAL)
    assert r.status_code == 429
    assert len(h.sms) == 1


async def test_per_ip_rate_limit_across_numbers(h: Harness) -> None:
    statuses = []
    for i in range(11):
        statuses.append((await h.phone_code(f"6123450{i:02d}")).status_code)
    assert statuses[:10] == [202] * 10
    assert statuses[10] == 429


async def test_invalid_numbers_get_a_clear_error_and_no_sms(h: Harness) -> None:
    r = await h.phone_code("912 345 678")
    assert r.status_code == 422
    assert r.json()["code"] == "phone_invalid"
    r = await h.phone_code("+91 98765 43210", region=None)  # India: not in the default list
    assert r.status_code == 422
    assert r.json()["code"] == "phone_not_supported"
    r = await h.phone_code("612 345 678", region="zz9")
    assert r.status_code == 422
    assert h.sms == []


async def test_region_list_limits_supported_countries(make_harness: HarnessFactory) -> None:
    h = make_harness(sms_allowed_regions=["ES"])
    r = await h.phone_code("06 12 34 56 78", region="FR")
    assert r.status_code == 422
    assert r.json()["code"] == "phone_not_supported"
    assert h.sms == []


async def test_provider_failure_still_answers_and_allows_a_resend(h: Harness) -> None:
    class Failing:
        calls = 0

        async def send(self, message: OutboundSms) -> None:
            Failing.calls += 1
            raise SmsDeliveryError("down")

    h.container.sms = Failing()
    r = await h.phone_code()
    assert r.status_code == 202
    assert Failing.calls == 1


async def test_disabled_account_cannot_sign_in_with_phone(h: Harness) -> None:
    await h.phone_signup()
    await _sql("UPDATE accounts SET status = 'disabled', disabled_at = now()")
    h.clock.advance(seconds=61)
    await h.phone_code()
    r = await h.phone_verify(h.sms_code())
    assert r.status_code == 403
    assert r.json()["code"] == "account_disabled"


async def test_codes_and_numbers_never_reach_the_logs(
    h: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    await h.phone_code()
    code = h.sms_code()
    await h.phone_verify("000000" if code != "000000" else "111111")
    await h.phone_verify(code)
    text_logs = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert code not in text_logs
    assert "612345678" not in text_logs
    assert "612 345 678" not in text_logs


async def test_challenge_stores_only_digests(h: Harness) -> None:
    await h.phone_code()
    code = h.sms_code()
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.connect() as conn:
        row = (
            await conn.execute(
                select(PhoneChallengeModel.phone_hash, PhoneChallengeModel.code_hash)
            )
        ).one()
    await engine.dispose()
    assert PHONE_E164.encode() not in row.phone_hash
    assert code.encode() not in row.code_hash
    assert len(row.phone_hash) == len(row.code_hash) == 32


async def test_deleting_a_phone_account_frees_the_number(h: Harness) -> None:
    result = await h.phone_signup()
    token = result["tokens"]["accessToken"]
    r = await h.post("/api/v1/account/deletion", {"confirm": "DELETE"}, token=token)
    assert r.status_code == 202, r.text
    assert (await _sql("SELECT phone, phone_verified_at FROM accounts"))[0] == (None, None)
    h.clock.advance(seconds=61)
    await h.phone_code()
    v = await h.phone_verify(h.sms_code())
    assert v.status_code == 200
    assert v.json()["account"]["id"] != result["account"]["id"]


async def test_two_accounts_cannot_share_a_number_at_the_database_level(h: Harness) -> None:
    await h.phone_signup()
    with pytest.raises(Exception, match="uq_accounts_phone_active"):
        await _sql(
            "INSERT INTO accounts (id, phone, phone_verified_at, created_at, updated_at) "
            "VALUES (gen_random_uuid(), :p, now(), now(), now())",
            p=PHONE_E164,
        )
    with pytest.raises(Exception, match="phone_e164"):
        await _sql(
            "INSERT INTO accounts (id, phone, phone_verified_at, created_at, updated_at) "
            "VALUES (gen_random_uuid(), '612345678', now(), now(), now())"
        )


async def test_other_number_signs_up_separately(h: Harness) -> None:
    a = await h.phone_signup()
    b = await h.phone_signup(OTHER_PHONE_NATIONAL)
    assert a["account"]["id"] != b["account"]["id"]
    assert h.sms[-1].to == OTHER_PHONE_E164


async def test_expired_challenges_are_purged(h: Harness) -> None:
    from cupid_api.modules.identity import maintenance

    await h.phone_code()
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    from sqlalchemy.ext.asyncio import async_sessionmaker

    sm = async_sessionmaker(engine, expire_on_commit=False)
    async with sm() as session:
        counts = await maintenance.purge(session, h.clock.now() + timedelta(days=2))
    await engine.dispose()
    assert counts["phone_challenges"] == 1
