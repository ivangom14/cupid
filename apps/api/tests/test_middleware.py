import io
import json
import logging
import uuid

import httpx
import pytest

from cupid_api.core.logging import JsonFormatter


async def test_request_id_generated(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/v1/health")
    uuid.UUID(r.headers["x-request-id"])


async def test_request_id_propagated(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/v1/health", headers={"X-Request-ID": "abc-123_X.y"})
    assert r.headers["x-request-id"] == "abc-123_X.y"


@pytest.mark.parametrize("bad", ["has space", "a" * 65, "semi;colon", "<script>"])
async def test_invalid_request_id_replaced(client: httpx.AsyncClient, bad: str) -> None:
    r = await client.get("/api/v1/health", headers={"X-Request-ID": bad})
    assert r.headers["x-request-id"] != bad
    uuid.UUID(r.headers["x-request-id"])


async def test_security_headers(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/v1/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"


async def test_cors_allows_expo_web(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/v1/health", headers={"Origin": "http://localhost:8081"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:8081"


async def test_access_log_is_json_with_request_id(client: httpx.AsyncClient) -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    access = logging.getLogger("cupid_api.access")
    access.addHandler(handler)
    access.setLevel(logging.INFO)
    try:
        await client.get("/api/v1/health", headers={"X-Request-ID": "rid-42"})
    finally:
        access.removeHandler(handler)
    entry = json.loads(stream.getvalue().strip().splitlines()[-1])
    assert entry["request_id"] == "rid-42"
    assert entry["message"] == "request"
    assert entry["method"] == "GET"
    assert entry["path"] == "/api/v1/health"
    assert entry["status"] == 200
    assert isinstance(entry["duration_ms"], int | float)
    assert entry["level"] == "INFO"
