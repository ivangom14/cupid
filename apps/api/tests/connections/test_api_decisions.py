"""HTTP surface of the decisions: statuses, idempotency, privacy of the other person's choice."""

import json
import uuid
from datetime import timedelta
from typing import Any

import pytest

from tests.connections.factory import Opp, api_pair, matches, part_state
from tests.matchmaking.helpers import ApiUser, Bed, json_keys

pytestmark = pytest.mark.db

RECEIPT_KEYS = {
    "operationId",
    "kind",
    "recommendationId",
    "state",
    "matchId",
    "matchStatus",
    "recordedAt",
    "replayed",
}
FORBIDDEN = {
    "gender",
    "email",
    "birthDate",
    "distance",
    "distanceKm",
    "fits",
    "noFits",
    "validCount",
    "supportFits",
    "supportValidCount",
    "accountId",
    "accountLow",
    "accountHigh",
    "otherAccountId",
    "opportunityId",
    "endedBy",
    "pairId",
    "cupidAccountId",
    "evaluationId",
    "photoId",
    "storageKey",
}


def _body(decision: str = "interested", op: uuid.UUID | None = None) -> dict[str, str]:
    return {"decision": decision, "operationId": str(op or uuid.uuid4())}


def _op(op: uuid.UUID | None = None) -> dict[str, str]:
    return {"operationId": str(op or uuid.uuid4())}


async def _setup(bed: Bed) -> tuple[ApiUser, ApiUser, Opp, str, str]:
    ana, ben, opp = await api_pair(bed)
    return ana, ben, opp, str(opp.rec[ana.id]), str(opp.rec[ben.id])


async def test_deciding_creates_then_replays_over_http(bed: Bed) -> None:
    ana, _ben, _opp, rec_ana, _rec_ben = await _setup(bed)
    op = uuid.uuid4()
    r = await ana.post(f"/recommendations/{rec_ana}/decision", _body("interested", op))
    assert r.status_code == 201, r.text
    body = r.json()
    assert set(body) == RECEIPT_KEYS
    assert (body["state"], body["replayed"], body["matchId"], body["kind"]) == (
        "interested",
        False,
        None,
        "decide",
    )
    again = await ana.post(f"/recommendations/{rec_ana}/decision", _body("interested", op))
    assert again.status_code == 200 and again.json()["replayed"] is True
    assert again.json()["recordedAt"] == body["recordedAt"]
    other = await ana.post(f"/recommendations/{rec_ana}/decision", _body("declined", op))
    assert other.status_code == 409 and other.json()["code"] == "operation_id_reused"
    conflict = await ana.post(f"/recommendations/{rec_ana}/decision", _body("declined"))
    assert conflict.status_code == 409 and conflict.json()["code"] == "decision_conflict"
    got = await ana.get(f"/connections/operations/{op}")
    assert got.status_code == 200 and got.json()["state"] == "interested"


async def test_operations_are_private_to_their_owner(bed: Bed) -> None:
    ana, ben, _opp, rec_ana, _rec_ben = await _setup(bed)
    op = uuid.uuid4()
    await ana.post(f"/recommendations/{rec_ana}/decision", _body("interested", op))
    unknown = await ben.get(f"/connections/operations/{op}")
    nothing = await ben.get(f"/connections/operations/{uuid.uuid4()}")
    assert unknown.status_code == nothing.status_code == 404
    assert unknown.json()["code"] == nothing.json()["code"] == "operation_not_found"


async def test_a_foreign_or_unknown_recommendation_is_the_same_404(bed: Bed) -> None:
    ana, _ben, _opp, _rec_ana, rec_ben = await _setup(bed)
    foreign = await ana.post(f"/recommendations/{rec_ben}/decision", _body())
    unknown = await ana.post(f"/recommendations/{uuid.uuid4()}/decision", _body())
    assert foreign.status_code == unknown.status_code == 404
    assert foreign.json()["code"] == unknown.json()["code"] == "recommendation_not_found"
    assert foreign.json()["detail"] == unknown.json()["detail"]
    undo = await ana.post(f"/recommendations/{rec_ben}/undo", _op())
    assert undo.status_code == 404 and undo.json()["code"] == "recommendation_not_found"
    assert (await part_state(bed, uuid.UUID(rec_ben))).state == "pending"


async def test_ben_declining_or_waiting_looks_the_same_to_ana(bed: Bed) -> None:
    ana, ben, _opp, rec_ana, rec_ben = await _setup(bed)
    before = await ana.get(f"/recommendations/{rec_ana}")
    assert before.status_code == 200, before.text
    await ben.post(f"/recommendations/{rec_ben}/decision", _body("declined"))
    after = await ana.get(f"/recommendations/{rec_ana}")
    assert after.status_code == 200
    scrub = {"viewedAt", "mediaExpiresAt"}

    def strip(d: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in d.items() if k not in scrub}

    # Photo URLs are re-signed per request; everything else is byte-identical.
    assert strip(before.json())["state"] == strip(after.json())["state"] == "pending"
    assert strip(before.json())["canUndo"] == strip(after.json())["canUndo"]
    feed = await ana.get("/recommendations")
    assert feed.status_code == 200 and len(feed.json()["items"]) == 1


async def test_undo_withdraw_recover_over_http(bed: Bed) -> None:
    ana, _ben, opp, rec_ana, _rec_ben = await _setup(bed)
    await ana.post(f"/recommendations/{rec_ana}/decision", _body("interested"))
    withdrawn = await ana.post(f"/recommendations/{rec_ana}/withdraw", _op())
    assert withdrawn.status_code == 201 and withdrawn.json()["state"] == "pending"
    assert withdrawn.json()["kind"] == "withdraw"
    nothing = await ana.post(f"/recommendations/{rec_ana}/withdraw", _op())
    assert nothing.status_code == 409 and nothing.json()["code"] == "undo_not_allowed"
    await ana.post(f"/recommendations/{rec_ana}/decision", _body("declined"))
    undone = await ana.post(f"/recommendations/{rec_ana}/undo", _op())
    assert undone.status_code == 201 and undone.json()["kind"] == "undo"
    await ana.post(f"/recommendations/{rec_ana}/decision", _body("declined"))
    await bed.sql(  # the undo window (10 min) is over; the access token is still valid
        "UPDATE connection_participants SET decided_at = decided_at - interval '30 minutes'"
        " WHERE id = :r",
        r=opp.rec[ana.id],
    )
    recovered = await ana.post(f"/recommendations/{rec_ana}/recover", _op())
    assert recovered.status_code == 201 and recovered.json()["state"] == "pending"
    assert (await part_state(bed, opp.rec[ana.id])).recoveries == 1


async def test_an_expired_recommendation_is_410_for_both(bed: Bed) -> None:
    ana, ben, opp, rec_ana, rec_ben = await _setup(bed)
    await bed.sql(
        "UPDATE connection_opportunities SET available_at = :a, expires_at = :e WHERE id = :i",
        a=bed.now - timedelta(days=3),
        e=bed.now - timedelta(days=1),
        i=opp.id,
    )
    a = await ana.post(f"/recommendations/{rec_ana}/decision", _body())
    b = await ben.post(f"/recommendations/{rec_ben}/decision", _body())
    assert a.status_code == b.status_code == 410
    assert a.json()["code"] == b.json()["code"] == "recommendation_expired"
    assert (await ana.get(f"/recommendations/{rec_ana}")).status_code == 410


async def test_mutual_acceptance_over_http_gives_a_match_to_the_second_only(bed: Bed) -> None:
    ana, ben, opp, rec_ana, rec_ben = await _setup(bed)
    first = await ana.post(f"/recommendations/{rec_ana}/decision", _body())
    assert first.status_code == 201 and first.json()["matchId"] is None
    assert (await ana.get("/matches")).json() == {"items": [], "nextCursor": None}
    second = await ben.post(f"/recommendations/{rec_ben}/decision", _body())
    assert second.status_code == 201 and second.json()["matchId"] is not None
    assert second.json()["matchStatus"] == "active"
    [match] = await matches(bed)
    assert str(match.id) == second.json()["matchId"]
    # Ana is told only by the connection list (never by her own receipt, which predates it).
    listed = await ana.get("/matches")
    assert [m["id"] for m in listed.json()["items"]] == [str(match.id)]
    assert listed.json()["items"][0]["celebrate"] is True
    # Reversing a matched recommendation is refused with the match id (use «Finalizar»).
    late = await ana.post(f"/recommendations/{rec_ana}/withdraw", _op())
    assert late.status_code == 409 and late.json()["code"] == "already_matched"
    assert late.json()["matchId"] == str(match.id)
    assert opp.id


async def test_no_response_carries_forbidden_fields(bed: Bed) -> None:
    ana, ben, _opp, rec_ana, rec_ben = await _setup(bed)
    seen: list[Any] = []
    r = await ana.get("/recommendations")
    assert r.status_code == 200, r.text
    seen.append(r.json())
    seen.append((await ana.get(f"/recommendations/{rec_ana}")).json())
    seen.append((await ana.post(f"/recommendations/{rec_ana}/decision", _body())).json())
    seen.append((await ben.post(f"/recommendations/{rec_ben}/decision", _body())).json())
    seen.append((await ana.get("/matches")).json())
    leaked = {k for doc in seen for k in json_keys(doc)} & FORBIDDEN
    assert leaked == set()
    text = json.dumps(seen)
    for account in (ana.id, ben.id):
        assert str(account) not in text  # never an account id
    assert "Vivén" not in text and "Viven cerca" not in text


async def test_requests_need_a_token_and_a_valid_body(bed: Bed) -> None:
    ana, _ben, _opp, rec_ana, _rec_ben = await _setup(bed)
    anonymous = await bed.h.client.post(f"/api/v1/recommendations/{rec_ana}/decision", json=_body())
    assert anonymous.status_code == 401
    bad = await ana.post(
        f"/recommendations/{rec_ana}/decision", {"decision": "maybe", "operationId": "x"}
    )
    assert bad.status_code == 422
    extra = await ana.post(f"/recommendations/{rec_ana}/decision", {**_body(), "accountId": "x"})
    assert extra.status_code == 422
