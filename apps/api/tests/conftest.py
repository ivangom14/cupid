from collections.abc import AsyncIterator, Callable

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr

from cupid_api.core.config import Settings
from cupid_api.main import create_app

BAD_DB_URL = "postgresql+psycopg://nobody:nopass@127.0.0.1:1/none"

ClientFactory = Callable[[Settings], httpx.AsyncClient]


@pytest.fixture
def test_settings() -> Settings:
    # The /me sandbox needs an explicit opt-in (ADR 0009); the shared test client enables it.
    return Settings(
        app_env="test", dev_sandbox_enabled=True, database_url=Settings().test_database_url
    )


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
