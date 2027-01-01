import os

# Phase 13 (B-03): APP_ENV is mandatory. The suite runs as `test` unless a test says otherwise
# (set before importing the app module, which builds its default app at import time).
os.environ.setdefault("APP_ENV", "test")
# B-01: explicit evasion-guard keys so production-equivalent test apps boot (never real secrets).
os.environ.setdefault(
    "EVASION_HMAC_KEYS", '{"t1": "test-only-evasion-key-0123456789-abcdefghijklmnopqrstuv"}'
)
os.environ.setdefault("EVASION_HMAC_ACTIVE_VERSION", "t1")
# Phase 15: admin MFA key (32 zero-ish test bytes, base64url) and placeholder public contacts so
# staging/production-equivalent test apps boot. `.invalid` never resolves (RFC 2606).
os.environ.setdefault(
    "ADMIN_MFA_ENCRYPTION_KEYS", '{"m1": "dGVzdC1vbmx5LWFkbWluLW1mYS1rZXktMzJieXRlcyE"}'
)
os.environ.setdefault("ADMIN_MFA_ACTIVE_KEY_VERSION", "m1")
os.environ.setdefault("CONTACT_SAFETY_EMAIL", "seguridad@cupii.invalid")
os.environ.setdefault("CONTACT_PRIVACY_EMAIL", "privacidad@cupii.invalid")

from collections.abc import AsyncIterator, Callable

import httpx
import pytest
from dotenv import dotenv_values
from fastapi import FastAPI
from pydantic import SecretStr

from cupid_api.core.config import _ENV_FILE, Settings
from cupid_api.main import create_app
from tests.e2e.db_guard import database_guard_problem

# Hermetic settings: the developer's `apps/api/.env` (written by `make env`: random secret, Secure
# cookie, tailnet CORS) must not change what the tests assert. Only the test database location is
# taken from it, so a non-default PostgreSQL port keeps working.
_test_db_url = dotenv_values(_ENV_FILE).get("TEST_DATABASE_URL") if _ENV_FILE.exists() else None
if _test_db_url:
    os.environ.setdefault("TEST_DATABASE_URL", _test_db_url)
Settings.model_config["env_file"] = None

# Phase 13 (D-05): the suite wipes its database, so refuse (before anything connects) any that is
# not clearly a test database.
_db_problem = database_guard_problem(Settings(app_env="test").test_database_url.get_secret_value())
if _db_problem:
    pytest.exit(_db_problem, returncode=4)

BAD_DB_URL = "postgresql+psycopg://nobody:nopass@127.0.0.1:1/none"

ClientFactory = Callable[[Settings], httpx.AsyncClient]


@pytest.fixture
def test_settings() -> Settings:
    # The /me sandbox needs an explicit opt-in (ADR 0009); the shared test client enables it.
    return Settings(app_env="test", database_url=Settings().test_database_url)


@pytest.fixture
async def make_client() -> AsyncIterator[ClientFactory]:
    apps: list[FastAPI] = []
    clients: list[httpx.AsyncClient] = []

    def factory(settings: Settings) -> httpx.AsyncClient:
        app = create_app(settings)
        apps.append(app)
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        )
        clients.append(client)
        return client

    yield factory
    for client in clients:
        await client.aclose()
    for app in apps:
        await app.state.engine.dispose()


@pytest.fixture
def client(make_client: ClientFactory, test_settings: Settings) -> httpx.AsyncClient:
    return make_client(test_settings)


@pytest.fixture
def bad_db_client(make_client: ClientFactory) -> httpx.AsyncClient:
    return make_client(Settings(app_env="test", database_url=SecretStr(BAD_DB_URL)))
