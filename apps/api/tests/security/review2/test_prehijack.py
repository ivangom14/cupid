"""Pre-hijack (a third party registers someone else's mailbox first): every variant, end to end."""

from typing import Any

from cupid_api.modules.identity.application.service import IdentityService
from cupid_api.modules.identity.application.views import RequestInfo
from cupid_api.modules.identity.domain.vocabulary import ClientType
from tests.security.conftest import OTHER_PASSWORD, Harness, sql

A = "/api/v1/auth"
ACC = "/api/v1/account"
EMAIL = "victim@example.com"
ATTACKER_PW = "attacker-owned-passphrase-1"
VICTIM_PW = OTHER_PASSWORD


async def _login_code(h: Harness, password: str, email: str = EMAIL) -> int:
    return (await h.login(email, password)).status_code


async def _reset(h: Harness, new_password: str = VICTIM_PW) -> int:
    assert (await h.post(A + "/password/forgot", {"email": EMAIL})).status_code == 202
    code = h.code(EMAIL, kind="reset")
    r = await h.post(
        A + "/password/reset", {"email": EMAIL, "code": code, "newPassword": new_password}
    )
    return r.status_code


async def test_attacker_registers_then_victim_registers(h: Harness) -> None:
    assert (await h.register(EMAIL, ATTACKER_PW)).status_code == 202
    assert (await h.register(EMAIL, VICTIM_PW)).status_code == 202
    # The attacker's password is dead (never logged in; the victim's replaced it).
    assert await _login_code(h, ATTACKER_PW) == 401
    code = h.code(EMAIL)
    # The attacker cannot finish with the victim's code (does not know the victim password) ...
    bad = await h.post(A + "/email/verify", {"email": EMAIL, "code": code, "password": ATTACKER_PW})
    assert bad.status_code == 400
    # ... but the victim can.
    ok = await h.post(A + "/email/verify", {"email": EMAIL, "code": code, "password": VICTIM_PW})
    assert ok.status_code == 200
    assert await _login_code(h, ATTACKER_PW) == 401


async def test_attacker_reregisters_between_and_victim_recovers_with_reset(h: Harness) -> None:
    await h.register(EMAIL, ATTACKER_PW)
    await h.register(EMAIL, VICTIM_PW)
    victim_code = h.code(EMAIL)
    await h.register(EMAIL, ATTACKER_PW)  # the attacker wins the account back (nobody proved it)
    # The victim's code is superseded: verifying fails with either password.
    for pw in (VICTIM_PW, ATTACKER_PW):
        r = await h.post(A + "/email/verify", {"email": EMAIL, "code": victim_code, "password": pw})
        assert r.status_code == 400
    # Recovery: forgot-password on the unverified account must work and kill the attacker's secret.
    assert await _reset(h) == 204
    assert await _login_code(h, ATTACKER_PW) == 401
    assert await _login_code(h, VICTIM_PW) == 200
    rows = await sql("SELECT email_verified_at IS NOT NULL FROM accounts")
    assert rows == [(True,)]


async def test_attacker_reregisters_after_reset_only_sends_notice(h: Harness) -> None:
    await h.register(EMAIL, ATTACKER_PW)
    assert await _reset(h) == 204
    before = len(h.mails_to(EMAIL))
    assert (await h.register(EMAIL, ATTACKER_PW)).status_code == 202
    assert await _login_code(h, ATTACKER_PW) == 401
    assert await _login_code(h, VICTIM_PW) == 200
    assert len(h.mails_to(EMAIL)) == before + 1  # "you already have an account" to the owner


async def test_reset_of_unverified_account_invalidates_every_earlier_secret(h: Harness) -> None:
    await h.register(EMAIL, ATTACKER_PW)
    verify_code = h.code(EMAIL)  # still pending in the victim's inbox
    assert await _reset(h) == 204
    # The pending verification code must not stay usable (it was issued for the attacker's flow).
    r = await h.post(
        A + "/email/verify", {"email": EMAIL, "code": verify_code, "password": VICTIM_PW}
    )
    assert r.status_code == 400
    r = await h.post(
        A + "/email/verify", {"email": EMAIL, "code": verify_code, "password": ATTACKER_PW}
    )
    assert r.status_code == 400
    open_rows = await sql(
        "SELECT purpose FROM email_challenges WHERE consumed_at IS NULL AND account_id IS NOT NULL"
    )
    assert open_rows == []


async def test_reset_of_unverified_account_revokes_any_session_that_existed(h: Harness) -> None:
    """Defence in depth: even if a session somehow existed before ownership was proven, it dies."""
    await h.register(EMAIL, ATTACKER_PW)
    account_id = (await sql("SELECT id FROM accounts"))[0][0]
    sm = h.app.state.sessionmaker
    async with sm() as session:
        service = IdentityService(session, h.container)
        info = RequestInfo(ip="9.9.9.9", client_type=ClientType.NATIVE, device_label=None)
        from cupid_api.modules.identity.infrastructure.models import AccountModel

        account: Any = await session.get(AccountModel, account_id)
        issued = await service._open_session(account, info)
        await session.commit()
    assert (await h.get(ACC, token=issued.access_token)).status_code == 200  # control
    assert await _reset(h) == 204
    assert (await h.get(ACC, token=issued.access_token)).status_code == 401
    r = await h.post(A + "/refresh", {"refreshToken": issued.refresh_token})
    assert r.status_code == 401


async def test_consents_recorded_by_the_squatter_do_not_speak_for_the_owner(h: Harness) -> None:
    """The squatter accepted the terms; once the real owner proves the mailbox they must accept."""
    await h.register(EMAIL, ATTACKER_PW)
    assert await _reset(h) == 204
    token = (await h.login(EMAIL, VICTIM_PW)).json()["tokens"]["accessToken"]
    account = (await h.get(ACC, token=token)).json()
    assert "accept_documents" in account["requirements"]


async def test_owner_signing_in_with_a_provider_displaces_the_squatter(h: Harness) -> None:
    await h.register(EMAIL, ATTACKER_PW)
    r = await h.oidc("google", sub="owner-sub-1", email=EMAIL)
    assert r.status_code == 200
    assert r.json()["account"]["emailVerified"] is True
    # The squatter's password and pending code are gone with the replaced account.
    assert await _login_code(h, ATTACKER_PW) == 401
    code = h.code(EMAIL)
    r = await h.post(A + "/email/verify", {"email": EMAIL, "code": code, "password": ATTACKER_PW})
    assert r.status_code == 400
    assert await sql("SELECT count(*) FROM accounts WHERE email = :e", e=EMAIL) == [(1,)]
    assert await sql("SELECT count(*) FROM password_credentials") == [(0,)]


async def test_squatter_cannot_obtain_any_session_before_verification(h: Harness) -> None:
    await h.register(EMAIL, ATTACKER_PW)
    r = await h.login(EMAIL, ATTACKER_PW)
    assert r.status_code == 403 and r.json()["code"] == "email_not_verified"
    assert "tokens" not in r.json()
    assert await sql("SELECT count(*) FROM auth_sessions") == [(0,)]


async def test_unverified_account_cannot_enroll_a_provider_or_age(h: Harness) -> None:
    await h.register(EMAIL, ATTACKER_PW)
    for method, path in (("PUT", ACC + "/age"), ("POST", ACC + "/identities/google")):
        r = await h.client.request(method, path, json={})
        assert r.status_code == 401
