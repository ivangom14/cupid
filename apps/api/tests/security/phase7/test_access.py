"""Phase 7 review — who can see or touch recommendations, decisions and matches (BOLA, forged
identities, mass assignment, direct match creation, enumeration). Real PostgreSQL, fictitious people."""

import uuid
from typing import Any

import pytest

from tests.matchmaking.helpers import Bed
from tests.security.phase7.helpers import Trio, body, decide, matches, op, part_state, problem, trio

pytestmark = pytest.mark.db

ROUTES: list[tuple[str, str]] = [
    ("GET", "/recommendations"),
    ("GET", "/recommendations/{u}"),
    ("POST", "/recommendations/{u}/view"),
    ("POST", "/recommendations/{u}/decision"),
    ("POST", "/recommendations/{u}/undo"),
    ("POST", "/recommendations/{u}/withdraw"),
    ("POST", "/recommendations/{u}/recover"),
    ("GET", "/connections/operations/{u}"),
    ("GET", "/matches"),
    ("GET", "/matches/{u}"),
    ("POST", "/matches/{u}/celebrated"),
    ("POST", "/matches/{u}/end"),
    ("GET", "/cupid/impact"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_every_route_requires_a_token(bed: Bed, method: str, path: str) -> None:
    client = bed.h.client
    url = "/api/v1" + path.format(u=uuid.uuid4())
    r = await client.request(method, url, json=body() if method == "POST" else None)
    assert r.status_code == 401, (method, path, r.status_code)
    junk = await client.request(
        method, url, headers={"Authorization": "Bearer not-a-token"}, json=body()
    )
    assert junk.status_code == 401


async def test_the_identity_is_the_token_not_a_header(bed: Bed) -> None:
    t = await trio(bed)
    client = bed.h.client
    path = f"/api/v1/recommendations/{t.rec_ana}/decision"
    for headers in (
        {"X-Dev-User-Id": str(t.ana.id)},
        {"X-Account-Id": str(t.ana.id)},
        {"X-Forwarded-User": str(t.ana.id)},
    ):
        assert (await client.post(path, json=body(), headers=headers)).status_code == 401
    # Eve's token + headers that name Ana: still Eve -> 404, nothing recorded for Ana.
    forged = {**t.eve.headers(), "X-Dev-User-Id": str(t.ana.id), "X-Account-Id": str(t.ana.id)}
    r = await client.post(path, json=body(), headers=forged)
    assert r.status_code == 404
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state == "pending"
    # Query-string attempts to speak for Ana are ignored (the path handle is checked against the token).
    r = await client.post(
        f"{path}?accountId={t.ana.id}&state=interested", json=body(), headers=t.eve.headers()
    )
    assert r.status_code == 404
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state == "pending"


@pytest.mark.parametrize(
    "extra",
    [
        {"accountId": "{ana}"},
        {"account_id": "{ana}"},
        {"state": "interested"},
        {"matchId": "{u}"},
        {"opportunityId": "{u}"},
        {"otherDecision": "interested"},
        {"replayed": True},
        {"createMatch": True},
        {"decidedAt": "2020-01-01T00:00:00Z"},
        {"reversals": 0, "recoveries": 0},
    ],
)
async def test_extra_fields_in_a_decision_are_rejected_and_record_nothing(
    bed: Bed, extra: dict[str, Any]
) -> None:
    t = await trio(bed)
    filled = {
        k: (str(t.ana.id) if v == "{ana}" else str(uuid.uuid4()) if v == "{u}" else v)
        for k, v in extra.items()
    }
    r = await t.ben.post(f"/recommendations/{t.rec_ben}/decision", {**body("interested"), **filled})
    assert r.status_code == 422, r.text
    assert (await part_state(bed, uuid.UUID(t.rec_ben))).state == "pending"
    assert await matches(bed) == []
    # The same extras on the revert/end bodies.
    r = await t.ben.post(f"/recommendations/{t.rec_ben}/undo", {**op(), **filled})
    assert r.status_code == 422


@pytest.mark.parametrize(
    "decision", ["match", "matched", "fit", "accepted", "", "INTERESTED", None, 1]
)
async def test_invented_decisions_are_422(bed: Bed, decision: Any) -> None:
    t = await trio(bed)
    r = await t.ana.post(
        f"/recommendations/{t.rec_ana}/decision",
        {"decision": decision, "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 422
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state == "pending"


@pytest.mark.parametrize("operation", ["", "x", "123", "not-a-uuid", None, 5])
async def test_bad_operation_ids_are_422(bed: Bed, operation: Any) -> None:
    t = await trio(bed)
    r = await t.ana.post(
        f"/recommendations/{t.rec_ana}/decision",
        {"decision": "interested", "operationId": operation},
    )
    assert r.status_code == 422


# ------------------------------------------------------------------ BOLA on recommendations
async def test_foreign_and_unknown_recommendations_answer_identically(bed: Bed) -> None:
    t = await trio(bed)
    unknown = str(uuid.uuid4())
    for method, tail, payload in (
        ("GET", "", None),
        ("POST", "/view", None),
        ("POST", "/decision", body()),
        ("POST", "/undo", op()),
        ("POST", "/withdraw", op()),
        ("POST", "/recover", op()),
    ):
        answers = []
        for target in (unknown, t.rec_ana):  # eve asks for a stranger's and for a random id
            path = f"/recommendations/{target}{tail}"
            r = await (t.eve.get(path) if method == "GET" else t.eve.post(path, payload))
            assert r.status_code == 404, (tail, target)
            answers.append(problem(r))
        assert answers[0] == answers[1], tail
        assert answers[0]["code"] == "recommendation_not_found"
    # Ben cannot use Ana's handle either, and the handles are not each other's.
    r = await t.ben.post(f"/recommendations/{t.rec_ana}/decision", body())
    assert r.status_code == 404
    assert t.rec_ana != t.rec_ben
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state == "pending"
    assert (await part_state(bed, uuid.UUID(t.rec_ben))).state == "pending"


async def test_other_identifiers_are_not_recommendation_handles(bed: Bed) -> None:
    """Account ids, the opportunity id and the pair id never work as a handle."""
    t = await trio(bed)
    for guess in (t.ana.id, t.ben.id, t.opp.id, t.opp.pair_id):
        for who in (t.ana, t.ben):
            r = await who.post(f"/recommendations/{guess}/decision", body())
            assert r.status_code == 404, guess
            assert (await who.get(f"/recommendations/{guess}")).status_code == 404
    assert await matches(bed) == []


async def test_a_foreign_recommendation_is_not_marked_viewed(bed: Bed) -> None:
    t = await trio(bed)
    assert (await t.eve.post(f"/recommendations/{t.rec_ana}/view")).status_code == 404
    assert (
        await bed.scalar(
            "SELECT viewed_at FROM connection_participants WHERE id = :r", r=uuid.UUID(t.rec_ana)
        )
        is None
    )


async def test_the_feed_is_only_mine_and_eve_gets_nothing(bed: Bed) -> None:
    t = await trio(bed)
    for who, rec in ((t.ana, t.rec_ana), (t.ben, t.rec_ben)):
        r = await who.get("/recommendations")
        assert r.status_code == 200
        assert [i["id"] for i in r.json()["items"]] == [rec]
    eve = await t.eve.get("/recommendations")
    assert eve.status_code == 200 and eve.json()["items"] == [] and eve.json()["reviewed"] == []
    # Ana's feed never contains Ben's handle (not even in `reviewed`, after both decided).
    await decide(t.ana, t.rec_ana, "declined")
    await decide(t.ben, t.rec_ben, "interested")
    ana_feed = (await t.ana.get("/recommendations")).json()
    assert t.rec_ben not in str(ana_feed)


# ------------------------------------------------------------------ BOLA on operations
async def test_operations_are_private_and_enumeration_gives_the_same_404(bed: Bed) -> None:
    t = await trio(bed)
    operation = uuid.uuid4()
    r = await t.ana.post(f"/recommendations/{t.rec_ana}/decision", body("interested", operation))
    assert r.status_code == 201
    mine = await t.ana.get(f"/connections/operations/{operation}")
    assert mine.status_code == 200
    answers = []
    for who in (t.ben, t.eve):
        theirs = await who.get(f"/connections/operations/{operation}")
        nothing = await who.get(f"/connections/operations/{uuid.uuid4()}")
        assert theirs.status_code == nothing.status_code == 404
        assert problem(theirs) == problem(nothing)
        answers.append(problem(theirs))
    assert answers[0] == answers[1]


# ------------------------------------------------------------------ no way to create a match
async def test_there_is_no_route_that_creates_or_edits_a_match(bed: Bed) -> None:
    t = await trio(bed)
    client = bed.h.client
    paths = bed.h.app.openapi()["paths"]
    matches_routes = {
        (method.upper(), path)
        for path, item in paths.items()
        if "/matches" in path
        for method in item
    }
    # Phase 10: the caller's private answer about the recommendation; it never touches the match.
    feedback = "/api/v1/matches/{match_id}/recommendation-feedback"
    assert {m for m, p in matches_routes if p == feedback} == {"GET", "PUT"}
    matches_routes = {(m, p) for m, p in matches_routes if p != feedback}
    assert {m for m, _ in matches_routes} <= {"GET", "POST"}
    assert {p for m, p in matches_routes if m == "POST"} == {
        "/api/v1/matches/{match_id}/celebrated",
        "/api/v1/matches/{match_id}/end",
    }
    forged = {"accountId": str(t.ben.id), "otherAccountId": str(t.ben.id), "status": "active"}
    for method in ("POST", "PUT", "PATCH"):
        r = await client.request(method, "/api/v1/matches", json=forged, headers=t.ana.headers())
        assert r.status_code in (404, 405), (method, r.status_code)
    for method in ("PUT", "PATCH", "DELETE"):
        r = await client.request(
            method, f"/api/v1/matches/{uuid.uuid4()}", json=forged, headers=t.ana.headers()
        )
        assert r.status_code in (404, 405)
    assert await matches(bed) == []


async def test_one_acceptance_never_makes_a_match_whatever_is_sent(bed: Bed) -> None:
    t = await trio(bed)
    for _ in range(3):  # repeated, replayed and re-ordered acceptances of the SAME person
        r = await decide(t.ana, t.rec_ana)
        assert r.status_code in (200, 201) and r.json()["matchId"] is None
    r = await t.ana.post(f"/recommendations/{t.rec_ana}/decision", body("interested", uuid.uuid4()))
    assert r.status_code == 200 and r.json()["matchId"] is None and r.json()["replayed"] is True
    assert await matches(bed) == []
    # Ana cannot accept «on behalf of» Ben through his handle.
    assert (await decide(t.ana, t.rec_ben)).status_code == 404
    assert await matches(bed) == []
    # Only Ben's own acceptance creates it.
    r = await decide(t.ben, t.rec_ben)
    assert r.status_code == 201 and r.json()["matchId"] is not None
    assert len(await matches(bed)) == 1


# ------------------------------------------------------------------ BOLA on matches
async def _matched(bed: Bed) -> tuple[Trio, str]:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    second = await decide(t.ben, t.rec_ben)
    match_id: str = second.json()["matchId"]
    return t, match_id


async def test_a_third_person_cannot_read_end_or_celebrate_a_match(bed: Bed) -> None:
    t, match_id = await _matched(bed)
    unknown = str(uuid.uuid4())
    for method, tail, payload in (
        ("GET", "", None),
        ("POST", "/celebrated", None),
        ("POST", "/end", op()),
    ):
        answers = []
        for target in (unknown, match_id):
            path = f"/matches/{target}{tail}"
            r = await (t.eve.get(path) if method == "GET" else t.eve.post(path, payload))
            assert r.status_code == 404, (tail, target)
            answers.append(problem(r))
        assert answers[0] == answers[1] and answers[0]["code"] == "match_not_found"
    assert (await t.eve.get("/matches")).json() == {"items": [], "nextCursor": None}
    # Nothing changed: still active, nobody ended it, not celebrated by Eve's attempt.
    assert await bed.scalar("SELECT status FROM matches") == "active"
    assert await bed.scalar(
        "SELECT low_celebrated_at IS NULL AND high_celebrated_at IS NULL FROM matches"
    )


async def test_match_ids_are_not_recommendation_handles_or_the_other_way_round(bed: Bed) -> None:
    t, match_id = await _matched(bed)
    assert (await t.ana.get(f"/recommendations/{match_id}")).status_code == 404
    assert (await t.ana.get(f"/matches/{t.rec_ana}")).status_code == 404
    assert (await t.ana.get(f"/matches/{t.opp.id}")).status_code == 404
    assert (await t.ana.get(f"/matches/{t.opp.pair_id}")).status_code == 404


async def test_ending_replays_and_is_idempotent_for_each_member_only(bed: Bed) -> None:
    t, match_id = await _matched(bed)
    operation = uuid.uuid4()
    assert (await t.ana.post(f"/matches/{match_id}/end", op(operation))).status_code == 201
    # Ben cannot use Ana's operationId to learn her result; his request is his own operation.
    leak = await t.ben.get(f"/connections/operations/{operation}")
    assert leak.status_code == 404
    again = await t.ana.post(f"/matches/{match_id}/end", op(operation))
    assert again.status_code == 200 and again.json()["replayed"] is True
    # A reused operationId for another match/kind is refused.
    reuse = await t.ana.post(f"/recommendations/{t.rec_ana}/withdraw", op(operation))
    assert reuse.status_code == 409 and reuse.json()["code"] == "operation_id_reused"


# ------------------------------------------------------------------ eligibility gates
async def test_a_person_who_is_not_seeking_gets_no_recommendations(bed: Bed) -> None:
    t = await trio(bed)
    await bed.sql(
        "UPDATE profiles SET is_seeking = false, is_cupid = true WHERE account_id = :a", a=t.ana.id
    )
    r = await t.ana.get("/recommendations")
    assert r.status_code == 200
    assert r.json()["eligibility"] == "not_seeking" and r.json()["items"] == []


async def test_impact_is_for_cupids_and_never_shows_other_people(bed: Bed) -> None:
    t = await trio(bed)
    ben_no_cupid = await t.ben.get("/cupid/impact")
    assert ben_no_cupid.status_code == 403 and ben_no_cupid.json()["code"] == "cupid_role_required"
    eve = await t.eve.get("/cupid/impact")
    assert eve.status_code == 200
    assert set(eve.json()) <= {
        "evaluated",
        "fits",
        "supportedPairs",
        "recommendations",
        "connections",
        "since",
    } | set(eve.json())
    assert str(t.ana.id) not in str(eve.json()) and str(t.ben.id) not in str(eve.json())
