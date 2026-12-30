"""Review-2 harness: a production-equivalent app (app_env=production) over the real test DB."""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.core.config import Settings
from cupid_api.core.db import create_sessionmaker
from cupid_api.main import create_app
from cupid_api.modules.identity.infrastructure.email_senders import MemoryEmailSender
from tests.identity.conftest import TEST_DB, FakeClock
from tests.security.conftest import Harness

PROD_ORIGIN = "https://app.cupii.example"
PROD_WEB = {"X-Cupii-Client": "web", "Origin": PROD_ORIGIN}
PROD_SECRET = "p" * 48


def production_settings(**overrides: Any) -> Settings:
    """Strong-secret, SMTP+STARTTLS, Secure cookie, no sandbox: what a deployment must look like.

    Only the DB URL is swapped afterwards (the real production password is not the test one).
    """
    values: dict[str, Any] = {
        "app_env": "production",
        "database_url": SecretStr("postgresql+psycopg://cupid:Str0ng-db-pass-9@db.internal/cupid"),
        "auth_token_secret": SecretStr(PROD_SECRET),
        "email_backend": "smtp",
        "smtp_host": "smtp.example.com",
        "smtp_port": 587,
        "smtp_username": "mailer",
        "smtp_password": SecretStr("smtp-pass-123"),
        "smtp_starttls": True,
        "email_from": "cupii <no-reply@mail.cupii.app>",
        "cors_origins": [PROD_ORIGIN],
        "auth_cookie_secure": True,
    }
    values.update(overrides)
    return Settings(**values)


ProdFactory = Callable[..., Harness]


@pytest.fixture
async def make_prod() -> AsyncIterator[ProdFactory]:
    created: list[tuple[httpx.AsyncClient, Any, Any]] = []

    def factory(**overrides: Any) -> Harness:
        app = create_app(production_settings(**overrides))
        # Point the (never used) production engine to the test DB for the integration checks.
        unused = app.state.engine
        engine = create_async_engine(TEST_DB, poolclass=NullPool)
        app.state.sessionmaker = create_sessionmaker(engine)
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="https://api.cupii.example",
        )
        harness = Harness(app, client, FakeClock())
        harness.container.email = MemoryEmailSender()  # SMTP replaced; the sender is tested apart
        created.append((client, engine, unused))
        return harness

    yield factory
    for client, engine, unused in created:
        await client.aclose()
        await engine.dispose()
        await unused.dispose()
    await asyncio.sleep(0)
