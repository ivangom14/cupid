from typing import Any

import httpx
from pydantic import SecretStr

from cupid_api.core.config import Settings
from cupid_api.main import create_app

PROD_DB = "postgresql+psycopg://cupid:S0me-Strong-Secret@db.internal:5432/cupid"


async def _spec(client: httpx.AsyncClient) -> dict[str, Any]:
    r = await client.get("/api/v1/openapi.json")
    assert r.status_code == 200
    spec: dict[str, Any] = r.json()
    return spec


async def test_openapi_contract(client: httpx.AsyncClient) -> None:
    spec = await _spec(client)
    assert spec["info"]["title"] == "cupii API"
    assert spec["info"]["version"] == "0.1.0"
    assert "/api/v1/health" in spec["paths"]
    assert "/api/v1/health/ready" in spec["paths"]
    schemas = spec["components"]["schemas"]
    assert set(schemas["LivenessResponse"]["properties"]) == {
        "status",
        "service",
        "version",
        "environment",
    }
    assert set(schemas["ReadinessResponse"]["properties"]) == {"status", "checks", "jobs"}
    assert set(schemas["ReadinessChecks"]["properties"]) == {"database"}
    ready = spec["paths"]["/api/v1/health/ready"]["get"]["responses"]
    assert {"200", "503"} <= set(ready)


async def test_docs_available_outside_production(client: httpx.AsyncClient) -> None:
    assert (await client.get("/docs")).status_code == 200
    assert (await client.get("/redoc")).status_code == 200


async def test_docs_disabled_in_production() -> None:
    settings = Settings(
        app_env="production",
        database_url=SecretStr(PROD_DB),
        auth_token_secret=SecretStr("prod-secret-for-tests-0123456789-abcdefghijklmnop"),
        email_from="cupii <no-reply@mail.cupii.app>",
    )
    app = create_app(settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        assert (await c.get("/docs")).status_code == 404
        assert (await c.get("/redoc")).status_code == 404
        # B-04: the schema is not published in production either.
        assert (await c.get("/api/v1/openapi.json")).status_code == 404
    await app.state.engine.dispose()
