"""HTTP surface of matches, celebration, ending, «Mi impacto» and photos."""

import json
import uuid
from typing import Any

import pytest

from tests.connections.factory import Opp, api_pair, make_api_person, matches
from tests.connections.test_api_decisions import FORBIDDEN
from tests.matchmaking.helpers import WEBP, ApiUser, Bed, json_keys, write_photo_files

pytestmark = pytest.mark.db


def _body(decision: str = "interested") -> dict[str, str]:
    return {"decision": decision, "operationId": str(uuid.uuid4())}


def _op(op: uuid.UUID | None = None) -> dict[str, str]:
    return {"operationId": str(op or uuid.uuid4())}


async def _connected(bed: Bed) -> tuple[ApiUser, ApiUser, Opp, str]:
    ana, ben, opp = await api_pair(bed)
    await ana.post(f"/recommendations/{opp.rec[ana.id]}/decision", _body())
    r = await ben.post(f"/recommendations/{opp.rec[ben.id]}/decision", _body())
    assert r.status_code == 201 and r.json()["matchId"]
    return ana, ben, opp, str(r.json()["matchId"])


async def test_match_list_and_detail_show_the_other_person_only(bed: Bed) -> None:
    ana, ben, _opp, match_id = await _connected(bed)
    listed = (await ana.get("/matches")).json()
    [item] = listed["items"]
    assert item["id"] == match_id and item["status"] == "active" and item["celebrate"] is True
    assert item["person"]["firstName"] == "Ben" and "lastName" not in item["person"]
    assert item["person"]["photo"]["urls"]["full"].startswith("/api/v1/media/connections/matches/")
    detail = await ana.get(f"/matches/{match_id}")
    assert detail.status_code == 200
    doc = detail.json()
    assert doc["status"] == "active" and doc["chat"] == {"available": True}  # Phase 9
    assert doc["person"]["firstName"] == "Ben" and doc["person"]["photos"]
    labels = [sp["label"] for sp in doc["sparks"]]
    assert labels and "Viven cerca" not in labels
    assert "Vivís cerca" in labels  # the wording both people can read
    # Ben sees Ana, never himself.
    assert (await ben.get(f"/matches/{match_id}")).json()["person"]["firstName"] == "Ana"


async def test_a_stranger_gets_the_same_404_for_every_match_route(bed: Bed) -> None:
    _ana, _ben, _opp, match_id = await _connected(bed)
    zoe = await make_api_person(
        bed, "zoe@example.com", "Zoe", gender="woman", genders=("man",), cupid=True, seeking=False
    )
    unknown = str(uuid.uuid4())
    for target in (match_id, unknown):
        assert (await zoe.get(f"/matches/{target}")).status_code == 404
        assert (await zoe.post(f"/matches/{target}/celebrated")).status_code == 404
        assert (await zoe.post(f"/matches/{target}/end", _op())).status_code == 404
    a = await zoe.get(f"/matches/{match_id}")
    b = await zoe.get(f"/matches/{unknown}")
    assert a.json()["code"] == b.json()["code"] == "match_not_found"
    assert a.json()["detail"] == b.json()["detail"]
    assert (await zoe.get("/matches")).json()["items"] == []


async def test_celebrated_is_idempotent_and_personal(bed: Bed) -> None:
    ana, ben, _opp, match_id = await _connected(bed)
    for _ in range(2):
        assert (await ana.post(f"/matches/{match_id}/celebrated")).status_code == 204
    assert (await ana.get("/matches")).json()["items"][0]["celebrate"] is False
    assert (await ben.get("/matches")).json()["items"][0]["celebrate"] is True
    feed = (await ben.get("/recommendations")).json()
    assert feed["pendingCelebrations"] == 1
    assert (await ana.get("/recommendations")).json()["pendingCelebrations"] == 0


async def test_ending_is_idempotent_and_the_other_person_is_not_told_who(bed: Bed) -> None:
    ana, ben, _opp, match_id = await _connected(bed)
    op = uuid.uuid4()
    first = await ana.post(f"/matches/{match_id}/end", _op(op))
    assert first.status_code == 201 and first.json()["matchStatus"] == "ended"
    assert first.json()["kind"] == "end_match" and first.json()["matchId"] == match_id
    again = await ana.post(f"/matches/{match_id}/end", _op(op))
    assert again.status_code == 200 and again.json()["replayed"] is True
    assert (await ana.post(f"/matches/{match_id}/end", _op())).json()["replayed"] is False
    for who in (ana, ben):
        detail = (await who.get(f"/matches/{match_id}")).json()
        assert detail["status"] == "ended" and detail["person"] is None
        assert "endedBy" not in json_keys(detail) and detail["mediaExpiresAt"] is None
        assert (await who.get("/matches")).json()["items"] == []
    [row] = await matches(bed)
    assert row.ended_by == ana.id  # kept for audit, never exposed
    assert str(ana.id) not in json.dumps((await ben.get(f"/matches/{match_id}")).json())


async def test_the_connection_is_unavailable_while_an_account_is_disabled(bed: Bed) -> None:
    ana, ben, _opp, match_id = await _connected(bed)
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=ben.id)
    detail = await ana.get(f"/matches/{match_id}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "unavailable" and detail.json()["person"] is None
    assert (await ana.get("/matches")).json()["items"] == []
    await bed.sql("UPDATE accounts SET status = 'active' WHERE id = :a", a=ben.id)
    assert (await ana.get(f"/matches/{match_id}")).json()["status"] == "active"


async def test_match_photos_are_served_over_http_and_stop_when_ended(bed: Bed) -> None:
    ana, _ben, _opp, match_id = await _connected(bed)
    await write_photo_files(bed)
    url = (await ana.get(f"/matches/{match_id}")).json()["person"]["photos"][0]["urls"]["thumb"]
    r = await bed.h.client.get(url)  # no token: the signature is the capability
    assert r.status_code == 200 and r.content == WEBP + b"thumb"
    await ana.post(f"/matches/{match_id}/end", _op())
    assert (await bed.h.client.get(url)).status_code == 404


async def test_recommendation_photos_and_feed_shape(bed: Bed) -> None:
    ana, _ben, opp = await api_pair(bed)
    await write_photo_files(bed)
    feed = await ana.get("/recommendations")
    assert feed.status_code == 200, feed.text
    doc = feed.json()
    assert doc["eligibility"] == "ready" and len(doc["items"]) == 1
    item = doc["items"][0]
    assert item["id"] == str(opp.rec[ana.id]) and item["origin"] == "community"
    assert item["person"]["firstName"] == "Ben" and item["state"] == "pending"
    photo = await bed.h.client.get(item["person"]["photos"][0]["urls"]["full"])
    assert photo.status_code == 200 and photo.content == WEBP + b"full"
    assert not (json_keys(doc) & FORBIDDEN)


async def test_impact_is_only_for_cupids_and_only_aggregates(bed: Bed) -> None:
    ana, _ben, _opp = await api_pair(bed)
    no_role = await ana.get("/cupid/impact")
    assert no_role.status_code == 403 and no_role.json()["code"] == "cupid_role_required"
    cupid = await make_api_person(
        bed,
        "cupido2@example.com",
        "Cupido",
        gender="man",
        genders=("woman",),
        cupid=True,
        seeking=False,
    )
    r = await cupid.get("/cupid/impact")
    assert r.status_code == 200, r.text
    assert r.json() == {
        "evaluated": 0,
        "fits": 0,
        "supportedPairs": 0,
        "recommendations": 0,
        "connections": 0,
        "attributionVersion": "attr-1",
    }
    anonymous = await bed.h.client.get("/api/v1/cupid/impact")
    assert anonymous.status_code == 401


async def test_the_whole_json_of_a_connection_is_free_of_forbidden_fields(bed: Bed) -> None:
    ana, ben, _opp, match_id = await _connected(bed)
    docs: list[Any] = [
        (await ana.get("/matches")).json(),
        (await ana.get(f"/matches/{match_id}")).json(),
        (await ben.get(f"/matches/{match_id}")).json(),
    ]
    assert not ({k for d in docs for k in json_keys(d)} & FORBIDDEN)
    text = json.dumps(docs)
    assert str(ana.id) not in text and str(ben.id) not in text
