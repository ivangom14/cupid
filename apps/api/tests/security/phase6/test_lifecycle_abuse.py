"""Phase 6 review: account/consent/role changes, photos of closed assignments, automation abuse."""

import json
import uuid
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from cupid_api.modules.evaluations.bootstrap import build_context
from cupid_api.modules.identity.infrastructure.rate_limiter import InMemoryRateLimiter
from tests.evaluations.helpers import ev_ctx, votes
from tests.matchmaking.helpers import Bed, write_photo_files
from tests.security.phase6.helpers import (
    api_cupid,
    body,
    evaluate,
    first_assignment,
    one_pair,
    problem,
)

pytestmark = pytest.mark.db


# ------------------------------------------------------------------ closed / changed situations
async def test_a_candidate_disabled_or_consent_withdrawn_without_any_hub_event_blocks_the_vote(
    bed: Bed,
) -> None:
    """Live revalidation: no reliance on the account-change notification having arrived."""
    woman, man, _p = await one_pair(bed)
    a, b, c = await api_cupid(bed, 3)
    ia, ib = await first_assignment(a), await first_assignment(b)
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=woman)
    assert (await evaluate(a, ia["id"], body())).status_code == 410
    await bed.sql("UPDATE accounts SET status = 'active' WHERE id = :a", a=woman)
    await bed.sql("UPDATE consent_records SET status = 'withdrawn' WHERE account_id = :a", a=man)
    assert (await evaluate(b, ib["id"], body())).status_code == 410
    assert await votes(bed) == []
    # The pair is not served to anybody new either.
    assert (await c.request(2)).json()["items"] == []


async def test_a_voted_pair_keeps_no_open_door_after_the_account_changes(bed: Bed) -> None:
    woman, _m, _p = await one_pair(bed)
    a, b = await api_cupid(bed, 2)
    ia, ib = await first_assignment(a), await first_assignment(b)
    assert (await evaluate(a, ia["id"], body("fit"))).status_code == 201
    await bed.sql("UPDATE consent_records SET status = 'withdrawn' WHERE account_id = :a", a=woman)
    await bed.refresh(woman)
    # The vote of A stays (history); B's open assignment is gone; A cannot flip or add anything.
    assert (await evaluate(b, ib["id"], body())).status_code == 410
    assert (await evaluate(a, ia["id"], body("no_fit"))).status_code == 409
    assert [v.decision for v in await votes(bed)] == ["fit"]


async def test_invalidating_a_cupids_votes_never_lets_them_vote_that_pair_again(bed: Bed) -> None:
    from cupid_api.modules.evaluations.application.invalidation import invalidate

    _w, _m, pair_id = await one_pair(bed)
    a = (await api_cupid(bed))[0]
    item = await first_assignment(a)
    assert (await evaluate(a, item["id"], body("fit"))).status_code == 201
    await invalidate(
        bed.sm,
        ev_ctx(bed),
        cupid_id=a.id,
        reason="fraud_confirmed",
        actor="revisor",
        now=bed.now,
        confirm=True,
    )
    assert await bed.scalar("SELECT valid_count FROM evaluation_pair_cycles") == 0
    for decision in ("fit", "no_fit"):
        r = await evaluate(a, item["id"], body(decision))
        assert r.status_code in (200, 409), r.text  # a replay/refusal, never a new valid vote
    rows = await votes(bed)
    assert len(rows) == 1 and rows[0].status == "invalidated"
    assert await bed.scalar("SELECT valid_count FROM evaluation_pair_cycles") == 0
    # The assignment engine does not hand the pair to this Cupid again in the cycle.
    assert (await a.request(2)).json()["items"] == []
    del pair_id


async def test_photos_of_closed_assignments_stop_serving(bed: Bed) -> None:
    await one_pair(bed)
    a, b, c = await api_cupid(bed, 3)
    await write_photo_files(bed)
    urls = {}
    items = {}
    for name, user in (("done", a), ("expired", b), ("pair", c)):
        items[name] = await first_assignment(user)
        urls[name] = items[name]["first"]["photos"][0]["urls"]["full"]
        assert (await bed.h.client.get(urls[name])).status_code == 200
    assert (await evaluate(a, items["done"]["id"], body())).status_code == 201
    await bed.sql(
        "UPDATE matchmaking_assignments SET expires_at = :t WHERE id = :i",
        t=bed.now.replace(hour=0, minute=0),
        i=items["expired"]["id"],
    )
    await bed.sql(
        "UPDATE matchmaking_pairs SET status = 'invalidated', invalid_reason = 'consent',"
        " invalidated_at = now()"
    )
    for name in urls:
        r = await bed.h.client.get(urls[name])
        assert r.status_code == 404, name
    unknown = await bed.h.client.get(urls["done"].replace(items["done"]["id"], str(uuid.uuid4())))
    assert unknown.status_code == 404 and problem(unknown) == problem(r)


async def test_the_candidates_own_cupid_activity_is_never_exposed_to_the_pair_member(
    bed: Bed,
) -> None:
    """A person who is a pair member and a Cupid sees only their own activity."""
    woman, _m, _p = await one_pair(bed)
    a = (await api_cupid(bed))[0]
    item = await first_assignment(a)
    await evaluate(a, item["id"], body("no_fit"))
    owner = await bed.api_user("candidata@example.com", "Candidata")
    await bed.sql("UPDATE profiles SET is_cupid = true WHERE account_id = :a", a=owner.id)
    activity = (await owner.get("/cupid/activity")).json()
    assert activity["totals"] == {"evaluated": 0, "fits": 0, "noFits": 0}
    assert (await owner.get("/cupid/evaluations")).json()["items"] == []
    del woman


# ------------------------------------------------------------------ automation abuse
async def _pool(bed: Bed, size: int) -> None:
    bed.config(on_demand_seeds=0)
    for i in range(size):
        await bed.person(f"Ana{i}", born=date(1992, 1, 1 + i))
        await bed.person(f"Beto{i}", gender="man", genders=("woman",), born=date(1991, 5, 1 + i))
    await bed.generate()


async def test_the_daily_cap_lives_in_the_database_and_survives_a_context_restart(
    make_bed: Any, tmp_path: Path
) -> None:
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"abuse": {"daily_cap": 2, "votes_per_minute": 2}}))
    bed: Bed = make_bed(evaluations_policy_file=policy)
    await _pool(bed, 3)
    user = (await api_cupid(bed))[0]
    items = (await user.request(3)).json()["items"]
    assert len(items) == 3
    for item in items[:2]:
        assert (await evaluate(user, item["id"], body())).status_code == 201
    # «Restart»: new context object and a new (empty) in-memory limiter, same database.
    app = bed.h.app
    app.state.evaluations = build_context(app.state.settings, bed.ctx, app.state.identity)
    app.state.identity.limiter = InMemoryRateLimiter(enabled=False)
    assert ev_ctx(bed).policy.abuse.daily_cap == 2
    r = await evaluate(user, items[2]["id"], body())
    assert r.status_code == 429 and r.json()["code"] == "daily_limit_reached"
    assert len(await votes(bed)) == 2


async def test_signals_are_recorded_but_never_block_or_invalidate(bed: Bed) -> None:
    await _pool(bed, 3)
    ctx: Any = ev_ctx(bed)
    ctx.policy = replace(
        ctx.policy,
        abuse=replace(
            ctx.policy.abuse,
            fast_vote_seconds=1000.0,
            burst_votes=3,
            extreme_ratio_min_votes=3,
            extreme_ratio=0.9,
            new_account_days=30,
        ),
    )
    user = (await api_cupid(bed))[0]
    items = (await user.request(3)).json()["items"]
    for item in items:
        r = await evaluate(user, item["id"], body("fit"))
        assert r.status_code == 201, r.text  # every vote still accepted
    kinds = {r.kind for r in await bed.sql("SELECT kind FROM evaluation_signals")}
    assert {"fast_vote", "burst", "extreme_ratio", "new_account"} <= kinds
    assert {v.status for v in await votes(bed)} == {"valid"}
    for row in await bed.sql("SELECT detail FROM evaluation_signals"):
        for value in row.detail.values():
            assert isinstance(value, int | float), row.detail  # figures only
        assert not any(str(x) in json.dumps(row.detail) for x in (user.id, user.email))
