import logging

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from cupid_api.core.config import Settings
from cupid_api.main import create_app

PROD_DB = SecretStr("postgresql+psycopg://cupid:S0me-Strong-Secret@db.internal:5432/cupid")
PROD_SECRET = SecretStr("prod-secret-for-tests-0123456789-abcdefghijklmnop")
ME_ROUTES = ("/api/v1/me/profile", "/api/v1/me/roles", "/api/v1/me/photos")


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings read only what each test sets (no inherited APP_ENV / DEV_SANDBOX_ENABLED)."""
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("DEV_SANDBOX_ENABLED", raising=False)


@pytest.mark.parametrize("env", ["development", "test", "staging", "production"])
def test_sandbox_is_off_by_default_in_every_environment(env: str) -> None:
    kwargs: dict[str, object] = {}
    if env in ("staging", "production"):
        kwargs = {"database_url": PROD_DB, "auth_token_secret": PROD_SECRET}
    assert Settings(app_env=env, **kwargs).dev_sandbox_enabled is False  # type: ignore[arg-type]


def test_missing_app_env_keeps_sandbox_off(clean_env: None) -> None:
    """D-3: a deployment that forgets APP_ENV must not mount the sandbox."""
    settings = Settings(_env_file=None)
    assert settings.app_env == "development"
    assert settings.dev_sandbox_enabled is False


def test_flag_without_explicit_app_env_is_rejected(
    clean_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEV_SANDBOX_ENABLED", "true")
    with pytest.raises(ValidationError, match="APP_ENV to be set explicitly"):
        Settings(_env_file=None)


@pytest.mark.parametrize("env", ["development", "test"])
@pytest.mark.parametrize("flag", ["true", "TRUE", " True "])
def test_double_opt_in_from_environment_enables_sandbox(
    clean_env: None, monkeypatch: pytest.MonkeyPatch, env: str, flag: str
) -> None:
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("DEV_SANDBOX_ENABLED", flag)
    assert Settings(_env_file=None).dev_sandbox_enabled is True


@pytest.mark.parametrize("flag", ["false", "False", ""])
def test_explicit_false_or_empty_keeps_sandbox_off(
    clean_env: None, monkeypatch: pytest.MonkeyPatch, flag: str
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEV_SANDBOX_ENABLED", flag)
    assert Settings(_env_file=None).dev_sandbox_enabled is False


@pytest.mark.parametrize("flag", ["yes", "1", "on", "enabled", "ture", "true!", "2"])
def test_ambiguous_flag_values_fail_instead_of_enabling(
    clean_env: None, monkeypatch: pytest.MonkeyPatch, flag: str
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEV_SANDBOX_ENABLED", flag)
    with pytest.raises(ValidationError, match="exactly 'true' or 'false'"):
        Settings(_env_file=None)


@pytest.mark.parametrize("env", ["staging", "production"])
def test_sandbox_cannot_be_enabled_outside_local_envs(env: str) -> None:
    with pytest.raises(ValidationError, match="dev_sandbox_enabled"):
        Settings(app_env=env, dev_sandbox_enabled=True, database_url=PROD_DB)


@pytest.mark.parametrize("env", ["staging", "production"])
def test_sandbox_cannot_be_enabled_outside_local_envs_from_environment(
    clean_env: None, monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("DEV_SANDBOX_ENABLED", "true")
    monkeypatch.setenv("DATABASE_URL", PROD_DB.get_secret_value())
    with pytest.raises(ValidationError, match="only allowed in development and test"):
        Settings(_env_file=None)


def test_invalid_app_env_is_rejected(clean_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("DEV_SANDBOX_ENABLED", "true")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


async def test_me_routes_absent_without_opt_in_even_in_development() -> None:
    """Default development app (what `make api-dev` and docker compose run): no /me."""
    app = create_app(Settings(app_env="development"))
    headers = {"X-Dev-User-Id": "0b0c1f0e-6c1d-4f5b-9a63-0f6a4c1f3b11"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        for path in ME_ROUTES:
            assert (await c.get(path, headers=headers)).status_code == 404
        spec = (await c.get("/api/v1/openapi.json")).json()
        assert not [p for p in spec["paths"] if "/me/" in p]
        assert (await c.get("/api/v1/catalog/profile")).status_code == 200
    await app.state.engine.dispose()


def test_enabled_sandbox_logs_a_warning() -> None:
    records: list[logging.LogRecord] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    handler = Collect()
    logger = logging.getLogger("cupid_api.sandbox")
    logger.addHandler(handler)
    try:
        app = create_app(Settings(app_env="test", dev_sandbox_enabled=True))
    finally:
        logger.removeHandler(handler)
    del app
    assert any("NOT authentication" in r.getMessage() for r in records)


@pytest.mark.parametrize("env", ["staging", "production"])
async def test_me_routes_absent_outside_local_envs(env: str) -> None:
    app = create_app(Settings(app_env=env, database_url=PROD_DB, auth_token_secret=PROD_SECRET))
    headers = {"X-Dev-User-Id": "0b0c1f0e-6c1d-4f5b-9a63-0f6a4c1f3b11"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        for path in ME_ROUTES:
            assert (await c.get(path, headers=headers)).status_code == 404
        spec = (await c.get("/api/v1/openapi.json")).json()
        assert not [p for p in spec["paths"] if "/me/" in p]
        assert "MyProfile" not in spec["components"]["schemas"]
        assert (await c.get("/api/v1/catalog/profile")).status_code == 200
        assert "/api/v1/catalog/profile" in spec["paths"]
    await app.state.engine.dispose()


async def test_me_routes_present_with_explicit_opt_in(client: httpx.AsyncClient) -> None:
    spec = (await client.get("/api/v1/openapi.json")).json()
    assert "/api/v1/me/profile" in spec["paths"]
    assert "MyProfile" in spec["components"]["schemas"]
    for enum in ("Gender", "InterestId", "ValidationCode"):
        assert "enum" in spec["components"]["schemas"][enum]
