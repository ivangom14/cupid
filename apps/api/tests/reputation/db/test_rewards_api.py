"""HTTP surface of rewards and «Descubrir Cupidos»: roles, privacy, pagination, no writes."""

import uuid
from typing import Any

import pytest

from cupid_api.modules.reputation.application import processing
from tests.matchmaking.helpers import ApiUser, Bed, json_keys
from tests.reputation.db.helpers import rep_ctx, reward_policy, row, wins
from tests.reputation.db.test_api import FORBIDDEN_KEYS, _cupid_user, _delete, _put

pytestmark = pytest.mark.db

_GETS = (
    "/cupid/rewards",
    "/cupid/rewards/featured_frame",
    "/cupid/rewards/history",
    "/cupid/discover",
    f"/cupid/public/{uuid.uuid4()}",
)


async def _star(bed: Bed, name: str) -> ApiUser:
    user = await _cupid_user(bed, name)
    await wins(bed, user.id, 2)
    r = await _put(user, "/cupid/spotlight-participation", {"participate": True})
    assert r.status_code == 200, r.text
    return user


def _clean(payload: Any, *users: ApiUser) -> None:
    assert not (json_keys(payload) & FORBIDDEN_KEYS)
    assert not any(str(u.id) in str(payload) for u in users)


async def test_token_and_cupid_role_are_required(bed: Bed) -> None:
    for path in _GETS:
        assert (await bed.h.client.get(f"/api/v1{path}")).status_code == 401
    from tests.connections.factory import make_api_person

    plain = await make_api_person(
        bed, "plain@example.com", "Plain", gender="woman", genders=("man",)
    )
    for path in _GETS:
        r = await plain.get(path)
        assert (r.status_code, r.json()["code"]) == (403, "cupid_role_required"), path
    for path, body in (
        ("/cupid/rewards/seen", {"grantIds": [str(uuid.uuid4())]}),
        ("/cupid/spotlight-participation", {"participate": True}),
    ):
        assert (await _put(plain, path, body)).status_code == 403


async def test_overview_detail_history_and_seen(bed: Bed) -> None:
    reward_policy(bed)
    me, other = await _star(bed, "Ada"), await _star(bed, "Bea")
    body = (await me.get("/cupid/rewards")).json()
    assert body["catalogVersion"] == "rewards-1" and body["policyVersion"] == "rwd-1"
    assert next(i["id"] for i in body["items"]) == "featured_frame"
    assert len(body["items"]) == 5 and body["unlockedCount"] == 3
    detail = (await me.get("/cupid/rewards/level_spotlight")).json()
    assert detail["reward"]["state"] == "active" and len(detail["grants"]) == 1
    assert detail["grants"][0]["occurrence"] == "level-3"
    missing = await me.get("/cupid/rewards/nope")
    assert (missing.status_code, missing.json()["code"]) == (404, "reward_not_found")

    seen: list[str] = []
    cursor = ""
    for _ in range(3):
        page = (await me.get(f"/cupid/rewards/history?limit=1{cursor}")).json()
        seen += [g["id"] for g in page["items"]]
        cursor = f"&cursor={page['nextCursor']}"
    assert len(set(seen)) == 3 and page["nextCursor"] is None
    for bad in ("zzz", "OTk5OTk5OTk5OTk5OTk5OTk5OTk5OTk5OTk6MQ", "!!"):
        r = await me.get(f"/cupid/rewards/history?cursor={bad}")
        assert (r.status_code, r.json()["code"]) == (422, "invalid_cursor"), bad
    assert (await me.get("/cupid/rewards/history?limit=51")).status_code == 422

    theirs = (await other.get("/cupid/rewards")).json()["celebrate"][0]["id"]
    r = await _put(me, "/cupid/rewards/seen", {"grantIds": [theirs, str(uuid.uuid4())]})
    assert r.json() == {"acknowledged": 0}
    ids = [g["id"] for g in body["celebrate"]]
    assert (await _put(me, "/cupid/rewards/seen", {"grantIds": ids})).json()["acknowledged"] == 3
    assert (await _put(me, "/cupid/rewards/seen", {"grantIds": ids})).json()["acknowledged"] == 0
    assert (await me.get("/cupid/rewards")).json()["celebrate"] == []
    assert len((await other.get("/cupid/rewards")).json()["celebrate"]) == 3
    assert (await _put(me, "/cupid/rewards/seen", {"grantIds": []})).status_code == 422
    for payload in (body, detail, page, theirs):
        _clean(payload, me, other)


async def test_nothing_lets_a_client_grant_itself_anything(bed: Bed) -> None:
    me = await _cupid_user(bed)
    client, headers = bed.h.client, me.headers()
    for method, path in (
        ("POST", "/cupid/rewards"),
        ("PUT", "/cupid/rewards"),
        ("POST", "/cupid/rewards/featured_frame"),
        ("PUT", "/cupid/rewards/featured_frame"),
        ("DELETE", "/cupid/rewards/featured_frame"),
        ("POST", "/cupid/discover"),
        ("PUT", "/cupid/discover"),
    ):
        r = await client.request(method, f"/api/v1{path}", json={}, headers=headers)
        assert r.status_code == 405, (method, path)
    r = await _put(
        me,
        "/cupid/spotlight-participation",
        {"participate": True, "featuredNow": "featured", "slot": 1, "level": 6},
    )
    assert r.status_code == 200
    assert r.json() == {
        "participating": True,
        "eligibleSections": [],
        "featuredNow": None,
        "missing": ["reward"],
    }
    got = await row(bed, me.id)
    assert got.level == 1 and got.spotlight_opt_in
    assert await bed.scalar("SELECT count(*) FROM reputation_rewards") == 0


async def test_discover_and_public_card_over_http(bed: Bed) -> None:
    reward_policy(bed)
    ada, bea = await _star(bed, "Ada"), await _star(bed, "Bea")
    viewer = await _cupid_user(bed, "Vera")
    none = (await viewer.get("/cupid/discover")).json()
    assert none == {"available": False, "generatedAt": None, "nextRefreshAt": None, "sections": []}
    await processing.refresh_spotlight(bed.sm, rep_ctx(bed), bed.now, force=True)
    page = (await viewer.get("/cupid/discover")).json()
    assert page["available"] and len(page["sections"][0]["items"]) == 2
    handle = str((await row(bed, ada.id)).handle)
    card = (await viewer.get(f"/cupid/public/{handle}")).json()
    assert card["spotlight"] == "featured" and card["position"] is None
    assert card["recognitions"] == ["public_frame"] and card["badges"] and not card["isMe"]
    assert (await ada.get(f"/cupid/public/{handle}")).json()["isMe"]
    # A card only visible through the ranking.
    for user in (ada, bea):
        await _put(user, "/cupid/reputation/ranking-participation", {"participate": True})
        await _put(user, "/cupid/spotlight-participation", {"participate": False})
    await processing.refresh_ranking(bed.sm, rep_ctx(bed), bed.now, force=True)
    # Joining the ranking rotated the handle (C-02): the spotlight one no longer resolves.
    stale = await viewer.get(f"/cupid/public/{handle}")
    assert (stale.status_code, stale.json()["code"]) == (404, "cupid_not_found")
    handle = str((await row(bed, ada.id)).handle)
    ranked = (await viewer.get(f"/cupid/public/{handle}")).json()
    assert ranked["position"] == 1 and ranked["spotlight"] is None
    assert ranked["recognitions"] == ["public_frame"]
    old_route = (await viewer.get(f"/cupid/ranking/{handle}")).json()
    assert old_route["recognitions"] == ["public_frame"]
    await _put(ada, "/cupid/reputation/ranking-participation", {"participate": False})
    for wanted in (handle, str(uuid.uuid4())):
        r = await viewer.get(f"/cupid/public/{wanted}")
        assert (r.status_code, r.json()["code"]) == (404, "cupid_not_found")
    for payload in (page, card, ranked):
        _clean(payload, ada, bea, viewer)


async def test_deleting_the_account_erases_rewards_and_exposure(bed: Bed) -> None:
    reward_policy(bed)
    me = await _star(bed, "Ada")
    viewer = await _cupid_user(bed, "Vera")
    await processing.refresh_spotlight(bed.sm, rep_ctx(bed), bed.now, force=True)
    assert (await viewer.get("/cupid/discover")).json()["available"]
    await _delete(me)
    for table in ("reputation_rewards", "reputation_spotlight_entries"):
        sql = f"SELECT count(*) FROM {table} WHERE account_id = :a"
        assert await bed.scalar(sql, a=me.id) == 0, table
    assert not (await viewer.get("/cupid/discover")).json()["available"]


async def test_joining_the_ranking_always_rotates_the_handle(bed: Bed) -> None:
    """Review C-02: being opted in to «Descubrir» never keeps a handle a Cupid left behind."""
    me = await _star(bed, "Rita")
    first = (await row(bed, me.id)).handle
    assert (
        await _put(me, "/cupid/reputation/ranking-participation", {"participate": True})
    ).status_code == 200
    joined = (await row(bed, me.id)).handle
    await _put(me, "/cupid/reputation/ranking-participation", {"participate": False})
    await _put(me, "/cupid/reputation/ranking-participation", {"participate": True})
    rejoined = (await row(bed, me.id)).handle
    assert len({first, joined, rejoined}) == 3
