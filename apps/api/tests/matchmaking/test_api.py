"""`/cupid/assignments*` over HTTP: identity from the token only, 404 for others', 410 with codes,
privacy of the payload, rate limits, the test-only navigation."""

import json
import uuid
from datetime import date, timedelta
from typing import Any

import pytest

from cupid_api.core.config import Settings
from tests.matchmaking.helpers import Bed, json_keys, write_photo_files

pytestmark = pytest.mark.db

# Never present anywhere in a pair payload (contract §6).
FORBIDDEN_KEYS = {
    "email",
    "birthDate",
    "birth_date",
    "gender",
    "genders",
    "anyGender",
    "preferences",
    "ageMin",
    "ageMax",
    "maxDistanceKm",
    "distance",
    "distanceKm",
    "score",
    "bucket",
    "exposure",
    "accountId",
    "photoId",
    "storageKey",
    "latitude",
    "longitude",
    "location",
    "localityId",
    "cityId",
    "lastName",
    "surname",
    "revision",
    "pairId",
    "cupidId",
    "engineVersion",
}


async def _pool(bed: Bed, *, shared: bool = True) -> list[uuid.UUID]:
    people: list[uuid.UUID] = []
    for i in range(3):
        people.append(
            await bed.person(
                f"Ana{i}",
                born=date(1992, 1, 1 + i),
                interests=("running", "books") if shared else ("yoga" if i == 0 else "wine",),
                lifestyle=("early_bird",) if shared else (),
                traits=("curiosity",) if shared else (),
            )
        )
        people.append(
            await bed.person(
                f"Beto{i}",
                gender="man",
                genders=("woman",),
                born=date(1991, 1, 1 + i),
                interests=("running", "books") if shared else ("cinema" if False else "guitar",),
                lifestyle=("early_bird",) if shared else (),
                traits=("curiosity",) if shared else (),
            )
        )
    await bed.generate(max_seeds=50)
    return people


async def test_authentication_is_required_and_dev_header_is_ignored(bed: Bed) -> None:
    anon = await bed.h.client.get("/api/v1/cupid/assignments")
    assert anon.status_code == 401
    victim = await bed.person("Victima", seeking=False, index=False)
    spoofed = await bed.h.client.get(
        "/api/v1/cupid/assignments", headers={"X-Dev-User-Id": str(victim)}
    )
    assert spoofed.status_code == 401
    cupid = await bed.api_user()
    await _pool(bed)
    r = await bed.h.client.post(
        "/api/v1/cupid/assignments",
        json={"want": 1},
        headers={**cupid.headers(), "X-Dev-User-Id": str(victim)},
    )
    assert r.status_code == 200
    # The assignment belongs to the token's account, never to the spoofed id.
    assert await bed.assignments(victim) == []
    assert len(await bed.assignments(cupid.id)) == 1


async def test_empty_state_and_batch_shape(bed: Bed) -> None:
    cupid = await bed.api_user()
    r = await cupid.get("/cupid/assignments")
    assert r.status_code == 200
    assert r.json() == {"items": [], "exhausted": False, "previewNavigation": True, "maxOpen": 3}
    r = await cupid.request(2)
    assert r.status_code == 200 and r.json()["items"] == [] and r.json()["exhausted"] is True


async def test_top_up_returns_pairs_without_private_data(bed: Bed) -> None:
    people = await _pool(bed)
    await write_photo_files(bed)
    cupid = await bed.api_user()
    r = await cupid.request(2)
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["items"]) == 2 and body["exhausted"] is False and body["maxOpen"] == 3
    keys = json_keys(body)
    assert not (keys & FORBIDDEN_KEYS), keys & FORBIDDEN_KEYS
    text = json.dumps(body)
    for person in people:  # no account id, no e-mail leaks anywhere in the document
        assert str(person) not in text
    assert "@example.com" not in text
    item = body["items"][0]
    assert set(item) == {
        "id",
        "status",
        "assignedAt",
        "expiresAt",
        "viewedAt",
        "first",
        "second",
        "sparks",
        "mediaExpiresAt",
    }
    assert item["status"] == "assigned" and item["viewedAt"] is None
    assert {item["first"]["slot"], item["second"]["slot"]} == {"first", "second"}
    for member in (item["first"], item["second"]):
        assert set(member) == {
            "slot",
            "firstName",
            "age",
            "city",
            "occupation",
            "bio",
            "interests",
            "lifestyle",
            "traits",
            "prompts",
            "photos",
        }
        assert member["city"] == "Madrid" and isinstance(member["age"], int)
        assert member["photos"] and set(member["photos"][0]) == {
            "position",
            "width",
            "height",
            "crop",
            "urls",
        }
    kinds = {s["kind"] for s in item["sparks"]}
    assert kinds == {"interest", "lifestyle", "trait"}  # at most 4: 2 interests + 1 + 1
    assert len(item["sparks"]) == 4
    assert len([s for s in item["sparks"] if s["kind"] == "interest"]) == 2


async def test_nearby_spark_has_no_catalog_id(bed: Bed) -> None:
    await bed.person("Ana", interests=("yoga",))
    await bed.person("Beto", gender="man", genders=("woman",), interests=("yoga", "guitar"))
    await bed.generate()
    cupid = await bed.api_user()
    sparks = (await cupid.request(1)).json()["items"][0]["sparks"]
    assert [(x["kind"], x["id"]) for x in sparks] == [("interest", "yoga"), ("nearby", None)]
    assert sparks[1]["label"] == "Viven cerca"


async def test_no_sparks_when_nothing_is_shared(bed: Bed) -> None:
    await bed.person("Ana", interests=("yoga",), city="28065")
    await bed.person(
        "Beto", gender="man", genders=("woman",), interests=("guitar",), city="45161", km=60
    )
    await bed.sql("UPDATE search_preferences SET max_distance_km = 60")
    await bed.refresh(bed.people["Ana"])
    await bed.refresh(bed.people["Beto"])
    await bed.generate()
    cupid = await bed.api_user()
    body = (await cupid.request(1)).json()
    assert len(body["items"]) == 1 and body["items"][0]["sparks"] == []  # natural empty state


async def test_repeating_the_request_keeps_the_same_assignments_in_the_same_order(
    bed: Bed,
) -> None:
    """The pair on screen must not change after a reload: POST, POST again and GET agree."""
    await _pool(bed)
    cupid = await bed.api_user()
    first = [i["id"] for i in (await cupid.request(3)).json()["items"]]
    assert len(first) == 3
    again = [i["id"] for i in (await cupid.request(3)).json()["items"]]
    listed = [i["id"] for i in (await cupid.get("/cupid/assignments")).json()["items"]]
    assert again == first and listed == first


async def test_get_view_and_idempotency(bed: Bed) -> None:
    await _pool(bed)
    cupid = await bed.api_user()
    item = (await cupid.request(1)).json()["items"][0]
    one = await cupid.get(f"/cupid/assignments/{item['id']}")
    assert one.status_code == 200 and one.json()["id"] == item["id"]
    first = await cupid.post(f"/cupid/assignments/{item['id']}/view")
    again = await cupid.post(f"/cupid/assignments/{item['id']}/view")
    assert first.status_code == again.status_code == 200
    assert (
        first.json()["status"] == "viewed" and first.json()["viewedAt"] == again.json()["viewedAt"]
    )
    assert (
        await bed.scalar("SELECT sum(viewed) FROM matchmaking_exposure") == 2
    )  # one pair, 2 people
    listed = (await cupid.get("/cupid/assignments")).json()["items"]
    assert [i["status"] for i in listed if i["id"] == item["id"]] == ["viewed"]


async def test_other_peoples_and_unknown_assignments_are_the_same_404(bed: Bed) -> None:
    await _pool(bed)
    mine = await bed.api_user("uno@example.com", "Uno")
    theirs = await bed.api_user("dos@example.com", "Dos")
    target = (await theirs.request(1)).json()["items"][0]["id"]
    for path in ("", "/view", "/preview-skip"):
        foreign = await (mine.get if path == "" else mine.post)(
            f"/cupid/assignments/{target}{path}"
        )
        unknown = await (mine.get if path == "" else mine.post)(
            f"/cupid/assignments/{uuid.uuid4()}{path}"
        )
        assert foreign.status_code == unknown.status_code == 404
        f, u = foreign.json(), unknown.json()
        assert f["code"] == u["code"] == "assignment_not_found"
        assert (f["detail"], f["title"], f["type"]) == (u["detail"], u["title"], u["type"])
    still = await theirs.get(f"/cupid/assignments/{target}")
    assert still.status_code == 200  # nothing happened to the owner's assignment


async def test_cupid_role_is_required(bed: Bed) -> None:
    await _pool(bed)
    user = await bed.api_user()
    await bed.sql(
        "UPDATE profiles SET is_cupid = false, is_seeking = true WHERE account_id = :a", a=user.id
    )
    for r in (await user.get("/cupid/assignments"), await user.request(1)):
        assert r.status_code == 403 and r.json()["code"] == "cupid_role_required"


async def test_expired_and_unavailable_are_410_with_codes(bed: Bed) -> None:
    people = await _pool(bed)
    cupid = await bed.api_user()
    items = (await cupid.request(2)).json()["items"]
    expired_id, doomed_id = items[0]["id"], items[1]["id"]
    # A member is disabled out of band (no event published): delivery revalidates.
    pair = await bed.sql(
        "SELECT p.account_low, p.account_high FROM matchmaking_assignments a JOIN matchmaking_pairs p"
        " ON p.id = a.pair_id WHERE a.id = :a",
        a=doomed_id,
    )
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=pair[0].account_low)
    gone = await cupid.get(f"/cupid/assignments/{doomed_id}")
    assert gone.status_code == 410 and gone.json()["code"] == "assignment_unavailable"
    await bed.sql(
        "UPDATE matchmaking_assignments SET expires_at = :t WHERE id = :a",
        t=bed.now - timedelta(minutes=1),
        a=expired_id,
    )
    late = await cupid.get(f"/cupid/assignments/{expired_id}")
    assert late.status_code == 410 and late.json()["code"] == "assignment_expired"
    late_view = await cupid.post(f"/cupid/assignments/{expired_id}/view")
    assert late_view.status_code == 410 and late_view.json()["code"] == "assignment_expired"
    assert people


async def test_preview_skip_closes_without_evaluating_and_can_be_disabled(bed: Bed) -> None:
    await _pool(bed)
    cupid = await bed.api_user()
    batch = (await cupid.request(2)).json()
    assert batch["previewNavigation"] is True
    first, second = batch["items"][0]["id"], batch["items"][1]["id"]
    skipped = await cupid.post(f"/cupid/assignments/{first}/preview-skip")
    assert skipped.status_code == 204 and skipped.content == b""
    assert (await cupid.get(f"/cupid/assignments/{first}")).status_code == 404  # released: gone
    assert [r.status for r in await bed.assignments(cupid.id)].count("released") == 1
    assert (
        await bed.scalar("SELECT count(*) FROM matchmaking_assignments WHERE status = 'completed'")
        == 0
    )
    bed.ctx.settings.matchmaking_preview_navigation = False
    refused = await cupid.post(f"/cupid/assignments/{second}/preview-skip")
    assert refused.status_code == 403 and refused.json()["code"] == "preview_navigation_disabled"
    assert (await cupid.get("/cupid/assignments")).json()["previewNavigation"] is False
    assert (await cupid.get(f"/cupid/assignments/{second}")).status_code == 200  # untouched


def test_preview_navigation_can_never_be_enabled_in_production() -> None:
    assert Settings(app_env="development").preview_navigation is True
    assert Settings(app_env="test").preview_navigation is True
    assert (
        Settings(app_env="development", matchmaking_preview_navigation=False).preview_navigation
        is False
    )
    with pytest.raises(ValueError, match="PREVIEW_NAVIGATION"):
        Settings(
            app_env="production",
            matchmaking_preview_navigation=True,
            database_url="postgresql+psycopg://u:a-strong-password-1@db/x",
            auth_token_secret="s" * 40,
            email_backend="smtp",
            smtp_starttls=True,
            password_hash_memory_cost_kib=65536,
            media_root="/var/lib/cupii",
        )


async def test_bodies_are_validated(bed: Bed) -> None:
    cupid = await bed.api_user()
    for body in ({"want": 0}, {"want": 6}, {"want": 2, "cupidId": str(cupid.id)}, {"want": "x"}):
        r = await cupid.post("/cupid/assignments", body)
        assert r.status_code == 422, body
    assert (await cupid.get("/cupid/assignments/not-a-uuid")).status_code == 422


async def test_rate_limits_answer_429_with_retry_after(make_bed: Any) -> None:
    bed: Bed = make_bed(rate_limit_enabled=True)
    cupid = await bed.api_user()
    statuses = [(await cupid.request(1)).status_code for _ in range(21)]
    assert statuses[:20] == [200] * 20 and statuses[20] == 429
    r = await cupid.request(1)
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"
    assert r.json()["retryAfterSeconds"] >= 1 and int(r.headers["Retry-After"]) >= 1
    # GET has its own, higher budget: not exhausted by the POSTs.
    assert (await cupid.get("/cupid/assignments")).status_code == 200
    other = await bed.api_user("otra@example.com", "Otra")
    assert (await other.request(1)).status_code == 200  # per account, not global
