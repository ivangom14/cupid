"""Phase 14B (ADR 0033): one account, several sign-in methods. Linking is explicit, proven and
never merges accounts; the last usable method can never be removed."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.modules.identity import maintenance

from .conftest import (
    OTHER_PASSWORD,
    OTHER_PHONE_E164,
    OTHER_PHONE_NATIONAL,
    PASSWORD,
    PHONE_E164,
    PHONE_NATIONAL,
    TEST_DB,
    Harness,
)

A = "/api/v1/account"


async def _sql(query: str, **params: Any) -> list[Any]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(query), params)
        rows = list(result.fetchall()) if result.returns_rows else []
    await engine.dispose()
    return rows


def _token(result: dict[str, Any]) -> str:
    return str(result["tokens"]["accessToken"])


async def _link_phone(
    h: Harness, token: str, phone: str = PHONE_NATIONAL, e164: str = PHONE_E164
) -> Any:
    r = await h.post(f"{A}/phone/code", {"phone": phone, "region": "ES"}, token=token)
    assert r.status_code == 202, r.text
    return await h.put(
        f"{A}/phone", {"phone": phone, "region": "ES", "code": h.sms_code(e164)}, token=token
    )


async def _add_email(h: Harness, token: str, email: str, password: str | None = PASSWORD) -> Any:
    r = await h.post(f"{A}/email/code", {"email": email}, token=token)
    assert r.status_code == 202, r.text
    body: dict[str, Any] = {"email": email, "code": h.code(email)}
    if password is not None:
        body["password"] = password
    return await h.put(f"{A}/email", body, token=token)


# ------------------------------------------------------------------ link a phone
async def test_email_account_links_a_phone_and_signs_in_with_it(h: Harness) -> None:
    result = await h.signup()
    r = await _link_phone(h, _token(result))
    assert r.status_code == 200, r.text
    assert r.json()["methods"]["phone"]["hint"] == "+34\u00a0•••\u00a0•••\u00a0678"
    assert r.json()["methods"]["password"] is True

    h.clock.advance(seconds=61)
    await h.phone_code()
    v = await h.phone_verify(h.sms_code(), accepted=[])
    assert v.status_code == 200, v.text
    assert v.json()["account"]["id"] == result["account"]["id"]
    assert (await h.login()).status_code == 200  # email + password still works


async def test_number_of_another_account_is_refused_without_merging(h: Harness) -> None:
    owner = await h.phone_signup()
    other = await h.signup("bea@example.com")
    h.clock.advance(seconds=61)
    # The code is sent anyway (refusing before the proof would reveal the number is taken).
    r = await _link_phone(h, _token(other))
    assert r.status_code == 409
    assert r.json()["code"] == "phone_in_use"
    rows = await _sql("SELECT id::text, phone FROM accounts ORDER BY created_at")
    assert rows == [(owner["account"]["id"], PHONE_E164), (other["account"]["id"], None)]
    # The proven code is burnt: it cannot be replayed.
    assert (await _sql("SELECT count(*) FROM phone_challenges WHERE consumed_at IS NULL"))[0][
        0
    ] == 0


async def test_link_with_a_wrong_code_or_another_number_fails(h: Harness) -> None:
    token = _token(await h.signup())
    await h.post(f"{A}/phone/code", {"phone": PHONE_NATIONAL, "region": "ES"}, token=token)
    code = h.sms_code()
    r = await h.put(
        f"{A}/phone", {"phone": OTHER_PHONE_NATIONAL, "region": "ES", "code": code}, token=token
    )
    assert r.status_code == 400
    r = await h.put(
        f"{A}/phone",
        {
            "phone": PHONE_NATIONAL,
            "region": "ES",
            "code": "000000" if code != "000000" else "111111",
        },
        token=token,
    )
    assert r.status_code == 400
    assert (await _sql("SELECT attempts FROM phone_challenges"))[0][0] == 2
    r = await h.put(
        f"{A}/phone", {"phone": PHONE_NATIONAL, "region": "ES", "code": code}, token=token
    )
    assert r.status_code == 200


async def test_changing_the_number_frees_the_old_one(h: Harness) -> None:
    result = await h.phone_signup()
    token = _token(result)
    h.clock.advance(seconds=61)
    r = await _link_phone(h, token, OTHER_PHONE_NATIONAL, OTHER_PHONE_E164)
    assert r.status_code == 200, r.text
    assert r.json()["methods"]["phone"]["hint"].endswith("789")
    h.clock.advance(seconds=61)
    fresh = await h.phone_signup()  # the old number now belongs to nobody
    assert fresh["account"]["id"] != result["account"]["id"]


async def test_test_accounts_never_receive_sms(h: Harness) -> None:
    result = await h.signup()
    await _sql("UPDATE accounts SET is_test_account = true, email = 'anafull@example.com'")
    r = await h.post(
        f"{A}/phone/code", {"phone": PHONE_NATIONAL, "region": "ES"}, token=_token(result)
    )
    assert r.status_code == 202
    assert h.sms == []


# ------------------------------------------------------------------ unlink / last method
async def test_unlink_phone_keeps_email_and_password(h: Harness) -> None:
    token = _token(await h.signup())
    await _link_phone(h, token)
    r = await h.delete(f"{A}/phone", token=token)
    assert r.status_code == 200
    assert r.json()["methods"]["phone"] is None
    assert (await _sql("SELECT phone FROM accounts"))[0][0] is None


async def test_phone_only_account_cannot_remove_its_only_method(h: Harness) -> None:
    token = _token(await h.phone_signup())
    r = await h.delete(f"{A}/phone", token=token)
    assert r.status_code == 409
    assert r.json()["code"] == "last_sign_in_method"
    r = await h.delete(f"{A}/identities/google", token=token)
    assert r.status_code == 404


async def test_google_account_with_a_phone_can_unlink_google(h: Harness) -> None:
    r = await h.oidc(sub="g-1", email="maria@example.com")
    assert r.status_code == 200, r.text
    token = _token(r.json())
    assert (await h.delete(f"{A}/identities/google", token=token)).status_code == 409
    assert (await _link_phone(h, token)).status_code == 200
    r = await h.delete(f"{A}/identities/google", token=token)
    assert r.status_code == 200, r.text
    assert r.json()["methods"]["identities"] == []
    assert (await h.delete(f"{A}/phone", token=token)).status_code == 409


async def test_phone_account_links_google_and_signs_in_with_either(h: Harness) -> None:
    result = await h.phone_signup()
    token = _token(result)
    nonce = await h.nonce()
    id_token = h.id_token(sub="g-77", email="lucia@example.com", nonce=nonce)
    r = await h.post(f"{A}/identities/google", {"idToken": id_token, "nonce": nonce}, token=token)
    assert r.status_code == 200, r.text
    r = await h.oidc(sub="g-77", email="lucia@example.com", accepted=[])
    assert r.status_code == 200
    assert r.json()["account"]["id"] == result["account"]["id"]


# ------------------------------------------------------------------ add email + password
async def test_phone_account_adds_email_and_password(h: Harness) -> None:
    result = await h.phone_signup()
    token = _token(result)
    r = await _add_email(h, token, "carla@example.com")
    assert r.status_code == 200, r.text
    account = r.json()
    assert account["email"] == "carla@example.com"
    assert account["emailVerified"] is True
    assert account["methods"]["password"] is True
    login = await h.login("carla@example.com")
    assert login.status_code == 200
    assert login.json()["account"]["id"] == result["account"]["id"]
    # Now the phone is no longer the only method.
    assert (await h.delete(f"{A}/phone", token=token)).status_code == 200


async def test_adding_email_without_a_password_keeps_the_code(h: Harness) -> None:
    token = _token(await h.phone_signup())
    r = await _add_email(h, token, "carla@example.com", password=None)
    assert r.status_code == 422
    assert r.json()["code"] == "password_required"
    r = await h.put(
        f"{A}/email",
        {"email": "carla@example.com", "code": h.code("carla@example.com"), "password": "x"},
        token=token,
    )
    assert r.status_code == 422  # weak password: still not burnt
    r = await h.put(
        f"{A}/email",
        {
            "email": "carla@example.com",
            "code": h.code("carla@example.com"),
            "password": PASSWORD,
        },
        token=token,
    )
    assert r.status_code == 200, r.text


async def test_code_for_one_address_does_not_add_another(h: Harness) -> None:
    token = _token(await h.phone_signup())
    await h.post(f"{A}/email/code", {"email": "carla@example.com"}, token=token)
    code = h.code("carla@example.com")
    r = await h.put(
        f"{A}/email",
        {"email": "otra@example.com", "code": code, "password": PASSWORD},
        token=token,
    )
    assert r.status_code == 400


async def test_email_of_another_account_is_never_taken_over(h: Harness) -> None:
    await h.signup("carla@example.com")
    token = _token(await h.phone_signup())
    h.mail.clear()
    r = await h.post(f"{A}/email/code", {"email": "carla@example.com"}, token=token)
    assert r.status_code == 202  # same answer as for a free address
    mails = h.mails_to("carla@example.com")
    assert len(mails) == 1
    assert "verificación" not in mails[0].subject.lower()  # the owner is told, no code is sent
    r = await h.put(
        f"{A}/email",
        {"email": "carla@example.com", "code": "123456", "password": OTHER_PASSWORD},
        token=token,
    )
    assert r.status_code == 400
    assert (await h.login("carla@example.com")).status_code == 200
    rows = await _sql("SELECT email FROM accounts ORDER BY created_at")
    assert rows == [("carla@example.com",), (None,)]


async def test_account_with_verified_email_cannot_add_another(h: Harness) -> None:
    token = _token(await h.signup())
    r = await h.post(f"{A}/email/code", {"email": "otra@example.com"}, token=token)
    assert r.status_code == 409
    assert r.json()["code"] == "email_already_set"


async def test_test_account_addresses_cannot_be_added(h: Harness) -> None:
    token = _token(await h.phone_signup())
    r = await h.post(f"{A}/email/code", {"email": "nuevafull@example.com"}, token=token)
    assert r.status_code == 422
    assert r.json()["code"] == "email_reserved"


# ------------------------------------------------------------------ remove the password
async def test_password_can_be_removed_only_with_another_method(h: Harness) -> None:
    token = _token(await h.signup())
    r = await h.post(f"{A}/password/removal", {"currentPassword": PASSWORD}, token=token)
    assert r.status_code == 409
    assert r.json()["code"] == "last_sign_in_method"
    await _link_phone(h, token)
    r = await h.post(f"{A}/password/removal", {"currentPassword": "wrong-one"}, token=token)
    assert r.status_code == 401
    r = await h.post(f"{A}/password/removal", {"currentPassword": PASSWORD}, token=token)
    assert r.status_code == 200, r.text
    assert r.json()["methods"]["password"] is False
    assert (await h.login()).status_code == 401
    assert (await h.delete(f"{A}/phone", token=token)).status_code == 409


# ------------------------------------------------------------------ never delete real accounts
async def test_oidc_never_deletes_an_unverified_email_account_that_has_a_phone(
    h: Harness,
) -> None:
    result = await h.phone_signup()
    await _sql("UPDATE accounts SET email = 'maria@example.com'")  # unverified address
    r = await h.oidc(sub="g-9", email="maria@example.com")
    assert r.status_code == 409
    assert r.json()["code"] == "link_required"
    rows = await _sql("SELECT id::text, phone FROM accounts")
    assert rows == [(result["account"]["id"], PHONE_E164)]


async def test_purge_keeps_unverified_email_accounts_that_have_a_phone(h: Harness) -> None:
    await h.phone_signup()
    await _sql("UPDATE accounts SET email = 'maria@example.com'")
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        from datetime import timedelta

        counts = await maintenance.purge(session, h.clock.now() + timedelta(days=30))
    await engine.dispose()
    assert counts["unverified_accounts"] == 0
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 1


# ------------------------------------------------------------------ first password (social)
async def test_google_account_creates_a_first_password_after_a_recent_sign_in(
    h: Harness,
) -> None:
    r = await h.oidc(sub="g-5", email="maria@example.com")
    token = _token(r.json())
    r = await h.post(f"{A}/password/setup", {"newPassword": "x"}, token=token)
    assert r.status_code == 422  # password policy
    r = await h.post(f"{A}/password/setup", {"newPassword": PASSWORD}, token=token)
    assert r.status_code == 200, r.text
    assert r.json()["methods"]["password"] is True
    assert (await h.login("maria@example.com")).status_code == 200
    r = await h.post(f"{A}/password/setup", {"newPassword": PASSWORD}, token=token)
    assert r.status_code == 409


async def test_first_password_needs_a_recent_sign_in_and_a_verified_email(h: Harness) -> None:
    r = await h.oidc(sub="g-6", email="lucia@example.com")
    refresh = r.json()["tokens"]["refreshToken"]
    h.clock.advance(minutes=11)
    # Refreshing renews the access token but not the session's sign-in time.
    renewed = await h.post("/api/v1/auth/refresh", {"refreshToken": refresh})
    assert renewed.status_code == 200, renewed.text
    token = _token(renewed.json())
    r = await h.post(f"{A}/password/setup", {"newPassword": PASSWORD}, token=token)
    assert r.status_code == 403
    assert r.json()["code"] == "reauthentication_required"
    phone_token = _token(await h.phone_signup())
    r = await h.post(f"{A}/password/setup", {"newPassword": PASSWORD}, token=phone_token)
    assert r.status_code == 409
    assert r.json()["code"] == "email_not_verified"
