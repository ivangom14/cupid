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
    assert "intents" not in body
    limits = body["limits"]
    assert (limits["distanceStepKm"], limits["distanceSliderMinKm"]) == (5, 5)
    assert limits["photoAspect"] == 0.8
    assert "distanceOptionsKm" not in limits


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
    assert r.json()["preferences"] == {**PREFS, "anyGender": False}
    assert "intent" not in r.json()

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


async def test_sections_replace_independently(client: httpx.AsyncClient) -> None:
    await client.patch(
        "/api/v1/me/profile",
        headers=h(),
        json={"basics": BASICS, "about": {"bio": "x"}},
    )
    r = await client.patch("/api/v1/me/profile", headers=h(), json={"prompts": []})
    assert r.json()["about"]["bio"] == "x"  # untouched section
    r = await client.patch("/api/v1/me/profile", headers=h(), json={"about": {}})
    assert r.json()["about"]["bio"] == ""
    assert r.json()["basics"]["firstName"] == "Ana"


async def test_type_errors_use_generic_422(client: httpx.AsyncClient) -> None:
    r = await client.put("/api/v1/me/roles", headers=h(), json={"cupid": "maybe"})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")


async def test_any_gender_preferences(client: httpx.AsyncClient) -> None:
    await client.patch("/api/v1/me/profile", headers=h(), json={"basics": BASICS})
    ok = {**PREFS, "genders": [], "anyGender": True}
    r = await client.put("/api/v1/me/preferences", headers=h(), json=ok)
    assert r.status_code == 200
    assert r.json()["preferences"]["anyGender"] is True
    assert r.json()["preferences"]["genders"] == []
    r = await client.put(
        "/api/v1/me/preferences", headers=h(), json={**PREFS, "genders": ["man"], "anyGender": True}
    )
    assert r.status_code == 422
    assert r.json()["errors"] == [{"field": "preferences.genders", "code": "conflict"}]
    # the failed attempt changed nothing
    stored = (await client.get("/api/v1/me/profile", headers=h())).json()["preferences"]
    assert stored["anyGender"] is True


async def test_old_intent_fields_are_ignored_not_stored(client: httpx.AsyncClient) -> None:
    r = await client.patch(
        "/api/v1/me/profile", headers=h(), json={"basics": BASICS, "intent": "long_term"}
    )
    assert r.status_code == 200
    assert "intent" not in r.json()
    r = await client.put(
        "/api/v1/me/preferences",
        headers=h(),
        json={**PREFS, "intents": ["long_term"], "strict": {"age": True}},
    )
    assert r.status_code == 200
    assert set(r.json()["preferences"]) == {
        "genders",
        "anyGender",
        "ageMin",
        "ageMax",
        "maxDistanceKm",
    }


CROP = {"x": 0.1, "y": 0.0, "width": 0.8, "height": 1.0}  # 4:5 on a 1000x1000 image
SQUARE_PHOTO = {"mimeType": "image/jpeg", "byteSize": 500000, "width": 1000, "height": 1000}


async def test_photo_registration_with_crop(client: httpx.AsyncClient) -> None:
    r = await client.post("/api/v1/me/photos", headers=h(), json={**SQUARE_PHOTO, "crop": CROP})
    assert r.status_code == 201
    assert r.json()["crop"] == CROP
    plain = await client.post("/api/v1/me/photos", headers=h(), json=SQUARE_PHOTO)
    assert plain.json()["crop"] is None


async def test_photo_registration_rejects_bad_crops(client: httpx.AsyncClient) -> None:
    bad_ratio = {"x": 0, "y": 0, "width": 1, "height": 1}
    out_of_range = {"x": 0.3, "y": 0, "width": 0.8, "height": 1}
    for crop in (bad_ratio, out_of_range, {"x": 0, "y": 0, "width": 0, "height": 1}):
        r = await client.post("/api/v1/me/photos", headers=h(), json={**SQUARE_PHOTO, "crop": crop})
        assert r.status_code == 422, crop
        assert r.json()["errors"] == [{"field": "photo.crop", "code": "invalid_crop"}]


async def test_patch_photo_crop(client: httpx.AsyncClient) -> None:
    photo = (await client.post("/api/v1/me/photos", headers=h(), json=SQUARE_PHOTO)).json()
    url = f"/api/v1/me/photos/{photo['id']}"
    r = await client.patch(url, headers=h(), json={"crop": CROP})
    assert r.status_code == 200
    assert r.json()["id"] == photo["id"]
    assert r.json()["crop"] == CROP
    stored = (await client.get("/api/v1/me/profile", headers=h())).json()["photos"][0]
    assert stored["crop"] == CROP
    # the original image metadata is untouched (no double crop)
    assert (stored["width"], stored["height"]) == (1000, 1000)

    r = await client.patch(
        url, headers=h(), json={"crop": {"x": 0, "y": 0, "width": 1, "height": 1}}
    )
    assert r.status_code == 422
    assert r.json()["errors"] == [{"field": "photo.crop", "code": "invalid_crop"}]
    r = await client.patch(url, headers=h(), json={})
    assert r.status_code == 422
    assert (await client.get("/api/v1/me/profile", headers=h())).json()["photos"][0]["crop"] == CROP


async def test_patch_photo_crop_uses_the_photo_dimensions(client: httpx.AsyncClient) -> None:
    photo = (await client.post("/api/v1/me/photos", headers=h(), json=PHOTO)).json()  # 800x1000
    url = f"/api/v1/me/photos/{photo['id']}"
    assert (await client.patch(url, headers=h(), json={"crop": CROP})).status_code == 422
    full = {"x": 0, "y": 0, "width": 1, "height": 1}
    assert (await client.patch(url, headers=h(), json={"crop": full})).status_code == 200


async def test_patch_photo_crop_not_found_and_not_shared(client: httpx.AsyncClient) -> None:
    await client.patch("/api/v1/me/profile", headers=h(), json={"basics": BASICS})
    missing = f"/api/v1/me/photos/{uuid4()}"
    r = await client.patch(missing, headers=h(), json={"crop": CROP})
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    photo = (await client.post("/api/v1/me/photos", headers=h(), json=SQUARE_PHOTO)).json()
    r = await client.patch(
        f"/api/v1/me/photos/{photo['id']}", headers=h(USER_B), json={"crop": CROP}
    )
    assert r.status_code == 404
    assert (await client.get("/api/v1/me/profile", headers=h())).json()["photos"][0]["crop"] is None
    assert (
        await client.patch(f"/api/v1/me/photos/{photo['id']}", json={"crop": CROP})
    ).status_code == 401
