import httpx
import pytest


async def test_liveness(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {
        "status": "ok",
        "service": "cupii-api",
        "version": "0.1.0",
        "environment": "test",
    }


@pytest.mark.db
async def test_readiness_ok(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/v1/health/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "checks": {"database": "ok"}, "jobs": {}}


async def test_readiness_unavailable_without_leaking_details(
    bad_db_client: httpx.AsyncClient,
) -> None:
    r = await bad_db_client.get("/api/v1/health/ready")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable", "checks": {"database": "unavailable"}, "jobs": {}}
    assert "nopass" not in r.text
    assert "127.0.0.1" not in r.text
