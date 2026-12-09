import pytest
from pydantic import SecretStr, ValidationError

from cupid_api.core.config import Settings

GOOD_SECRET = SecretStr("prod-secret-for-tests-0123456789-abcdefghijklmnop")
GOOD_PROD_DB = SecretStr("postgresql+psycopg://cupid:S0me-Strong-Secret@db.internal:5432/cupid")


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("APP_ENV", "CORS_ORIGINS", "APP_NAME"):
        monkeypatch.delenv(var, raising=False)
    s = Settings(_env_file=None)
    assert s.app_name == "cupii"
    assert s.app_env == "development"
    assert s.docs_enabled is True
    assert "http://localhost:8081" in s.cors_origins


def test_invalid_app_env_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="prod")


def test_production_rejects_default_credentials() -> None:
    with pytest.raises(ValidationError, match="non-default database credentials"):
        Settings(app_env="production", auth_token_secret=GOOD_SECRET)


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="wildcard"):
        Settings(
            app_env="production",
            database_url=GOOD_PROD_DB,
            auth_token_secret=GOOD_SECRET,
            cors_origins=["*"],
        )


def test_production_ok_and_docs_disabled() -> None:
    s = Settings(app_env="production", database_url=GOOD_PROD_DB, auth_token_secret=GOOD_SECRET)
    assert s.docs_enabled is False


def test_database_url_never_in_repr() -> None:
    s = Settings(database_url=GOOD_PROD_DB)
    assert "S0me-Strong-Secret" not in repr(s)
    assert "S0me-Strong-Secret" not in str(s)
