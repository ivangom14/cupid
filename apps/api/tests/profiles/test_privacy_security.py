"""Phase 2 review: privacy, public/private separation, abuse resistance and role independence."""

import json
import logging
from typing import Any
from uuid import uuid4

import httpx
import pytest

USER_A = str(uuid4())
USER_B = str(uuid4())
BASICS = {"firstName": "Ana", "birthDate": "1995-06-15", "city": "Madrid", "gender": "woman"}
PHOTO = {"mimeType": "image/jpeg", "byteSize": 500000, "width": 800, "height": 1000}
PREFS = {"genders": ["man"], "ageMin": 28, "ageMax": 42, "maxDistanceKm": 50}
ABOUT = {"bio": "Secreto-bio-9", "interests": ["running"], "lifestyle": [], "traits": []}
PRIVATE_KEYS = {"birthDate", "gender", "preferences", "completeness", "roles", "version"}


def h(user: str = USER_A) -> dict[str, str]:
    return {"X-Dev-User-Id": user}


def _keys(node: Any) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


async def _complete(client: httpx.AsyncClient, user: str = USER_A) -> None:
    await client.patch(
        "/api/v1/me/profile",
        headers=h(user),
        json={"basics": BASICS, "about": ABOUT},
    )
    await client.post("/api/v1/me/photos", headers=h(user), json=PHOTO)
    await client.put("/api/v1/me/preferences", headers=h(user), json=PREFS)


async def test_preview_json_never_contains_private_fields(client: httpx.AsyncClient) -> None:
    await _complete(client)
    r = await client.get("/api/v1/me/profile/preview", headers=h())
    assert r.status_code == 200
    assert not (_keys(r.json()) & PRIVATE_KEYS)
    raw = r.text
    for secret in ("1995", "woman", "maxDistanceKm", "ageMin", "Madrid-exact"):
        assert secret not in raw


async def test_preview_openapi_schema_has_no_private_fields(client: httpx.AsyncClient) -> None:
    spec = (await client.get("/api/v1/openapi.json")).json()
    props = set(spec["components"]["schemas"]["PublicProfileView"]["properties"])
    assert not (props & PRIVATE_KEYS)
    photo_props = set(spec["components"]["schemas"]["PublicPhoto"]["properties"])
    assert not (photo_props & {"mimeType", "byteSize", "processingStatus", "moderationStatus"})


async def test_other_user_cannot_read_my_private_data(client: httpx.AsyncClient) -> None:
    await _complete(client)
    for path in (
        "/api/v1/me/profile",
        "/api/v1/me/profile/preview",
        "/api/v1/me/profile/completeness",
    ):
        r = await client.get(path, headers=h(USER_B))
        assert r.status_code == 404
        assert "Secreto-bio-9" not in r.text
        assert "woman" not in r.text
    mine = (await client.get("/api/v1/me/profile", headers=h())).json()
    assert mine["preferences"]["genders"] == ["man"]  # owner view keeps it
    # B deleting A's photo id must not touch A
    photo_id = mine["photos"][0]["id"]
    r = await client.delete(f"/api/v1/me/photos/{photo_id}", headers=h(USER_B))
    assert r.status_code == 404
    assert len((await client.get("/api/v1/me/profile", headers=h())).json()["photos"]) == 1


async def test_validation_errors_do_not_echo_user_input(client: httpx.AsyncClient) -> None:
    secret = "SECRETO-PII-123"
    r = await client.patch(
        "/api/v1/me/profile",
        headers=h(),
        json={"basics": {"firstName": secret + "!!", "birthDate": "1995-06-15"}},
    )
    assert r.status_code == 422
    assert secret not in r.text
    r = await client.patch(
        "/api/v1/me/profile", headers=h(), json={"basics": {"firstName": [secret]}}
    )
    assert r.status_code == 422
    assert secret not in r.text
    assert "Traceback" not in r.text and 'File "' not in r.text


async def test_malformed_json_is_problem_without_trace(client: httpx.AsyncClient) -> None:
    r = await client.patch(
        "/api/v1/me/profile",
        headers={**h(), "content-type": "application/json"},
        content=b'{"basics": SECRETO-PII-123',
    )
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
    assert "SECRETO-PII-123" not in r.text
    assert "Traceback" not in r.text


async def test_no_body_or_header_in_logs(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    await _complete(client)
    await client.patch("/api/v1/me/profile", headers=h(), json={"basics": {"firstName": "9"}})
    await client.get("/api/v1/me/profile/preview", headers=h())
    # logs from our own loggers (httpx client logs are the test client's, not the API's)
    api_logs = " ".join(
        json.dumps(r.__dict__, default=str)
        for r in caplog.records
        if r.name.startswith("cupid_api")
    )
    assert api_logs  # access log exists
    for secret in ("Secreto-bio-9", "1995-06-15", "Ana", USER_A, "woman"):
        assert secret not in api_logs


async def test_cupid_only_and_seeking_roles_are_independent(client: httpx.AsyncClient) -> None:
    await client.patch(
        "/api/v1/me/profile",
        headers=h(),
        json={"basics": {"firstName": "Ana", "birthDate": "1995-06-15"}},
    )
    r = await client.put("/api/v1/me/roles", headers=h(), json={"cupid": True, "seeking": False})
    body = r.json()
    assert body["roles"] == {"cupid": True, "seeking": False}
    assert body["completeness"]["cupidReady"] is True
    assert body["completeness"]["missingRequired"] == []  # solo Cupido: nada de perfil sentimental
    r = await client.put("/api/v1/me/roles", headers=h(), json={"cupid": True, "seeking": True})
    comp = r.json()["completeness"]
    assert comp["seekingReady"] is False
    assert {"city", "gender", "photo", "preference_genders"} <= set(comp["missingRequired"])
    r = await client.put("/api/v1/me/roles", headers=h(), json={"cupid": False, "seeking": True})
    assert r.status_code == 200  # solo «Busco pareja» es válido
    r = await client.put("/api/v1/me/roles", headers=h(), json={"cupid": False, "seeking": False})
    assert r.status_code == 422
    # el fallo no cambió los roles
    assert (await client.get("/api/v1/me/profile", headers=h())).json()["roles"] == {
        "cupid": False,
        "seeking": True,
    }


async def test_store_is_bounded_to_100_users(client: httpx.AsyncClient) -> None:
    first = str(uuid4())
    await client.put("/api/v1/me/roles", headers=h(first), json={"cupid": True, "seeking": False})
    for _ in range(100):
        await client.put(
            "/api/v1/me/roles", headers=h(str(uuid4())), json={"cupid": True, "seeking": False}
        )
    assert (await client.get("/api/v1/me/profile", headers=h(first))).status_code == 404


async def test_huge_inputs_are_rejected_and_not_stored(client: httpx.AsyncClient) -> None:
    r = await client.patch(
        "/api/v1/me/profile",
        headers=h(),
        json={"basics": {"firstName": "A" * 2_000_000, "birthDate": "1995-06-15"}},
    )
    assert r.status_code == 422
    assert len(r.content) < 2_000
    r = await client.patch(
        "/api/v1/me/profile", headers=h(), json={"about": {"bio": "x" * 2_000_000}}
    )
    assert r.status_code == 422
    assert (
        await client.get("/api/v1/me/profile", headers=h())
    ).status_code == 404  # nothing stored
    r = await client.post(
        "/api/v1/me/photos", headers=h(), json={**PHOTO, "byteSize": 10**30, "width": 10**30}
    )
    assert r.status_code == 422


async def test_huge_list_error_response_is_bounded(client: httpx.AsyncClient) -> None:
    r = await client.patch(
        "/api/v1/me/profile", headers=h(), json={"about": {"interests": ["zzz"] * 50_000}}
    )
    assert r.status_code == 422
    assert len(r.content) < 100_000


def _numbers(value: object) -> list[float]:
    """All numeric leaves of a JSON value (booleans excluded)."""
    if isinstance(value, bool):
        return []
    if isinstance(value, int | float):
        return [value]
    if isinstance(value, dict):
        return [n for v in value.values() for n in _numbers(v)]
    if isinstance(value, list):
        return [n for v in value for n in _numbers(v)]
    return []


async def test_preview_exposes_only_the_public_photo_crop(client: httpx.AsyncClient) -> None:
    await client.patch("/api/v1/me/profile", headers=h(), json={"basics": BASICS, "about": ABOUT})
    crop = {"x": 0.1, "y": 0.0, "width": 0.8, "height": 1.0}
    square = {**PHOTO, "width": 1000, "height": 1000, "crop": crop}
    await client.post("/api/v1/me/photos", headers=h(), json=square)
    await client.put(
        "/api/v1/me/preferences",
        headers=h(),
        json={"genders": [], "anyGender": True, "ageMin": 31, "ageMax": 47, "maxDistanceKm": 77},
    )
    preview = (await client.get("/api/v1/me/profile/preview", headers=h())).json()
    assert preview["photos"][0]["crop"] == crop
    assert not (_keys(preview) & (PRIVATE_KEYS | {"anyGender", "intent", "intents", "strict"}))
    for secret in ("anyGender", "ageMin", "ageMax", "maxDistanceKm", "preferences"):
        assert secret not in json.dumps(preview)
    # Valores numéricos sueltos (no subcadenas: un UUID aleatorio puede contener «77»).
    assert 77 not in _numbers(preview)
    assert set(preview["photos"][0]) == {"id", "position", "width", "height", "url", "crop"}


async def test_other_user_cannot_see_or_change_my_crop_or_preferences(
    client: httpx.AsyncClient,
) -> None:
    await _complete(client)
    photo = (await client.get("/api/v1/me/profile", headers=h())).json()["photos"][0]
    other = await client.get("/api/v1/me/profile", headers=h(USER_B))
    assert other.status_code == 404
    assert "anyGender" not in other.text
    r = await client.patch(
        f"/api/v1/me/photos/{photo['id']}",
        headers=h(USER_B),
        json={"crop": {"x": 0, "y": 0, "width": 1, "height": 1}},
    )
    assert r.status_code == 404
    mine = (await client.get("/api/v1/me/profile", headers=h())).json()
    assert mine["photos"][0]["crop"] is None


async def test_public_openapi_schemas_hide_preferences_and_expose_crop(
    client: httpx.AsyncClient,
) -> None:
    spec = (await client.get("/api/v1/openapi.json")).json()
    schemas = spec["components"]["schemas"]
    assert "crop" in schemas["PublicPhoto"]["properties"]
    assert "intent" not in schemas["PublicProfileView"]["properties"]
    for removed in ("StrictPreferences", "IntentOption", "RelationshipIntent"):
        assert removed not in schemas
