from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from cupid_api.core.config import Settings
from tests.settings_helpers import DEV_TEST_SECRET

GOOD_SECRET = SecretStr("prod-secret-for-tests-0123456789-abcdefghijklmnop")
GOOD_PROD_DB = SecretStr("postgresql+psycopg://cupid:S0me-Strong-Secret@db.internal:5432/cupid")


def test_app_env_is_mandatory(monkeypatch: pytest.MonkeyPatch) -> None:
    """B-03: no implicit environment, never a silent fallback to development."""
    monkeypatch.delenv("APP_ENV", raising=False)
    with pytest.raises(ValidationError, match="app_env"):
        Settings(_env_file=None)
    for bad in ("", "prod", "dev", "Production", "staging "):
        monkeypatch.setenv("APP_ENV", bad)
        with pytest.raises(ValidationError):
            Settings(_env_file=None)


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("CORS_ORIGINS", "APP_NAME"):
        monkeypatch.delenv(var, raising=False)
    s = Settings(app_env="development", auth_token_secret=DEV_TEST_SECRET, _env_file=None)
    assert s.app_name == "cupii"
    assert s.docs_enabled is True
    assert "http://localhost:8081" in s.cors_origins


def test_development_requires_an_explicit_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """B-03: the public built-in secret is accepted only in `test`."""
    monkeypatch.delenv("AUTH_TOKEN_SECRET", raising=False)
    with pytest.raises(ValidationError, match="AUTH_TOKEN_SECRET"):
        Settings(app_env="development", _env_file=None)
    with pytest.raises(ValidationError, match="AUTH_TOKEN_SECRET"):
        Settings(app_env="development", auth_token_secret=SecretStr("short"), _env_file=None)
    assert Settings(app_env="test", _env_file=None).app_env == "test"


def test_deployed_envs_cannot_disable_mfa_gate_or_rate_limits() -> None:
    """B-04."""
    base: dict[str, Any] = {
        "database_url": GOOD_PROD_DB,
        "auth_token_secret": GOOD_SECRET,
        "email_from": "cupii <no-reply@mail.cupii.app>",
    }
    for env in ("staging", "production"):
        with pytest.raises(ValidationError, match="ADMIN_MFA_ENFORCED_ENVS"):
            Settings(app_env=env, admin_mfa_enforced_envs=[], **base)
        with pytest.raises(ValidationError, match="RATE_LIMIT_ENABLED"):
            Settings(app_env=env, rate_limit_enabled=False, **base)
    with pytest.raises(ValidationError, match="admin panel"):
        Settings(app_env="production", admin_panel_enabled=True, **base)
    assert Settings(app_env="staging", admin_panel_enabled=True, **base).admin_panel_enabled
    assert Settings(app_env="production", **base).admin_panel_enabled is False


def test_evasion_keys_are_mandatory_strong_and_independent_when_deployed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """B-01 key handling: explicit, >= 32 bytes, independent, active version configured."""
    monkeypatch.delenv("EVASION_HMAC_KEYS", raising=False)
    monkeypatch.delenv("EVASION_HMAC_ACTIVE_VERSION", raising=False)
    base: dict[str, Any] = {
        "database_url": GOOD_PROD_DB,
        "auth_token_secret": GOOD_SECRET,
        "email_from": "cupii <no-reply@mail.cupii.app>",
        "_env_file": None,
    }
    strong = SecretStr("evasion-key-for-tests-0123456789-abcdefghijklmnop")
    with pytest.raises(ValidationError, match="EVASION_HMAC_KEYS"):
        Settings(app_env="production", **base)
    with pytest.raises(ValidationError, match="32 bytes"):
        Settings(
            app_env="production",
            evasion_hmac_keys={"v1": SecretStr("short")},
            evasion_hmac_active_version="v1",
            **base,
        )
    with pytest.raises(ValidationError, match="independent"):
        Settings(
            app_env="production",
            evasion_hmac_keys={"v1": GOOD_SECRET},
            evasion_hmac_active_version="v1",
            **base,
        )
    with pytest.raises(ValidationError, match="ACTIVE_VERSION"):
        Settings(
            app_env="production",
            evasion_hmac_keys={"v1": strong},
            evasion_hmac_active_version="v2",
            **base,
        )
    ok = Settings(
        app_env="production",
        evasion_hmac_keys={"v1": strong, "v2": SecretStr("x" * 40)},
        evasion_hmac_active_version="v2",
        **base,
    )
    active, keys = ok.evasion_keys()
    assert active == "v2" and set(keys) == {"v1", "v2"}
    assert "evasion-key" not in repr(ok) and "x" * 40 not in repr(ok)
    # Development/test without keys: one derived key, never the auth secret itself.
    dev_active, dev_keys = Settings(app_env="test", _env_file=None).evasion_keys()
    assert dev_active == "dev" and dev_keys["dev"] != b"" and len(dev_keys["dev"]) == 32


def test_invalid_app_env_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="prod")


def test_production_rejects_default_credentials() -> None:
    with pytest.raises(ValidationError, match="non-default database credentials"):
        Settings(
            app_env="production",
            auth_token_secret=GOOD_SECRET,
            email_from="cupii <no-reply@mail.cupii.app>",
        )


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="wildcard"):
        Settings(
            app_env="production",
            database_url=GOOD_PROD_DB,
            auth_token_secret=GOOD_SECRET,
            cors_origins=["*"],
        )


def test_production_ok_and_docs_disabled() -> None:
    s = Settings(
        app_env="production",
        database_url=GOOD_PROD_DB,
        auth_token_secret=GOOD_SECRET,
        email_from="cupii <no-reply@mail.cupii.app>",
    )
    assert s.docs_enabled is False


def test_database_url_never_in_repr() -> None:
    s = Settings(database_url=GOOD_PROD_DB)
    assert "S0me-Strong-Secret" not in repr(s)
    assert "S0me-Strong-Secret" not in str(s)
