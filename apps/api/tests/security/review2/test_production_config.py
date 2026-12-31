"""Production-equivalent configuration: guards, no dev header, no secrets in logs, pending accounts."""

import logging
import uuid
from typing import Annotated, Any

import jwt
import pytest
from fastapi import APIRouter, Depends, FastAPI
from pydantic import SecretStr, ValidationError

from cupid_api.core.config import DEV_AUTH_TOKEN_SECRET, Settings, get_settings
from cupid_api.core.logging import configure_logging
from cupid_api.modules.identity.application.dependencies import (
    current_account,
    require_ready_account,
)
from cupid_api.modules.identity.application.ports import OutboundEmail
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.identity.infrastructure.email_senders import (
    ConsoleEmailSender,
    SmtpEmailSender,
)
from tests.security.conftest import PASSWORD, Harness, sql
from tests.security.review2.conftest import (
    PROD_ORIGIN,
    PROD_SECRET,
    PROD_WEB,
    ProdFactory,
    production_settings,
)

A = "/api/v1/auth"
ACC = "/api/v1/account"


# ------------------------------------------------------------------ guards: the app must not boot
@pytest.mark.parametrize(
    "override",
    [
        {"auth_token_secret": SecretStr(DEV_AUTH_TOKEN_SECRET)},
        {"auth_token_secret": SecretStr("x" * 31)},
        {"auth_token_secret": SecretStr("")},
        {"auth_cookie_secure": False},
        {"email_backend": "console"},
        {"email_backend": "memory"},
        {"cors_origins": ["*"]},
        {"cors_origins": ["null"]},
        {"cors_origins": ["https://app.cupii.example", "*"]},
        {"smtp_starttls": False},  # credentials in clear text
        {"smtp_starttls": False, "smtp_username": None, "smtp_password": None},  # codes in clear
        {"password_hash_memory_cost_kib": 8},
    ],
)
@pytest.mark.parametrize("env", ["production", "staging"])
def test_insecure_deployed_configuration_does_not_boot(env: str, override: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        production_settings(app_env=env, **override)


def test_secure_baseline_boots_and_a_loopback_plain_relay_is_the_only_plain_smtp() -> None:
    assert production_settings().auth_cookie_secure is True
    local = production_settings(
        smtp_host="127.0.0.1", smtp_starttls=False, smtp_username=None, smtp_password=None
    )
    assert local.smtp_starttls is False
    with pytest.raises(ValidationError):
        production_settings(
            smtp_host="mail.internal", smtp_starttls=False, smtp_username=None, smtp_password=None
        )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("AUTH_TOKEN_SECRET", DEV_AUTH_TOKEN_SECRET),
        ("AUTH_COOKIE_SECURE", "false"),
        ("EMAIL_BACKEND", "console"),
        ("CORS_ORIGINS", '["*"]'),
    ],
)
def test_environment_variables_cannot_weaken_a_production_process(
    name: str, value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real entry point (`get_settings`, i.e. env vars) refuses the same configurations."""
    base = {
        "APP_ENV": "production",
        "DATABASE_URL": "postgresql+psycopg://u:Str0ng-db-pass-9@db.internal/cupid",
        "AUTH_TOKEN_SECRET": PROD_SECRET,
        "EMAIL_FROM": "cupii <no-reply@mail.cupii.app>",
        "SMTP_HOST": "smtp.example.com",
        "SMTP_STARTTLS": "true",
        "CORS_ORIGINS": f'["{PROD_ORIGIN}"]',
        "EMAIL_BACKEND": "smtp",
    }
    for k, v in {**base}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    try:
        assert get_settings().app_env == "production"  # control: the baseline boots
        monkeypatch.setenv(name, value)
        get_settings.cache_clear()
        with pytest.raises(ValidationError):
            get_settings()
    finally:
        get_settings.cache_clear()


def test_secret_defaults_are_not_inherited_when_unset_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AUTH_TOKEN_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url=SecretStr("postgresql+psycopg://u:Str0ng-db-pass-9@db/cupid"),
            smtp_starttls=True,
            _env_file=None,
        )


# ------------------------------------------------------------------ dev header and dev secret
async def test_production_me_routes_need_a_token_and_dev_header_has_no_effect(
    make_prod: ProdFactory,
) -> None:
    h = make_prod()
    uid = str(uuid.uuid4())
    for path in ("/api/v1/me/roles", "/api/v1/me/profile", "/api/v1/me/preferences"):
        for headers in ({"X-Dev-User-Id": uid}, {}):
            r = await h.client.get(path, headers=headers)
            assert r.status_code in (401, 405), path  # roles/preferences are PUT-only
    r = await h.client.put(
        "/api/v1/me/roles", json={"cupid": True, "seeking": False}, headers={"X-Dev-User-Id": uid}
    )
    assert r.status_code == 401
    for path in (ACC, ACC + "/sessions"):
        r = await h.client.get(path, headers={"X-Dev-User-Id": uid})
        assert r.status_code == 401
    assert (await h.client.get("/docs")).status_code == 404


async def test_token_signed_with_the_development_secret_is_worthless_in_production(
    make_prod: ProdFactory,
) -> None:
    h = make_prod()
    signed = await h.signup()
    claims = jwt.decode(signed["tokens"]["accessToken"], options={"verify_signature": False})
    forged = jwt.encode(claims, DEV_AUTH_TOKEN_SECRET, algorithm="HS256")
    assert (await h.get(ACC, token=forged)).status_code == 401
    assert (await h.get(ACC, token=signed["tokens"]["accessToken"])).status_code == 200


async def test_production_cookie_is_secure_and_cross_origin_is_rejected(
    make_prod: ProdFactory,
) -> None:
    h = make_prod()
    await h.register("web@example.com", PASSWORD, headers=PROD_WEB)
    r = await h.post(
        A + "/email/verify",
        {"email": "web@example.com", "code": h.code("web@example.com"), "password": PASSWORD},
        headers=PROD_WEB,
    )
    cookie = r.headers["set-cookie"].lower()
    assert "secure" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert "path=/api/v1/auth" in cookie
    assert r.json()["tokens"]["refreshToken"] is None
    for origin in ("http://localhost:8081", "https://evil.example", "null"):
        pre = await h.client.options(
            A + "/refresh",
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        )
        assert "access-control-allow-origin" not in pre.headers


# ------------------------------------------------------------------ providers
async def test_social_providers_without_client_ids_are_off_and_404(make_prod: ProdFactory) -> None:
    h = make_prod()  # no apple/google client ids
    r = await h.get(A + "/providers")
    assert r.json() == {
        "emailPassword": True,
        "apple": False,
        "google": False,
        "phone": False,
        "phoneRegions": [],
    }
    nonce = await h.nonce()
    forged = h.id_token("google", sub="x", email="a@example.com", nonce=nonce)
    for provider in ("apple", "google"):
        r = await h.post(
            A + f"/oidc/{provider}",
            {"idToken": forged, "nonce": nonce, "acceptedDocuments": []},
        )
        assert r.status_code == 404 and r.json()["code"] == "provider_disabled"
    # A logged-in user cannot link either.
    signed = await h.signup()
    for provider in ("apple", "google"):
        r = await h.post(
            ACC + f"/identities/{provider}",
            {"idToken": forged, "nonce": nonce},
            token=signed["tokens"]["accessToken"],
        )
        assert r.status_code == 404 and r.json()["code"] == "provider_disabled"


async def test_only_the_configured_provider_is_enabled(make_prod: ProdFactory) -> None:
    h = make_prod(google_client_ids=["g-client"])
    assert (await h.get(A + "/providers")).json() == {
        "emailPassword": True,
        "apple": False,
        "google": True,
        "phone": False,
        "phoneRegions": [],
    }


# ------------------------------------------------------------------ logs
async def test_email_codes_and_credentials_never_reach_logs_in_production(
    make_prod: ProdFactory, caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    h = make_prod()  # create_app() reconfigures the root logger and drops caplog's handler
    configure_logging("DEBUG")  # JSON handler bound to *this* test's captured stdout
    logging.getLogger().addHandler(caplog.handler)
    email = "logcheck.person@example.com"
    with caplog.at_level(logging.DEBUG):
        await h.register(email, PASSWORD)
        verify_code = h.code(email)
        await h.post(
            A + "/email/verify", {"email": email, "code": verify_code, "password": PASSWORD}
        )
        await h.post(A + "/password/forgot", {"email": email})
        reset_code = h.code(email, kind="reset")
        await h.post(
            A + "/password/reset",
            {"email": email, "code": reset_code, "newPassword": PASSWORD + "-new"},
        )
        await h.register(email, PASSWORD)  # existing-owner notice
    out = capsys.readouterr()
    blob = out.out + out.err + "\n".join(r.getMessage() + repr(r.__dict__) for r in caplog.records)
    for needle in (verify_code, reset_code, email, "logcheck.person", PASSWORD, PROD_SECRET):
        assert needle not in blob


async def test_console_backend_prints_codes_only_in_development(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Control for the test above: the console sender *does* leak, hence it is forbidden."""
    await ConsoleEmailSender().send(OutboundEmail("a@example.com", "s", "code 123456"))
    assert "123456" in capsys.readouterr().out
    with pytest.raises(ValidationError):
        production_settings(email_backend="console")
    with pytest.raises(ValidationError):
        production_settings(app_env="staging", email_backend="console")


async def test_smtp_failures_log_neither_address_nor_code(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import smtplib

    class Boom:
        def __init__(self, *a: Any, **k: Any) -> None: ...
        def __enter__(self) -> "Boom":
            return self

        def __exit__(self, *a: Any) -> None: ...
        def starttls(self, **k: Any) -> None: ...
        def login(self, *a: Any) -> None: ...
        def send_message(self, msg: Any) -> None:
            raise smtplib.SMTPRecipientsRefused(
                {str(msg["To"]): (550, b"5.1.1 <victim.mailbox@example.com> unknown, code 654321")}
            )

    monkeypatch.setattr(smtplib, "SMTP", Boom)
    configure_logging("DEBUG")  # JSON handler bound to *this* test's captured stdout
    logging.getLogger().addHandler(caplog.handler)
    sender = SmtpEmailSender(host="smtp.example.com", port=587, sender="x@y.z", starttls=True)
    with caplog.at_level(logging.DEBUG):
        await sender.send(
            OutboundEmail("victim.mailbox@example.com", "Código", "Tu código: 654321")
        )
    out = capsys.readouterr()
    blob = (
        out.out
        + out.err
        + "\n".join(
            r.getMessage() + repr(r.__dict__) + (str(r.exc_info[1]) if r.exc_info else "")
            for r in caplog.records
        )
    )
    assert caplog.records  # the failure *is* logged ...
    assert "victim.mailbox" not in blob and "654321" not in blob  # ... without personal data
    assert "@example.com" not in "".join(r.getMessage() for r in caplog.records)


# ------------------------------------------------------------------ pending accounts
Ready = Annotated[AuthenticatedAccount, Depends(require_ready_account)]
Authed = Annotated[AuthenticatedAccount, Depends(current_account)]


def _protected_app(h: Harness) -> FastAPI:
    """The real app plus two probe routes protected like Phase 4's `/me/*` will be."""
    app: FastAPI = h.app
    router = APIRouter(prefix="/api/v1/probe")

    @router.get("/ready")
    async def ready(auth: Ready) -> dict[str, str]:
        return {"id": str(auth.account.id)}

    @router.get("/authenticated")
    async def authenticated(auth: Authed) -> dict[str, str]:
        return {"id": str(auth.account.id)}

    app.include_router(router)
    return app


async def test_pending_accounts_never_reach_ready_routes(make_prod: ProdFactory) -> None:
    h = make_prod()
    _protected_app(h)
    ready = "/api/v1/probe/ready"

    # No token / garbage / sandbox header
    assert (await h.get(ready)).status_code == 401
    assert (await h.get(ready, token="garbage")).status_code == 401
    assert (
        await h.client.get(ready, headers={"X-Dev-User-Id": str(uuid.uuid4())})
    ).status_code == 401

    # Unverified: cannot even sign in, so no token exists. Verified but without age/documents:
    signed = await h.signup("pending@example.com")
    token = signed["tokens"]["accessToken"]
    assert signed["account"]["requirements"] == ["declare_age"]
    r = await h.get(ready, token=token)
    assert r.status_code == 403 and r.json()["code"] == "account_requirements_pending"
    assert (await h.get("/api/v1/probe/authenticated", token=token)).status_code == 200  # control

    # Age declared -> ready.
    r = await h.put(ACC + "/age", {"birthDate": "1990-05-17", "confirmsAdult": True}, token=token)
    assert r.json()["requirements"] == []
    assert (await h.get(ready, token=token)).status_code == 200


async def test_missing_documents_block_ready_routes(make_prod: ProdFactory) -> None:
    h = make_prod()
    _protected_app(h)
    ready = "/api/v1/probe/ready"
    token = (await h.ready_user("docs@example.com"))["tokens"]["accessToken"]
    assert (await h.get(ready, token=token)).status_code == 200
    # A withdrawn (or outdated) required document re-opens the requirement immediately.
    await sql(
        "INSERT INTO consent_records (account_id, kind, version, status, recorded_at) "
        "SELECT id, 'terms_of_use', '2026-12-dev', 'withdrawn', now() FROM accounts"
    )
    r = await h.get(ready, token=token)
    assert r.status_code == 403 and r.json()["code"] == "account_requirements_pending"
    assert "accept_documents" in (await h.get(ACC, token=token)).json()["requirements"]


async def test_unverified_account_has_no_token_and_cannot_reach_anything(
    make_prod: ProdFactory,
) -> None:
    h = make_prod()
    _protected_app(h)
    await h.register("nover@example.com", PASSWORD)
    r = await h.login("nover@example.com", PASSWORD)
    assert r.status_code == 403 and "tokens" not in r.text
    assert (await h.get("/api/v1/probe/ready")).status_code == 401
    # An otherwise valid token for a session of an account whose email is unverified cannot exist,
    # but if one were forged with the right secret for a non-existent session it is still refused.
    import uuid as _uuid
    from datetime import timedelta

    claims = {
        "iss": h.container.settings.auth_issuer,
        "aud": h.container.settings.auth_audience,
        "sub": str(_uuid.uuid4()),
        "sid": str(_uuid.uuid4()),
        "iat": int(h.clock.now().timestamp()),
        "exp": int((h.clock.now() + timedelta(minutes=5)).timestamp()),
    }
    forged = jwt.encode(claims, PROD_SECRET, algorithm="HS256")
    assert (await h.get("/api/v1/probe/ready", token=forged)).status_code == 401
