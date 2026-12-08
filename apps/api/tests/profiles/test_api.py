from typing import Any
from uuid import uuid4

import httpx

USER_A = str(uuid4())
USER_B = str(uuid4())


def h(user: str = USER_A) -> dict[str, str]:
    return {"X-Dev-User-Id": user}


BASICS = {"firstName": "Ana", "birthDate": "1995-06-15", "city": "Madrid", "gender": "woman"}
PHOTO = {"mimeType": "image/jpeg", "byteSize": 500000, "width": 800, "height": 1000}
PREFS = {"genders": ["man"], "ageMin": 28, "ageMax": 42, "maxDistanceKm": 50}


async def _photo(client: httpx.AsyncClient, user: str = USER_A) -> dict[str, Any]:
    r = await client.post("/api/v1/me/photos", json=PHOTO, headers=h(user))
    assert r.status_code == 201
    body: dict[str, Any] = r.json()
    return body


async def test_catalog_is_public(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/v1/catalog/profile")
    assert r.status_code == 200
    body = r.json()
    assert body["limits"]["photosMax"] == 6
    assert "open_to_options" in [i["id"] for i in body["intents"]]


async def test_requires_dev_user_header(client: httpx.AsyncClient) -> None:
    for headers in ({}, {"X-Dev-User-Id": "not-a-uuid"}):
        r = await client.get("/api/v1/me/profile", headers=headers)
        assert r.status_code == 401
        assert r.headers["content-type"].startswith("application/problem+json")
        assert r.json()["status"] == 401


async def test_profile_not_found_is_problem(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/v1/me/profile", headers=h())
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")


async def test_full_flow(client: httpx.AsyncClient) -> None:
    r = await client.patch(
        "/api/v1/me/profile",
        headers=h(),
        json={
            "basics": BASICS,
            "about": {"bio": " Hola ", "interests": ["running", "books", "wine"]},
            "intent": "long_term",
            "prompts": [{"questionId": "sunday", "answer": "Paseo"}],
        },
    )
    assert r.status_code == 200, r.text
    profile = r.json()
    assert profile["version"] == 1
    assert profile["basics"]["birthDate"] == "1995-06-15"
    assert profile["about"]["bio"] == "Hola"
    assert profile["ageVerified"] is False
    assert profile["declaredAge"] >= 30
    assert profile["roles"] == {"cupid": True, "seeking": False}
    assert profile["completeness"]["cupidReady"] is True

    assert (await client.get("/api/v1/me/profile", headers=h())).json()["id"] == profile["id"]

    r = await client.put("/api/v1/me/roles", headers=h(), json={"cupid": True, "seeking": True})
    assert r.json()["roles"]["seeking"] is True
    assert r.json()["completeness"]["missingRequired"] == ["photo", "preference_genders"]

    r = await client.put("/api/v1/me/preferences", headers=h(), json=PREFS)
    assert r.status_code == 200
    assert r.json()["preferences"]["strict"] == {"age": True, "distance": False, "intent": False}

    first = await _photo(client)
    second = await _photo(client)
    assert (first["position"], second["position"]) == (0, 1)
    assert first["processingStatus"] == "pending_upload"
    assert first["url"] is None

    r = await client.put(
        "/api/v1/me/photos/order",
        headers=h(),
        json={"photoIds": [second["id"], first["id"]]},
    )
    assert [p["id"] for p in r.json()["photos"]] == [second["id"], first["id"]]
    assert [p["position"] for p in r.json()["photos"]] == [0, 1]

    comp = (await client.get("/api/v1/me/profile/completeness", headers=h())).json()
    assert comp["seekingReady"] is True
    assert comp["missingRequired"] == []

    r = await client.delete(f"/api/v1/me/photos/{second['id']}", headers=h())
    assert r.status_code == 204
    photos = (await client.get("/api/v1/me/profile", headers=h())).json()["photos"]
    assert [(p["id"], p["position"]) for p in photos] == [(first["id"], 0)]
    assert (
        await client.delete(f"/api/v1/me/photos/{second['id']}", headers=h())
    ).status_code == 404

    preview = (await client.get("/api/v1/me/profile/preview", headers=h())).json()
    assert preview["firstName"] == "Ana"
    assert preview["city"] == "Madrid"
    assert preview["age"] == profile["declaredAge"]
    for private in ("birthDate", "gender", "preferences", "roles", "completeness"):
        assert private not in preview
    assert [p["id"] for p in preview["photos"]] == [first["id"]]


async def test_domain_errors_are_422_problem_with_codes(client: httpx.AsyncClient) -> None:
    r = await client.patch(
        "/api/v1/me/profile",
        headers=h(),
        json={
            "basics": {"firstName": "", "birthDate": "2999-01-01", "city": "M"},
            "about": {"interests": ["running", "chess"], "lifestyle": ["early_bird", "night_owl"]},
            "intent": "nope",
            "prompts": [{"questionId": "sunday", "answer": ""}],
        },
    )
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
    errors = {(e["field"], e["code"]) for e in r.json()["errors"]}
    assert errors == {
        ("basics.firstName", "required"),
        ("basics.birthDate", "future_date"),
        ("basics.city", "too_short"),
        ("about.interests[1]", "unknown_option"),
        ("about.lifestyle[1]", "exclusive_conflict"),
        ("intent", "unknown_option"),
        ("prompts[0].answer", "required"),
    }
    # Nothing was stored.
    assert (await client.get("/api/v1/me/profile", headers=h())).status_code == 404


async def test_both_roles_false_is_422(client: httpx.AsyncClient) -> None:
    r = await client.put("/api/v1/me/roles", headers=h(), json={"cupid": False, "seeking": False})
    assert r.status_code == 422
    assert r.json()["errors"] == [{"field": "roles", "code": "required"}]


async def test_preferences_and_photo_validation(client: httpx.AsyncClient) -> None:
    r = await client.put(
        "/api/v1/me/preferences", headers=h(), json={**PREFS, "ageMin": 50, "ageMax": 30}
    )
    assert r.status_code == 422
    assert r.json()["errors"] == [{"field": "preferences.ageMin", "code": "invalid_range"}]
    r = await client.post("/api/v1/me/photos", headers=h(), json={**PHOTO, "mimeType": "image/gif"})
    assert r.status_code == 422
    assert r.json()["errors"] == [{"field": "photo.mimeType", "code": "unsupported_type"}]


async def test_max_six_photos(client: httpx.AsyncClient) -> None:
    for _ in range(6):
        await _photo(client)
    r = await client.post("/api/v1/me/photos", headers=h(), json=PHOTO)
    assert r.status_code == 422
    assert r.json()["errors"] == [{"field": "photos", "code": "too_many"}]


async def test_photo_order_must_be_an_exact_permutation(client: httpx.AsyncClient) -> None:
    a = await _photo(client)
    b = await _photo(client)
    url = "/api/v1/me/photos/order"
    for ids in ([a["id"]], [a["id"], a["id"]], [a["id"], b["id"], str(uuid4())], []):
        r = await client.put(url, headers=h(), json={"photoIds": ids})
        assert r.status_code == 422, ids
        assert r.json()["errors"]
    dup = await client.put(url, headers=h(), json={"photoIds": [a["id"], a["id"]]})
    assert {(e["field"], e["code"]) for e in dup.json()["errors"]} == {("photoIds[1]", "duplicate")}
    missing = await client.put(url, headers=h(), json={"photoIds": [a["id"]]})
    assert missing.json()["errors"] == [{"field": "photoIds", "code": "required"}]
    unknown = await client.put(url, headers=h(), json={"photoIds": [a["id"], "zzz"]})
    assert unknown.json()["errors"] == [{"field": "photoIds[1]", "code": "unknown_option"}]


async def test_preview_requires_name_and_birth_date(client: httpx.AsyncClient) -> None:
    await client.put("/api/v1/me/roles", headers=h(), json={"cupid": True, "seeking": False})
    r = await client.get("/api/v1/me/profile/preview", headers=h())
    assert r.status_code == 422
    assert {e["field"] for e in r.json()["errors"]} == {"basics.firstName", "basics.birthDate"}


async def test_users_are_isolated(client: httpx.AsyncClient) -> None:
    await client.patch("/api/v1/me/profile", headers=h(USER_A), json={"basics": BASICS})
    assert (await client.get("/api/v1/me/profile", headers=h(USER_B))).status_code == 404
    other = {**BASICS, "firstName": "Luis"}
    await client.patch("/api/v1/me/profile", headers=h(USER_B), json={"basics": other})
    a = (await client.get("/api/v1/me/profile", headers=h(USER_A))).json()
    b = (await client.get("/api/v1/me/profile", headers=h(USER_B))).json()
    assert (a["basics"]["firstName"], b["basics"]["firstName"]) == ("Ana", "Luis")
    photo = await _photo(client, USER_A)
    assert (
        await client.delete(f"/api/v1/me/photos/{photo['id']}", headers=h(USER_B))
    ).status_code == 404


async def test_sections_replace_and_intent_can_be_cleared(client: httpx.AsyncClient) -> None:
    await client.patch(
        "/api/v1/me/profile",
        headers=h(),
        json={"basics": BASICS, "intent": "long_term", "about": {"bio": "x"}},
    )
    r = await client.patch("/api/v1/me/profile", headers=h(), json={"intent": None})
    assert r.json()["intent"] is None
    assert r.json()["about"]["bio"] == "x"  # untouched section
    r = await client.patch("/api/v1/me/profile", headers=h(), json={"about": {}})
    assert r.json()["about"]["bio"] == ""
    assert r.json()["basics"]["firstName"] == "Ana"


async def test_type_errors_use_generic_422(client: httpx.AsyncClient) -> None:
    r = await client.put("/api/v1/me/roles", headers=h(), json={"cupid": "maybe"})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
