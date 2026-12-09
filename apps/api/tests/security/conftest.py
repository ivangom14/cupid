"""Security suite harness: reuses the identity fixtures (real PostgreSQL, memory mail, fake clock)."""

from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.identity.conftest import (  # noqa: F401 - fixtures re-exported for this package
    ACCEPT,
    ORIGIN,
    OTHER_PASSWORD,
    PASSWORD,
    TEST_DB,
    WEB,
    Harness,
    HarnessFactory,
    clean_tables,
    h,
    make_harness,
    migrated_database,
)

__all__ = [
    "ACCEPT",
    "ORIGIN",
    "OTHER_PASSWORD",
    "PASSWORD",
    "WEB",
    "Harness",
    "HarnessFactory",
    "client_from",
    "sql",
]


async def sql(query: str, **params: Any) -> list[tuple[Any, ...]]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(query), params)
        rows = [tuple(r) for r in result.all()] if result.returns_rows else []
    await engine.dispose()
    return rows


def client_from(harness: Harness, ip: str) -> httpx.AsyncClient:
    """Another HTTP client against the same app that appears to come from `ip`."""
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(
            app=harness.app, client=(ip, 5000), raise_app_exceptions=False
        ),
        base_url="http://test",
    )


def shape(r: httpx.Response) -> tuple[int, dict[str, Any], list[tuple[str, str]]]:
    """Comparable view of a response: status, body without per-request ids, stable headers."""
    body = dict(r.json()) if r.content else {}
    body.pop("requestId", None)
    stable = sorted(
        (k, v)
        for k, v in r.headers.items()
        if k not in {"x-request-id", "date", "content-length", "server"}
    )
    return r.status_code, body, stable
