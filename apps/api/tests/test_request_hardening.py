"""Phase 4 hardening (review D): body size limit (F-05) and no user data in error logs (F-06)."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import APIRouter, FastAPI, Request
from sqlalchemy.exc import IntegrityError

from cupid_api.core.config import Settings
from cupid_api.main import create_app

MARKER = "LEAK-MARKER-5512"


def _app(settings: Settings) -> FastAPI:
    app = create_app(settings.model_copy(update={"request_body_max_bytes": 2048}))
    router = APIRouter()

    @router.post("/_t/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"size": len(await request.body())}

    @router.get("/_t/db-error")
    async def db_error() -> None:
        orig = Exception(
            f"new row violates check constraint DETAIL: Failing row contains ({MARKER})"
        )
        raise IntegrityError("INSERT INTO profiles (bio) VALUES (%(bio)s)", {"bio": MARKER}, orig)

    app.include_router(router)
    return app


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    )


async def test_small_body_passes(test_settings: Settings) -> None:
    async with _client(_app(test_settings)) as c:
        r = await c.post("/_t/echo", content=b"x" * 2048)
    assert r.status_code == 200
    assert r.json() == {"size": 2048}


async def test_declared_oversized_body_is_413_problem(test_settings: Settings) -> None:
    async with _client(_app(test_settings)) as c:
        r = await c.post("/_t/echo", content=b"x" * 2049)
    assert r.status_code == 413
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["status"] == 413


async def test_streamed_oversized_body_without_length_is_413(test_settings: Settings) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(4):
            yield b"x" * 1024

    async with _client(_app(test_settings)) as c:
        r = await c.post("/_t/echo", content=chunks())
    assert r.status_code == 413


async def test_photo_content_route_is_exempt_from_the_json_limit(test_settings: Settings) -> None:
    # Unauthenticated: the photos route answers 401, not the generic 413 (it streams and enforces
    # its own, larger photo limit).
    async with _client(_app(test_settings)) as c:
        r = await c.put(
            "/api/v1/me/photos/00000000-0000-0000-0000-000000000000/content",
            content=b"x" * 4096,
            headers={"Content-Type": "image/jpeg"},
        )
    assert r.status_code != 413


async def test_database_errors_never_log_user_text(
    test_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    app = _app(test_settings)  # configures JSON logging to stdout
    async with _client(app) as c:
        r = await c.get("/_t/db-error")
    assert r.status_code == 500
    assert MARKER not in r.text
    out = capsys.readouterr().out
    assert "unhandled database error" in out  # the error is still logged (type, SQLSTATE, frames)
    assert MARKER not in out
