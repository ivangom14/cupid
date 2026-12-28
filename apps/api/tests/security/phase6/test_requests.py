"""Phase 6 review: who can vote, on what, how often; what the responses and the logs reveal.

Every test pins a verified property or a fixed finding (docs/phases/contracts/06-report-D1-security.md).
Real PostgreSQL, fictitious people.
"""

import json
import logging
import uuid
from typing import Any
from urllib.parse import quote

import pytest

from tests.evaluations.helpers import cycle_row, votes
from tests.matchmaking.helpers import Bed, json_keys
from tests.security.phase5.test_matchmaking_security import ALLOWED_KEYS
from tests.security.phase6.helpers import (
    api_cupid,
    body,
    evaluate,
    first_assignment,
    one_pair,
    problem,
)

pytestmark = pytest.mark.db

PROBLEM_KEYS = {"type", "title", "status", "detail", "instance", "requestId", "code"}
RECEIPT_KEYS = {"operationId", "assignmentId", "decision", "recordedAt", "replayed", "activity"}
# Words that would reveal a pair's votes, state or other Cupids / people's rejection rates.
FORBIDDEN = (
    "supportstate",
    "supported",
    "confidence",
    "pairid",
    "cycle",
    "distinct",
    "priority",
    "rejectionrate",
    "percent",
    "rejection",
    "rank",
    "reputation",
    "score",
    "bucket",
    "othercupid",
)


# ------------------------------------------------------------------ voting on behalf of others
@pytest.mark.parametrize(
    "extra",
    [
        {"cupidAccountId": "{other}"},
        {"cupid_account_id": "{other}"},
        {"accountId": "{other}"},
        {"cupidId": "{other}"},
        {"pairId": "{pair}"},
        {"cycle": 7},
        {"status": "invalidated"},
        {"fits": 99, "noFits": 0, "validCount": 99},
        {"supportState": "supported", "confidence": 1000},
        {"createdAt": "2020-01-01T00:00:00Z"},
        {"replayed": True, "activity": {"evaluated": 500, "fits": 500, "noFits": 0}},
    ],
)
async def test_extra_fields_in_the_body_are_rejected_and_record_nothing(
    bed: Bed, extra: dict[str, Any]
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    mine, other = await api_cupid(bed, 2)
    item = await first_assignment(mine)
    filled = json.loads(
        json.dumps(extra).replace("{other}", str(other.id)).replace("{pair}", str(pair_id))
    )
    r = await evaluate(mine, item["id"], body("fit", **filled))
    assert r.status_code == 422, r.text
    assert await votes(bed) == [] and await cycle_row(bed, pair_id) is None
    assert (await bed.assignments(mine.id))[0].status in ("assigned", "viewed")
    # The same request without the extra fields still works (and is MINE, never `other`'s).
    ok = await evaluate(mine, item["id"], body("fit"))
    assert ok.status_code == 201
    [row] = await votes(bed)
    assert row.cupid_account_id == mine.id and row.cupid_account_id != other.id
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits, cycle.valid_count, cycle.distinct_cupids) == (1, 0, 1, 1)


async def test_the_identity_is_the_token_not_a_header_a_query_or_a_path(bed: Bed) -> None:
    await one_pair(bed)
    mine, other = await api_cupid(bed, 2)
    item = await first_assignment(mine)
    path = f"/api/v1/cupid/assignments/{item['id']}/evaluation"
    client = bed.h.client
    for headers in (
        {"X-Dev-User-Id": str(mine.id)},
        {"X-Account-Id": str(mine.id)},
        {"X-Forwarded-User": str(mine.id)},
    ):
        r = await client.post(path, json=body(), headers=headers)
        assert r.status_code == 401, headers
    # The OTHER Cupid's token plus a header naming me: still the other Cupid -> 404, nothing recorded.
    r = await client.post(
        path,
        json=body(),
        headers={**other.headers(), "X-Dev-User-Id": str(mine.id), "X-Account-Id": str(mine.id)},
    )
    assert r.status_code == 404
    # Query-string attempts to set counters/identity are ignored: the vote is mine and exact.
    r = await client.post(
        f"{path}?cupidAccountId={other.id}&fits=50&cycle=9&status=invalidated",
        json=body(),
        headers=mine.headers(),
    )
    assert r.status_code == 201
    [row] = await votes(bed)
    assert (row.cupid_account_id, row.cycle, row.status) == (mine.id, 1, "valid")
    assert await bed.scalar("SELECT fits FROM evaluation_pair_cycles") == 1


# ------------------------------------------------------------------ BOLA: someone else's data
async def test_foreign_unknown_and_completed_foreign_assignments_answer_identically(
    bed: Bed,
) -> None:
    await one_pair(bed)
    mine, other = await api_cupid(bed, 2)
    item = await first_assignment(mine)
    unknown = await evaluate(other, str(uuid.uuid4()), body())
    foreign = await evaluate(other, item["id"], body())
    assert unknown.status_code == foreign.status_code == 404
    assert problem(unknown) == problem(foreign)
    # After I voted the foreign assignment is still the very same 404 (no 409 / 410 / replay).
    op = uuid.uuid4()
    assert (await evaluate(mine, item["id"], body("fit", op))).status_code == 201
    for payload in (body("fit"), body("no_fit"), body("fit", op), body("no_fit", op)):
        again = await evaluate(other, item["id"], payload)
        assert again.status_code == 404 and problem(again) == problem(unknown), payload
    assert len(await votes(bed)) == 1


async def test_another_cupids_operation_is_a_404_like_any_unknown_operation(bed: Bed) -> None:
    await one_pair(bed)
    mine, other = await api_cupid(bed, 2)
    item = await first_assignment(mine)
    op = uuid.uuid4()
    assert (await evaluate(mine, item["id"], body("fit", op))).status_code == 201
    foreign = await other.get(f"/cupid/evaluations/operations/{op}")
    unknown = await other.get(f"/cupid/evaluations/operations/{uuid.uuid4()}")
    assert foreign.status_code == unknown.status_code == 404
    assert problem(foreign) == problem(unknown)
    assert (await mine.get(f"/cupid/evaluations/operations/{op}")).status_code == 200


async def test_an_operation_id_is_scoped_to_its_cupid_and_never_leaks_the_others_receipt(
    bed: Bed,
) -> None:
    """The UNIQUE is (cupid, operation): Cupid B reusing A's operationId neither reads A's
    receipt nor collides with it; B simply records B's own vote."""
    _w, _m, pair_id = await one_pair(bed)
    a, b = await api_cupid(bed, 2)
    item_a, item_b = await first_assignment(a), await first_assignment(b)
    op = uuid.uuid4()
    ra = await evaluate(a, item_a["id"], body("fit", op))
    assert ra.status_code == 201
    rb = await evaluate(b, item_b["id"], body("no_fit", op))
    assert rb.status_code == 201 and rb.json()["replayed"] is False
    assert rb.json()["decision"] == "no_fit" and rb.json()["assignmentId"] == item_b["id"]
    assert rb.json()["activity"] == {"evaluated": 1, "fits": 0, "noFits": 1}  # B's, not A's
    got_a = (await a.get(f"/cupid/evaluations/operations/{op}")).json()
    got_b = (await b.get(f"/cupid/evaluations/operations/{op}")).json()
    assert got_a["decision"] == "fit" and got_b["decision"] == "no_fit"
    assert got_a["assignmentId"] == item_a["id"] and got_b["assignmentId"] == item_b["id"]
    assert len(await votes(bed)) == 2
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits, cycle.distinct_cupids) == (1, 1, 2)
    # B pointing A's assignment at B's OWN operation id: refused as a reuse of B's op (no A data);
    # with a fresh operation id it is the plain 404 of any foreign assignment.
    r = await evaluate(b, item_a["id"], body("fit", op))
    assert r.status_code == 409 and r.json()["code"] == "operation_id_reused"
    assert (await evaluate(b, item_a["id"], body("fit"))).status_code == 404
    assert (await a.get("/cupid/activity")).json()["totals"]["evaluated"] == 1


async def test_operation_reuse_across_assignments_and_decisions_is_409_and_recorded_as_a_signal(
    bed: Bed,
) -> None:
    await one_pair(bed)
    a = (await api_cupid(bed))[0]
    item = await first_assignment(a)
    op = uuid.uuid4()
    assert (await evaluate(a, item["id"], body("fit", op))).status_code == 201
    other_assignment = await evaluate(a, str(uuid.uuid4()), body("fit", op))
    assert other_assignment.status_code == 409  # my own op on another assignment: never a receipt
    assert other_assignment.json()["code"] == "operation_id_reused"
    flipped = await evaluate(a, item["id"], body("no_fit", op))
    assert flipped.status_code == 409 and flipped.json()["code"] == "operation_id_reused"
    assert "no_fit" not in json.dumps(flipped.json()) and str(op) not in json.dumps(flipped.json())
    assert [r.decision for r in await votes(bed)] == ["fit"]
    kinds = [r.kind for r in await bed.sql("SELECT kind FROM evaluation_signals")]
    assert "op_reuse_attempt" in kinds


# ------------------------------------------------------------------ manipulated assignments
async def test_closed_assignments_never_take_a_vote(bed: Bed) -> None:
    await one_pair(bed)
    a = (await api_cupid(bed))[0]
    item = await first_assignment(a)
    await bed.sql(
        "UPDATE matchmaking_assignments SET expires_at = :t WHERE id = :i",
        t=bed.now.replace(year=2030),
        i=item["id"],
    )  # keep the token valid while the statuses change
    for status, expected in (
        ("expired", 410),
        ("invalidated", 410),
        ("withdrawn", 410),
        ("released", 404),
        ("completed", 404),
    ):
        await bed.sql(
            "UPDATE matchmaking_assignments SET status = :s WHERE id = :i", s=status, i=item["id"]
        )
        r = await evaluate(a, item["id"], body())
        assert r.status_code == expected, (status, r.text)
    assert await votes(bed) == []


async def test_an_expired_open_assignment_cannot_be_voted_even_before_the_sweep(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    a = (await api_cupid(bed))[0]
    item = await first_assignment(a)
    await bed.sql(
        "UPDATE matchmaking_assignments SET expires_at = :t WHERE id = :i",
        t=bed.now.replace(minute=0, hour=0),
        i=item["id"],
    )  # still `assigned` (the sweep has not run) but past its expiry
    r = await evaluate(a, item["id"], body())
    assert r.status_code == 410 and r.json()["code"] == "assignment_expired"
    assert await votes(bed) == [] and await cycle_row(bed, pair_id) is None


async def test_an_assignment_of_an_earlier_cycle_is_dead_even_if_forced_open(bed: Bed) -> None:
    _woman, _m, pair_id = await one_pair(bed)
    a = (await api_cupid(bed))[0]
    item = await first_assignment(a)
    # The pair moved to cycle 2 but the (stale) assignment was left open in cycle 1.
    await bed.sql("UPDATE matchmaking_pairs SET evaluation_cycle = 2 WHERE id = :p", p=pair_id)
    r = await evaluate(a, item["id"], body())
    assert r.status_code == 410, r.text
    assert await votes(bed) == []


# ------------------------------------------------------------------ route inventory
async def test_there_is_no_route_to_read_or_change_votes_counters_or_states(bed: Bed) -> None:
    routes: set[tuple[str, str]] = set()
    for path, ops in bed.h.app.openapi()["paths"].items():
        if any(w in path for w in ("cupid", "evaluation", "support", "vote")):
            routes |= {(method.upper(), path) for method in ops}
    assert routes == {
        ("GET", "/api/v1/cupid/assignments"),
        ("POST", "/api/v1/cupid/assignments"),
        ("GET", "/api/v1/cupid/assignments/{assignment_id}"),
        ("POST", "/api/v1/cupid/assignments/{assignment_id}/view"),
        # S1: the playful phrase of an assigned pair (read only).
        ("GET", "/api/v1/cupid/assignments/{assignment_id}/quip"),
        ("POST", "/api/v1/cupid/assignments/{assignment_id}/evaluation"),
        ("GET", "/api/v1/cupid/evaluations/operations/{operation_id}"),
        ("GET", "/api/v1/cupid/activity"),
        ("GET", "/api/v1/cupid/evaluations"),
        # Phase 7: aggregate-only impact (no per-pair votes, counters or states; ADR 0020).
        ("GET", "/api/v1/cupid/impact"),
        # Phase 10: own reputation and the voluntary ranking (no votes, pairs or counters of
        # anybody; ADR 0025). The only write is joining or leaving the ranking.
        ("GET", "/api/v1/cupid/reputation"),
        ("GET", "/api/v1/cupid/reputation/history"),
        ("PUT", "/api/v1/cupid/reputation/ranking-participation"),
        ("GET", "/api/v1/cupid/badges"),
        ("GET", "/api/v1/cupid/ranking"),
        ("GET", "/api/v1/cupid/ranking/{handle}"),
        # Phase 11: own rewards and the voluntary «Descubrir Cupidos» (ADR 0026). The only writes
        # are the caller's own «seen» marks and joining or leaving «Descubrir».
        ("GET", "/api/v1/cupid/rewards"),
        ("GET", "/api/v1/cupid/rewards/history"),
        ("PUT", "/api/v1/cupid/rewards/seen"),
        ("GET", "/api/v1/cupid/rewards/{reward_id}"),
        ("PUT", "/api/v1/cupid/spotlight-participation"),
        ("GET", "/api/v1/cupid/discover"),
        ("GET", "/api/v1/cupid/public/{handle}"),
    }, routes
    # Nothing mutates or reads a vote through another verb either.
    user = (await api_cupid(bed))[0]
    for method in ("PUT", "PATCH", "DELETE"):
        for path in (
            f"/cupid/assignments/{uuid.uuid4()}/evaluation",
            f"/cupid/evaluations/operations/{uuid.uuid4()}",
            "/cupid/evaluations",
            "/cupid/activity",
        ):
            r = await bed.h.client.request(
                method, f"/api/v1{path}", json=body(), headers=user.headers()
            )
            assert r.status_code in (404, 405), (method, path, r.status_code)


async def test_the_openapi_contract_has_no_vote_aggregate_or_rate_field(bed: Bed) -> None:
    spec = bed.h.app.openapi()
    schemas = spec["components"]["schemas"]
    names = {
        "EvaluationReceipt",
        "EvaluationRequest",
        "CupidActivity",
        "ActivityCounts",
        "ActivityDay",
        "EvaluationHistoryPage",
        "EvaluationHistoryItem",
        "CupidAssignment",
        "CupidAssignmentBatch",
    }
    for name in names:
        fields = {k.lower() for k in schemas[name].get("properties", {})}
        for word in FORBIDDEN:
            assert not any(word in f for f in fields), (name, word, fields)
    assert set(schemas["EvaluationReceipt"]["properties"]) == RECEIPT_KEYS
    assert set(schemas["EvaluationHistoryItem"]["properties"]) == {"id", "decision", "evaluatedAt"}


# ------------------------------------------------------------------ what responses reveal
async def test_every_response_of_the_evaluation_surface_uses_a_closed_set_of_keys(
    bed: Bed,
) -> None:
    woman, man, pair_id = await one_pair(bed)
    a, b = await api_cupid(bed, 2)
    item = await first_assignment(a)
    op = uuid.uuid4()
    seen: list[Any] = []
    for r in (
        await evaluate(a, item["id"], body("fit", op)),
        await evaluate(a, item["id"], body("fit", op)),  # replay
        await a.get(f"/cupid/evaluations/operations/{op}"),
        await a.get("/cupid/activity"),
        await a.get("/cupid/evaluations"),
        await a.get("/cupid/assignments"),
        await a.post("/cupid/assignments", {"want": 2}),
    ):
        assert r.status_code in (200, 201), r.text
        seen.append(r.json())
    errors = [
        await evaluate(a, item["id"], body("no_fit")),  # 409 conflict
        await evaluate(a, item["id"], body("no_fit", op)),  # 409 reuse
        await evaluate(b, item["id"], body()),  # 404
        await evaluate(a, str(uuid.uuid4()), {"decision": "x"}),  # 422
        await a.get(f"/cupid/evaluations/operations/{uuid.uuid4()}"),  # 404
    ]
    assert [e.status_code for e in errors] == [409, 409, 404, 422, 404]
    for e in errors[:3] + errors[4:]:
        assert set(e.json()) <= PROBLEM_KEYS | {"retryAfterSeconds"}, e.json()
    text = json.dumps([*seen, *(e.json() for e in errors)]).lower()
    for secret in (woman, man, pair_id, a.id, b.id, a.email, b.email):
        assert str(secret).lower() not in text, secret
    keys = {k.lower() for k in json_keys(seen[:5])}
    for word in FORBIDDEN:
        assert not any(word in k for k in keys), (word, keys)
    assert json_keys(seen[5:]) <= ALLOWED_KEYS


async def test_the_candidate_has_no_way_to_learn_who_rejected_them(bed: Bed) -> None:
    """A candidate is just another account: every route answers about THEIR OWN activity only and
    there is no route (verified above) that mentions votes. A pair member's token on the Cupid
    surface neither sees the pair nor their decisions."""
    woman, _man, _p = await one_pair(bed)
    a = (await api_cupid(bed))[0]
    item = await first_assignment(a)
    assert (await evaluate(a, item["id"], body("no_fit"))).status_code == 201
    cand = await bed.api_user("candidata@example.com", "Candidata")
    await bed.sql("UPDATE profiles SET is_cupid = true WHERE account_id = :a", a=cand.id)
    for path in ("/cupid/activity", "/cupid/evaluations", "/cupid/assignments"):
        r = await cand.get(path)
        assert r.status_code in (200, 403)
        text = r.text.lower()
        assert str(a.id) not in text and str(woman) not in text
        assert "no_fit" not in text and "nofit" not in text.replace("nofits", "")
    ops = await cand.get(f"/cupid/evaluations/operations/{uuid.uuid4()}")
    assert ops.status_code == 404


# ------------------------------------------------------------------ cursors and fuzzing
@pytest.mark.parametrize(
    "cursor",
    [
        "MDAwMS0wMS0wMVQwMDowMDowMCswMDowMHwwMDAwMDAwMC0wMDAwLTAwMDAtMDAwMC0wMDAwMDAwMDAwMDA",
        "OTk5OS0xMi0zMVQyMzo1OTo1OS45OTk5OTkrMjM6NTl8MDAwMDAwMDAtMDAwMC0wMDAwLTAwMDAtMDAwMDAwMDAwMDAw",
        "MjAyNi0wMS0wMXwwMDAw",
        "' OR 1=1 --",
        "../../etc/passwd",
    ],
)
async def test_crafted_cursors_never_500_and_never_cross_users(bed: Bed, cursor: str) -> None:
    await one_pair(bed)
    mine, other = await api_cupid(bed, 2)
    item = await first_assignment(mine)
    assert (await evaluate(mine, item["id"], body())).status_code == 201
    r = await other.get(f"/cupid/evaluations?cursor={quote(cursor)}")
    assert r.status_code in (200, 422), r.text
    if r.status_code == 200:
        assert r.json()["items"] == []
    r = await mine.get(f"/cupid/evaluations?cursor={quote(cursor)}")
    assert r.status_code in (200, 422), r.text


# ------------------------------------------------------------------ logs
async def test_logs_carry_no_operation_ids_emails_or_account_data(
    bed: Bed, caplog: pytest.LogCaptureFixture
) -> None:
    woman, man, pair_id = await one_pair(bed)
    a, b = await api_cupid(bed, 2)
    item = await first_assignment(a)
    op = uuid.uuid4()
    op2 = uuid.uuid4()
    with caplog.at_level(logging.DEBUG):
        await evaluate(a, item["id"], body("fit", op))
        await evaluate(a, item["id"], body("fit", op))  # replay
        await evaluate(a, item["id"], body("no_fit", op))  # 409 reuse
        await evaluate(a, item["id"], body("no_fit", op2))  # 409 conflict
        await evaluate(b, item["id"], body("fit", op2))  # 404
        await evaluate(a, str(uuid.uuid4()), body("fit", uuid.uuid4()))  # 404
        await a.get(f"/cupid/evaluations/operations/{op}")
        await b.get(f"/cupid/evaluations/operations/{op}")
        await a.get("/cupid/activity")
        await a.get("/cupid/evaluations")
    # The access log records the request path (it holds the operation / assignment id of the URL,
    # never an account); the httpx client logger is the TEST client's own. Everything else the
    # server logs must be free of operation ids, and no server log may name a person or a decision.
    server = [r for r in caplog.records if r.name.startswith("cupid_api")]
    assert server, "expected server log records"
    text = "\n".join(
        f"{r.name} {r.getMessage()} {json.dumps(r.__dict__, default=str)}"
        for r in server
        if r.name != "cupid_api.access"
    ).lower()
    access = "\n".join(
        json.dumps({k: v for k, v in r.__dict__.items() if k != "args"}, default=str)
        for r in server
        if r.name == "cupid_api.access"
    ).lower()
    for needle in (op, op2):
        assert str(needle).lower() not in text, needle
    secrets: list[Any] = [woman, man, pair_id, a.id, b.id, a.email, b.email, "no_fit"]
    for secret in secrets:
        assert str(secret).lower() not in text + access, secret
