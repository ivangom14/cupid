import httpx
from fastapi import APIRouter, FastAPI
from pydantic import BaseModel

from cupid_api.core.config import Settings
from cupid_api.main import create_app


def _app_with_test_routes(settings: Settings) -> FastAPI:
    app = create_app(settings)
    router = APIRouter()

    class Body(BaseModel):
        age: int

    @router.post("/_t/validate")
    async def validate(body: Body) -> dict[str, int]:
        return {"age": body.age}

    @router.get("/_t/boom")
    async def boom() -> None:
        msg = "secret internal detail"
        raise RuntimeError(msg)

    app.include_router(router)
    return app


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    )


async def test_404_problem_json(client: httpx.AsyncClient) -> None:
    r = await client.get("/nope", headers={"X-Request-ID": "rid-404"})
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["type"] == "about:blank"
    assert body["title"] == "Not Found"
    assert body["status"] == 404
    assert body["instance"] == "/nope"
    assert body["requestId"] == "rid-404"
    assert "detail" in body


async def test_405_problem_json(client: httpx.AsyncClient) -> None:
    r = await client.post("/api/v1/health")
    assert r.status_code == 405
    assert r.json()["status"] == 405


async def test_validation_error_problem_json(test_settings: Settings) -> None:
    async with _client(_app_with_test_routes(test_settings)) as c:
        r = await c.post("/_t/validate", json={"age": "secret-value"})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["title"] == "Validation Error"
    assert body["errors"][0]["loc"] == ["body", "age"]
    assert "secret-value" not in r.text  # input is never echoed
    assert body["requestId"] == r.headers["x-request-id"]


async def test_unhandled_exception_hides_internals(test_settings: Settings) -> None:
    async with _client(_app_with_test_routes(test_settings)) as c:
        r = await c.get("/_t/boom")
    assert r.status_code == 500
    assert r.headers["content-type"].startswith("application/problem+json")
    assert "secret internal detail" not in r.text
    assert "Traceback" not in r.text
    assert r.json()["requestId"] == r.headers["x-request-id"]
