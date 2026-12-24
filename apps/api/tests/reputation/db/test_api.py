"""HTTP surface: authentication, roles, privacy of responses, feedback and account deletion."""

import uuid
from typing import Any

import pytest

from cupid_api.modules.reputation.application import processing
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.connections.factory import make_api_person, make_opp_between
from tests.identity.conftest import PASSWORD
from tests.matchmaking.helpers import ApiUser, Bed, json_keys
from tests.reputation.db.helpers import (
    easy_policy,
    ledger,
    outcome,
    process,
    recompute,
    rep_ctx,
    row,
)
from tests.safety.helpers import restrict

pytestmark = pytest.mark.db

FORBIDDEN_KEYS = {
    "accountId",
    "cupidId",
    "userId",
    "score",
    "mean",
    "band",
    "reciprocal",
    "mutualFeedback",
}


async def _cupid_user(bed: Bed, name: str = "Cira") -> ApiUser:
    return await make_api_person(
        bed, f"{name.lower()}@example.com", name, gender="woman", genders=("man",), seeking=False
    )


async def _put(user: ApiUser, path: str, body: Any) -> Any:
    return await user.bed.h.client.put(f"/api/v1{path}", json=body, headers=user.headers())


async def test_reading_needs_a_token_and_the_cupid_role(bed: Bed) -> None:
    for path in ("/cupid/reputation", "/cupid/badges", "/cupid/ranking"):
        assert (await bed.h.client.get(f"/api/v1{path}")).status_code == 401
    plain = await make_api_person(
        bed, "plain@example.com", "Plain", gender="woman", genders=("man",)
    )
    for path in ("/cupid/reputation", "/cupid/reputation/history", "/cupid/badges"):
        r = await plain.get(path)
        assert (r.status_code, r.json()["code"]) == (403, "cupid_role_required")
    r = await _put(plain, "/cupid/reputation/ranking-participation", {"participate": True})
    assert r.status_code == 403


async def test_a_suspended_account_is_refused(bed: Bed) -> None:
    me = await _cupid_user(bed)
    await restrict(bed, me.id, RestrictionKind.SUSPENSION)
    r = await me.get("/cupid/reputation")
    assert r.status_code in (401, 403)


async def test_my_routes_never_expose_ids_or_the_score(bed: Bed) -> None:
    me = await _cupid_user(bed)
    made = await outcome(bed, me.id, "match", messages="both")
    body = (await me.get("/cupid/reputation")).json()
    assert body["level"] == 1 and body["badgesEarned"] == 1
    assert body["recentBadges"][0]["id"] == "first_connection"
    assert body["stats"] == {"recommendations": 1, "connections": 1, "months": 1}
    assert body["progress"]["nextLevel"] == 2 and body["ranking"]["participating"] is False
    history = (await me.get("/cupid/reputation/history")).json()
    assert history["points"][0]["level"] == 1
    catalog = (await me.get("/cupid/badges")).json()
    assert len(catalog["items"]) == 11
    hidden = next(i for i in catalog["items"] if i["id"] == "connector")
    assert hidden["progress"] is None
    for payload in (body, history, catalog):
        assert not (json_keys(payload) & FORBIDDEN_KEYS)
        text = str(payload)
        assert str(me.id) not in text and str(made["low"]) not in text


async def test_the_client_cannot_write_level_or_badges(bed: Bed) -> None:
    me = await _cupid_user(bed)
    r = await _put(
        me,
        "/cupid/reputation/ranking-participation",
        {"participate": True, "level": 6, "badges": ["first_connection"], "score": 1},
    )
    assert r.status_code == 200, r.text
    got = await row(bed, me.id)
    assert got.level == 1 and got.ranking_opt_in
    assert await bed.scalar("SELECT count(*) FROM reputation_badges") == 0


async def test_participation_is_idempotent_and_rotates_the_handle(bed: Bed) -> None:
    me = await _cupid_user(bed)
    path = "/cupid/reputation/ranking-participation"
    await _put(me, path, {"participate": True})
    first = (await row(bed, me.id)).handle
    await _put(me, path, {"participate": True})
    assert (await row(bed, me.id)).handle == first
    await _put(me, path, {"participate": False})
    await _put(me, path, {"participate": True})
    assert (await row(bed, me.id)).handle != first
    assert [e.kind for e in await ledger(bed, me.id)] == [
        "ranking_joined",
        "ranking_left",
        "ranking_joined",
    ]


async def test_ranking_and_public_profile_over_http(bed: Bed) -> None:
    easy_policy(bed)
    users = [await _cupid_user(bed, n) for n in ("Ada", "Bea")]
    for user in users:
        for _ in range(3):
            await outcome(bed, user.id, "match")
        await _put(user, "/cupid/reputation/ranking-participation", {"participate": True})
    await processing.refresh_ranking(bed.sm, rep_ctx(bed), bed.now, force=True)
    page = (await users[0].get("/cupid/ranking?limit=1")).json()
    assert page["available"] and page["total"] == 2 and page["nextCursor"]
    rest = (await users[0].get(f"/cupid/ranking?limit=1&cursor={page['nextCursor']}")).json()
    assert rest["items"][0]["handle"] != page["items"][0]["handle"]
    assert (await users[0].get("/cupid/ranking?cursor=zzz")).status_code == 422
    public = (await users[0].get(f"/cupid/ranking/{rest['items'][0]['handle']}")).json()
    assert public["badges"] and public["position"] >= 1
    missing = await users[0].get(f"/cupid/ranking/{uuid.uuid4()}")
    assert (missing.status_code, missing.json()["code"]) == (404, "cupid_not_found")
    for payload in (page, rest, public):
        assert not (json_keys(payload) & FORBIDDEN_KEYS)
        assert not any(str(u.id) in str(payload) for u in users)


async def _match_with_cupid(bed: Bed) -> tuple[ApiUser, ApiUser, str, list[uuid.UUID]]:
    from tests.chat.helpers import decision

    ana = await make_api_person(bed, "ana@example.com", "Ana", gender="woman", genders=("man",))
    ben = await make_api_person(bed, "ben@example.com", "Ben", gender="man", genders=("woman",))
    opp = await make_opp_between(bed, ana.id, ben.id)
    await ana.post(f"/recommendations/{opp.rec[ana.id]}/decision", decision())
    r = await ben.post(f"/recommendations/{opp.rec[ben.id]}/decision", decision())
    return ana, ben, str(r.json()["matchId"]), opp.cupids


async def test_feedback_is_private_editable_and_queues_the_cupids(bed: Bed) -> None:
    ana, ben, match_id, cupids = await _match_with_cupid(bed)
    path = f"/matches/{match_id}/recommendation-feedback"
    assert (await ana.get(path)).json() == {"value": None, "updatedAt": None}
    await process(bed)
    r = await _put(ana, path, {"value": "positive", "side": "high"})
    assert r.status_code == 200 and r.json()["value"] == "positive"
    queued = {x.account_id for x in await bed.sql("SELECT account_id FROM reputation_dirty")}
    assert queued == set(cupids)
    assert (await _put(ana, path, {"value": "negative"})).json()["value"] == "negative"
    assert await bed.scalar("SELECT count(*) FROM reputation_feedback") == 1
    assert (await ben.get(path)).json()["value"] is None  # never the other person's answer
    assert (await _put(ana, path, {"value": "maybe"})).status_code == 422
    other = await make_api_person(bed, "eve@example.com", "Eve", gender="woman", genders=("man",))
    for target in (path, f"/matches/{uuid.uuid4()}/recommendation-feedback"):
        for resp in (await other.get(target), await _put(other, target, {"value": "positive"})):
            assert (resp.status_code, resp.json()["code"]) == (404, "match_not_found")
    await ben.post(f"/matches/{match_id}/end", {"operationId": str(uuid.uuid4())})
    for resp in (await ana.get(path), await _put(ana, path, {"value": "positive"})):
        assert (resp.status_code, resp.json()["code"]) == (410, "match_unavailable")


async def test_the_feedback_rate_limit(make_bed: Any) -> None:
    limited: Bed = make_bed(rate_limit_enabled=True)
    ana, _ben, match_id, _cupids = await _match_with_cupid(limited)
    path = f"/matches/{match_id}/recommendation-feedback"
    codes = [(await _put(ana, path, {"value": "positive"})).status_code for _ in range(22)]
    assert codes[:20] == [200] * 20 and codes[-1] == 429


async def _delete(user: ApiUser) -> None:
    r = await user.post("/account/deletion", {"password": PASSWORD, "confirm": "DELETE"})
    assert r.status_code in (200, 202), r.text


async def test_deleting_the_cupid_erases_everything_but_the_ledger(bed: Bed) -> None:
    easy_policy(bed)
    me = await _cupid_user(bed)
    await outcome(bed, me.id, "match")
    await outcome(bed, me.id, "match")
    await _put(me, "/cupid/reputation/ranking-participation", {"participate": True})
    await _delete(me)
    for table in (
        "cupid_reputation",
        "reputation_badges",
        "reputation_snapshots",
        "reputation_dirty",
        "reputation_anomalies",
    ):
        assert await bed.scalar(f"SELECT count(*) FROM {table}") == 0, table
    assert await ledger(bed, me.id)
    await process(bed)  # late events never bring them back
    assert await row(bed, me.id) is None


async def test_deleting_a_recommended_person_updates_the_cupids(bed: Bed) -> None:
    ana, ben, match_id, cupids = await _match_with_cupid(bed)
    await _put(ana, f"/matches/{match_id}/recommendation-feedback", {"value": "positive"})
    await process(bed)
    who = cupids[0]
    assert (await row(bed, who)).connections == 1
    await _delete(ana)
    assert await bed.scalar("SELECT count(*) FROM reputation_feedback") == 0
    queued = {x.account_id for x in await bed.sql("SELECT account_id FROM reputation_dirty")}
    assert set(cupids) <= queued
    await process(bed)
    # The match stays a historical fact for the Cupid.
    assert (await row(bed, who)).connections == 1
    await recompute(bed, who)
    assert ben
