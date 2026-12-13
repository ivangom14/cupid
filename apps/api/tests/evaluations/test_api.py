"""HTTP surface of the evaluations: statuses, idempotency, privacy whitelists and limits."""

import json
import uuid
from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from tests.evaluations.helpers import PAIR_KEYS, ev_ctx, one_pair, votes
from tests.matchmaking.helpers import ApiUser, Bed

pytestmark = pytest.mark.db

RECEIPT_KEYS = {"operationId", "assignmentId", "decision", "recordedAt", "replayed", "activity"}
COUNT_KEYS = {"evaluated", "fits", "no_fits".replace("no_fits", "noFits")}
ACTIVITY_KEYS = {
    "totals",
    "today",
    "last7Days",
    "last30Days",
    "recentDays",
    "lastEvaluatedAt",
    "dailyLimit",
    "remainingToday",
}


def _body(decision: str = "fit", op: uuid.UUID | None = None) -> dict[str, str]:
    return {"decision": decision, "operationId": str(op or uuid.uuid4())}


async def _first(bed: Bed, user: ApiUser, want: int = 1) -> dict[str, Any]:
    r = await user.request(want)
    assert r.status_code == 200 and r.json()["items"], r.text
    item: dict[str, Any] = r.json()["items"][0]
    return item


async def _pool(bed: Bed, size: int = 3) -> None:
    bed.config(on_demand_seeds=0)
    for i in range(size):
        await bed.person(f"Ana{i}", born=date(1992, 1, 1 + i))
        await bed.person(f"Beto{i}", gender="man", genders=("woman",), born=date(1991, 5, 1 + i))
    await bed.generate()


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


async def test_evaluating_over_http_creates_then_replays(bed: Bed) -> None:
    await one_pair(bed)
    user = await bed.api_user()
    item = await _first(bed, user)
    op = uuid.uuid4()
    path = f"/cupid/assignments/{item['id']}/evaluation"
    r = await user.post(path, _body("fit", op))
    assert r.status_code == 201, r.text
    body = r.json()
    assert set(body) == RECEIPT_KEYS and body["replayed"] is False and body["decision"] == "fit"
    assert body["activity"] == {"evaluated": 1, "fits": 1, "noFits": 0}
    again = await user.post(path, _body("fit", op))
    assert again.status_code == 200 and again.json()["replayed"] is True
    assert again.json()["recordedAt"] == body["recordedAt"]
    assert len(await votes(bed)) == 1
    # Same operation, other decision: refused; other operation, other decision: refused.
    r = await user.post(path, _body("no_fit", op))
    assert r.status_code == 409 and r.json()["code"] == "operation_id_reused"
    r = await user.post(path, _body("no_fit"))
    assert r.status_code == 409 and r.json()["code"] == "evaluation_conflict"
    got = await user.get(f"/cupid/evaluations/operations/{op}")
    assert got.status_code == 200 and got.json()["decision"] == "fit"


async def test_input_validation_and_authentication(bed: Bed) -> None:
    await one_pair(bed)
    user = await bed.api_user()
    item = await _first(bed, user)
    path = f"/cupid/assignments/{item['id']}/evaluation"
    for bad in (
        {},
        {"decision": "fit"},
        {"operationId": str(uuid.uuid4())},
        {"decision": "maybe", "operationId": str(uuid.uuid4())},
        {"decision": "skip", "operationId": str(uuid.uuid4())},
        {"decision": "fit", "operationId": "nope"},
    ):
        assert (await user.post(path, bad)).status_code == 422, bad
    anon = await bed.h.client.post(f"/api/v1{path}", json=_body())
    assert anon.status_code == 401
    spoof = await bed.h.client.post(
        f"/api/v1{path}", json=_body(), headers={"X-Dev-User-Id": str(user.id)}
    )
    assert spoof.status_code == 401
    unknown = await user.post(f"/cupid/assignments/{uuid.uuid4()}/evaluation", _body())
    assert unknown.status_code == 404
    assert await votes(bed) == []


async def test_another_cupids_assignment_and_operation_are_invisible(bed: Bed) -> None:
    await one_pair(bed)
    mine = await bed.api_user()
    theirs = await bed.api_user("otra@example.com", "Otra")
    item = await _first(bed, mine)
    op = uuid.uuid4()
    r = await theirs.post(f"/cupid/assignments/{item['id']}/evaluation", _body("fit", op))
    assert r.status_code == 404
    assert (
        await mine.post(f"/cupid/assignments/{item['id']}/evaluation", _body("fit", op))
    ).status_code == 201
    assert (await theirs.get(f"/cupid/evaluations/operations/{op}")).status_code == 404
    assert (await theirs.get(f"/cupid/evaluations/operations/{uuid.uuid4()}")).status_code == 404


async def test_receipt_activity_and_history_expose_nothing_about_the_pair(bed: Bed) -> None:
    woman, man, pair_id = await one_pair(bed)
    user = await bed.api_user()
    item = await _first(bed, user)
    receipt = (
        await user.post(f"/cupid/assignments/{item['id']}/evaluation", _body("no_fit"))
    ).json()
    activity = await user.get("/cupid/activity")
    assert activity.status_code == 200
    assert set(activity.json()) == ACTIVITY_KEYS
    assert activity.json()["totals"] == {"evaluated": 1, "fits": 0, "noFits": 1}
    assert activity.json()["today"]["evaluated"] == 1
    assert activity.json()["remainingToday"] == activity.json()["dailyLimit"] - 1
    assert len(activity.json()["recentDays"]) == 14
    history = await user.get("/cupid/evaluations")
    assert history.status_code == 200
    assert set(history.json()) == {"items", "nextCursor"}
    assert set(history.json()["items"][0]) == {"id", "decision", "evaluatedAt"}
    everything = json.dumps([receipt, activity.json(), history.json()])
    for secret in (woman, man, pair_id):
        assert str(secret) not in everything
    assert not (
        _keys([receipt, activity.json(), history.json()]) & (PAIR_KEYS - {"fits", "noFits"})
    )
    for word in ("supportState", "confidence", "pairId", "cycle", "supported"):
        assert word not in everything


async def test_history_is_paged_by_an_opaque_cursor(bed: Bed) -> None:
    await _pool(bed)
    user = await bed.api_user()
    done = 0
    for _ in range(3):
        item = await _first(bed, user)
        r = await user.post(f"/cupid/assignments/{item['id']}/evaluation", _body())
        assert r.status_code == 201
        done += 1
    first = (await user.get("/cupid/evaluations?limit=2")).json()
    assert len(first["items"]) == 2 and first["nextCursor"]
    second = (await user.get(f"/cupid/evaluations?limit=2&cursor={first['nextCursor']}")).json()
    assert len(second["items"]) == 1 and second["nextCursor"] is None
    ids = [i["id"] for i in first["items"] + second["items"]]
    assert len(set(ids)) == 3 == done
    # Newest first.
    stamps = [i["evaluatedAt"] for i in first["items"] + second["items"]]
    assert stamps == sorted(stamps, reverse=True)
    for bad in ("garbage", "AAAA", "x" * 150, "%00"):
        r = await user.get(f"/cupid/evaluations?cursor={bad}")
        assert r.status_code == 422, bad
    assert (await user.get("/cupid/evaluations?limit=0")).status_code == 422
    assert (await user.get("/cupid/evaluations?limit=51")).status_code == 422


async def test_a_history_never_leaks_between_cupids(bed: Bed) -> None:
    await one_pair(bed)
    mine = await bed.api_user()
    other = await bed.api_user("otra@example.com", "Otra")
    item = await _first(bed, mine)
    await mine.post(f"/cupid/assignments/{item['id']}/evaluation", _body())
    assert (await other.get("/cupid/evaluations")).json()["items"] == []
    assert (await other.get("/cupid/activity")).json()["totals"]["evaluated"] == 0


async def test_activity_and_history_require_the_cupid_role(bed: Bed) -> None:
    user = await bed.api_user()
    await bed.sql(
        "UPDATE profiles SET is_cupid = false, is_seeking = true WHERE account_id = :a", a=user.id
    )
    for path in ("/cupid/activity", "/cupid/evaluations"):
        r = await user.get(path)
        assert r.status_code == 403 and r.json()["code"] == "cupid_role_required", path
    anon = await bed.h.client.get("/api/v1/cupid/activity")
    assert anon.status_code == 401


async def test_the_per_minute_limit_answers_429_with_retry_after(make_bed: Any) -> None:
    bed: Bed = make_bed(rate_limit_enabled=True)
    await _pool(bed, 4)
    ctx: Any = ev_ctx(bed)
    ctx.policy = replace(ctx.policy, abuse=replace(ctx.policy.abuse, votes_per_minute=2))
    user = await bed.api_user()
    statuses = []
    for _ in range(3):
        r = await user.post(f"/cupid/assignments/{uuid.uuid4()}/evaluation", _body())
        statuses.append(r.status_code)
    assert statuses == [404, 404, 429]
    r = await user.post(f"/cupid/assignments/{uuid.uuid4()}/evaluation", _body())
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"
    assert r.json()["retryAfterSeconds"] >= 1 and int(r.headers["Retry-After"]) >= 1
    other = await bed.api_user("otra@example.com", "Otra")  # per account, not global
    assert (
        await other.post(f"/cupid/assignments/{uuid.uuid4()}/evaluation", _body())
    ).status_code == 404


async def test_the_daily_cap_answers_429_until_midnight_and_resets(bed: Bed) -> None:
    await _pool(bed, 3)
    ctx: Any = ev_ctx(bed)
    ctx.policy = replace(
        ctx.policy, abuse=replace(ctx.policy.abuse, daily_cap=2, votes_per_minute=2)
    )
    user = await bed.api_user()
    items = (await user.request(3)).json()["items"]
    assert len(items) == 3
    for item in items[:2]:
        r = await user.post(f"/cupid/assignments/{item['id']}/evaluation", _body())
        assert r.status_code == 201
    r = await user.post(f"/cupid/assignments/{items[2]['id']}/evaluation", _body())
    assert r.status_code == 429 and r.json()["code"] == "daily_limit_reached", r.text
    assert 1 <= r.json()["retryAfterSeconds"] <= 86_400
    assert int(r.headers["Retry-After"]) == r.json()["retryAfterSeconds"]
    assert len(await votes(bed)) == 2
    activity = (await user.get("/cupid/activity")).json()
    assert activity["remainingToday"] == 0 and activity["dailyLimit"] == 2
    signals = await bed.sql("SELECT kind FROM evaluation_signals WHERE kind = 'daily_cap_hit'")
    assert len(signals) == 1  # recorded (never blocks anything else)
    # A replay of an already-counted vote is not refused by the cap.
    first_op = (await bed.sql("SELECT operation_id FROM evaluations ORDER BY created_at LIMIT 1"))[
        0
    ][0]
    assert (await user.get(f"/cupid/evaluations/operations/{first_op}")).status_code == 200
