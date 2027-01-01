"""BOLA, data exposure (responses, logs, events), insecure configuration, dev-header isolation."""

import json
import logging
from typing import Any
from uuid import uuid4

import pytest
from pydantic import SecretStr, ValidationError

from cupid_api.core.config import DEV_AUTH_TOKEN_SECRET, Settings
from tests.security.conftest import ACCEPT, ORIGIN, PASSWORD, Harness, HarnessFactory, sql
from tests.settings_helpers import DEV_TEST_SECRET

A = "/api/v1/auth"
ACC = "/api/v1/account"


def _tok(r: dict[str, Any]) -> str:
    return str(r["tokens"]["accessToken"])


# ------------------------------------------------------------------ BOLA
async def test_sessions_are_scoped_to_the_caller(h: Harness) -> None:
    a = await h.signup("a@example.com")
    b = await h.signup("b@example.com")
    sessions_a = (await h.get(ACC + "/sessions", token=_tok(a))).json()["sessions"]
    sessions_b = (await h.get(ACC + "/sessions", token=_tok(b))).json()["sessions"]
    assert len(sessions_a) == len(sessions_b) == 1
    assert sessions_a[0]["id"] != sessions_b[0]["id"]
    foreign = sessions_b[0]["id"]
    r = await h.delete(f"{ACC}/sessions/{foreign}", token=_tok(a))
    missing = await h.delete(f"{ACC}/sessions/{uuid4()}", token=_tok(a))
    assert r.status_code == missing.status_code == 404
    assert r.json()["code"] == missing.json()["code"] == "not_found"
    assert (await h.get(ACC, token=_tok(b))).status_code == 200  # B untouched


async def test_revoke_others_never_touches_other_accounts(h: Harness) -> None:
    a = await h.signup("a@example.com")
    a2 = (await h.login("a@example.com")).json()
    b = await h.signup("b@example.com")
    assert (await h.post(ACC + "/sessions/revoke-others", token=_tok(a))).status_code == 204
    assert (await h.get(ACC, token=_tok(a2))).status_code == 401
    assert (await h.get(ACC, token=_tok(b))).status_code == 200
    assert (await h.get(ACC, token=_tok(a))).status_code == 200


async def test_account_endpoints_only_return_the_callers_data(h: Harness) -> None:
    a = await h.signup("a@example.com")
    b = await h.signup("b@example.com")
    ra = (await h.get(ACC, token=_tok(a))).json()
    rb = (await h.get(ACC, token=_tok(b))).json()
    assert ra["email"] == "a@example.com" and rb["email"] == "b@example.com"
    assert ra["id"] != rb["id"]
    # Account ids in the path/query/header cannot redirect the lookup
    r = await h.client.get(
        f"{ACC}?accountId={rb['id']}",
        headers={
            "Authorization": f"Bearer {_tok(a)}",
            "X-Account-Id": rb["id"],
            "X-Dev-User-Id": rb["id"],
        },
    )
    assert r.json()["id"] == ra["id"]
    for path in (f"{ACC}/{rb['id']}", f"/api/v1/accounts/{rb['id']}", f"{A}/sessions"):
        assert (await h.get(path, token=_tok(a))).status_code in (404, 405)


async def test_account_response_exposes_no_internal_fields(h: Harness) -> None:
    a = await h.signup()
    body = (await h.get(ACC, token=_tok(a))).json()
    assert set(body) == {
        "id", "email", "emailVerified", "status", "ageStatus", "birthDate",
        "requirements", "consents", "methods", "createdAt", "ageDeclarationLocked",
    }  # fmt: skip
    text = json.dumps(body).lower()
    assert "argon" not in text and "hash" not in text and "secret" not in text
    sess = (await h.get(ACC + "/sessions", token=_tok(a))).json()["sessions"][0]
    assert set(sess) == {"id", "current", "clientType", "deviceLabel", "createdAt", "lastSeenAt"}


async def test_login_result_never_contains_hashes(h: Harness) -> None:
    r = await h.signup()
    dumped = json.dumps(r).lower()
    assert "argon2" not in dumped and "$" not in dumped


# ------------------------------------------------------------------ PII / secrets in logs and events
async def test_logs_never_contain_secrets_codes_or_full_emails(
    h: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    email = "privacy.check@example.com"
    secret_pw = "unique-Secret-Passphrase-31337"
    with caplog.at_level(logging.DEBUG):
        await h.register(email, secret_pw)
        code = h.code(email)
        v = await h.post(A + "/email/verify", {"email": email, "code": code, "password": secret_pw})
        tokens = v.json()["tokens"]
        await h.login(email, "wrong-password-xyz-123")
        await h.login(email, secret_pw)
        await h.post(A + "/refresh", {"refreshToken": tokens["refreshToken"]})
        await h.post(A + "/refresh", {"refreshToken": tokens["refreshToken"]})
        await h.post(A + "/password/forgot", {"email": email})
        await h.post(
            A + "/password/reset",
            {"email": email, "code": "000000", "newPassword": secret_pw + "2"},
        )
        await h.get(ACC, token=tokens["accessToken"])
        await h.post(A + "/oidc/google", {"idToken": "bad.token.value", "nonce": "n" * 20})
    blob = "\n".join(
        r.getMessage() + " " + json.dumps(getattr(r, "__dict__", {}), default=str)
        for r in caplog.records
    )
    for needle in (
        email, "privacy.check", secret_pw, code, tokens["refreshToken"], tokens["accessToken"], "wrong-password-xyz-123",
    ):  # fmt: skip
        assert needle not in blob, needle[:12]


async def test_security_events_hold_no_personal_data(h: Harness) -> None:
    email = "privacy.check@example.com"
    await h.signup(email)
    await h.login(email, "wrong-password-xyz-123")
    await h.post(A + "/password/forgot", {"email": email})
    await h.register(email, "violet-anchor-meadow-77")  # register_existing
    await h.oidc("google", sub="subject-123456", email="other@example.com")
    rows = await sql("SELECT event_type, details::text FROM security_events")
    assert rows
    blob = json.dumps(rows)
    for needle in ("privacy.check", "example.com", "subject-123456", PASSWORD, "wrong-password"):
        assert needle not in blob, needle
    ident = await sql("SELECT email_hint, subject FROM auth_identities")
    assert ident[0][0] == "o***@example.com"  # masked hint only


async def test_problem_responses_do_not_echo_input(h: Harness) -> None:
    secret = "unique-Secret-Passphrase-31337"
    r = await h.post(A + "/login", {"email": 123, "password": secret})
    assert r.status_code == 422 and secret not in r.text
    r = await h.register("x@example.com", secret + "!" * 200)
    assert secret not in r.text
    r = await h.post(A + "/refresh", {"refreshToken": "A" * 600})
    assert "AAAAAAAAAA" not in r.text


async def test_internal_errors_are_generic(h: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("secret-internal-detail postgresql://user:pw@host")

    monkeypatch.setattr(type(h.container.hasher), "verify", boom)
    r = await h.login("x@example.com", "whatever-password-1")
    assert r.status_code == 500
    assert "secret-internal-detail" not in r.text and "postgresql" not in r.text


# ------------------------------------------------------------------ configuration
def _prod(**kw: Any) -> Settings:
    base: dict[str, Any] = {
        "app_env": "production",
        "database_url": SecretStr("postgresql+psycopg://u:Str0ng-db-pass!@db:5432/cupid"),
        "auth_token_secret": SecretStr("s" * 48),
        "email_from": "cupii <no-reply@mail.cupii.app>",
        "email_backend": "smtp",
        "smtp_host": "smtp.example.com",
        "smtp_starttls": True,
        "cors_origins": ["https://app.cupii.example"],
    }
    base.update(kw)
    return Settings(**base)


def test_production_baseline_is_accepted() -> None:
    assert _prod().auth_cookie_secure is True


@pytest.mark.parametrize(
    "override",
    [
        {"auth_token_secret": SecretStr(DEV_AUTH_TOKEN_SECRET)},
        {"auth_token_secret": SecretStr("short-secret")},
        {"auth_token_secret": SecretStr("a" * 31)},
        {"email_backend": "console"},
        {"email_backend": "memory"},
        {"auth_cookie_secure": False},
        {"password_hash_memory_cost_kib": 8},
        {"password_hash_time_cost": 1},
        {"cors_origins": ["*"]},
    ],
)
@pytest.mark.parametrize("env", ["production", "staging"])
def test_deployed_envs_reject_insecure_identity_configuration(
    env: str, override: dict[str, Any]
) -> None:
    with pytest.raises(ValidationError):
        _prod(app_env=env, **override)


def test_secret_must_be_set_explicitly_in_deployed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AUTH_TOKEN_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url=SecretStr("postgresql+psycopg://u:Str0ng-db-pass!@db:5432/cupid"),
            _env_file=None,
        )


@pytest.mark.parametrize("env", ["development", "test"])
def test_insecure_cookie_only_with_explicit_dev_env(
    env: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    with pytest.raises(ValidationError):
        Settings(auth_cookie_secure=False, _env_file=None)  # app_env defaulted
    assert (
        Settings(
            auth_cookie_secure=False, app_env=env, auth_token_secret=DEV_TEST_SECRET, _env_file=None
        ).auth_cookie_secure
        is False
    )


def test_console_email_only_in_development() -> None:
    assert (
        Settings(
            app_env="development",
            auth_token_secret=DEV_TEST_SECRET,
            email_backend="console",
            _env_file=None,
        ).email_backend
        == "console"
    )
    with pytest.raises(ValidationError):
        Settings(app_env="test", email_backend="console", _env_file=None)


def test_secrets_never_appear_in_settings_repr() -> None:
    s = _prod(smtp_password=SecretStr("smtp-secret-value"), smtp_starttls=True)
    text = repr(s) + str(s.model_dump())
    assert "smtp-secret-value" not in text and "s" * 48 not in text and "Str0ng-db-pass" not in text


@pytest.mark.parametrize(
    "override",
    [
        {"smtp_username": "u", "smtp_password": SecretStr("p"), "smtp_starttls": False},
        {"cors_origins": ["null"]},
        {"cors_origins": ["*"]},
    ],
)
def test_production_rejects_cleartext_smtp_auth_and_null_origin(override: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _prod(**override)


async def test_docs_hidden_in_production_and_me_routes_require_a_token(
    make_harness: HarnessFactory,
) -> None:
    from httpx import ASGITransport, AsyncClient

    from cupid_api.main import create_app

    app = create_app(_prod())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/docs")).status_code == 404
        assert (await c.get("/redoc")).status_code == 404
        # The Phase 2 sandbox is gone: /me/* exists everywhere but only a real token opens it.
        r = await c.put(
            "/api/v1/me/roles",
            json={"cupid": True, "seeking": False},
            headers={"X-Dev-User-Id": str(uuid4())},
        )
        assert r.status_code == 401
        assert r.json()["code"] == "not_authenticated"
    await app.state.engine.dispose()


# ------------------------------------------------------------------ dev header isolation
async def test_dev_header_never_authenticates_real_routes(h: Harness) -> None:
    a = await h.signup()
    acct = a["account"]["id"]
    for method, path in (
        ("GET", ACC),
        ("GET", ACC + "/sessions"),
        ("POST", ACC + "/sessions/revoke-others"),
        ("GET", "/api/v1/me/profile"),
        ("PUT", "/api/v1/me/roles"),
    ):
        r = await h.client.request(method, path, headers={"X-Dev-User-Id": acct})
        assert r.status_code == 401, path


async def test_me_identity_comes_only_from_the_token(h: Harness) -> None:
    a = await h.ready_user("a@example.com")
    b = await h.ready_user("b@example.com")
    roles = {"cupid": True, "seeking": False}
    before = await sql("SELECT count(*) FROM accounts")
    # The token decides; a header naming another account changes nothing.
    r = await h.put(
        "/api/v1/me/roles",
        roles,
        token=_tok(a),
        headers={"X-Dev-User-Id": b["account"]["id"], "X-Account-Id": b["account"]["id"]},
    )
    assert r.status_code == 200
    rows = await sql("SELECT account_id::text FROM profiles")
    assert [x[0] for x in rows] == [a["account"]["id"]]
    assert await sql("SELECT count(*) FROM accounts") == before
    assert "a@example.com" not in r.text
    assert (await h.get(ACC, token=_tok(a))).json()["email"] == "a@example.com"


async def test_origin_constant_is_allowed_origin() -> None:
    assert ORIGIN and ACCEPT


@pytest.mark.parametrize("env", ["development", "test"])
def test_null_origin_is_rejected_in_every_environment(env: str) -> None:
    with pytest.raises(ValidationError):
        Settings(app_env=env, cors_origins=["http://localhost:8081", "null"])


def test_staging_rejects_wildcard_and_accepts_starttls_credentials() -> None:
    kwargs: dict[str, Any] = {
        "app_env": "staging",
        "database_url": SecretStr(
            "postgresql+psycopg://cupid:S0me-Strong-Secret@db.internal/cupid"
        ),
        "auth_token_secret": SecretStr("prod-secret-for-tests-0123456789-abcdefghijklmnop"),
        "email_from": "cupii <no-reply@mail.cupii.app>",
    }
    with pytest.raises(ValidationError):
        Settings(**kwargs, cors_origins=["*"])
    ok = Settings(**kwargs, smtp_username="u", smtp_password=SecretStr("p"), smtp_starttls=True)
    assert ok.smtp_starttls is True
