"""Phase 8 review — blocks: nobody can tell whether a handle was unknown, foreign, or blocked; the
blocked person is never told and sees the same as with any other cause; duplicates and races."""

import asyncio
import uuid
from typing import Any

import pytest

from tests.matchmaking.helpers import Bed
from tests.security.phase8.helpers import blob, block, op, problem, trio

pytestmark = pytest.mark.db


async def test_block_answers_the_same_404_for_unknown_foreign_and_reserved_handles(
    bed: Bed,
) -> None:
    t = await trio(bed)
    answers = {
        "unknown": await block(t.eve, uuid.uuid4()),
        "foreign recommendation": await block(t.eve, t.rec_ana),
        "other side's recommendation": await block(t.ana, t.rec_ben),
        "reserved kind": await block(t.ana, t.rec_ana, kind="message"),
        "match unknown": await block(t.ana, uuid.uuid4(), kind="match"),
        "photo without via": await t.ana.post(
            "/safety/blocks",
            {"target": {"kind": "photo", "id": t.rec_ana, "position": 0}, "operationId": op()},
        ),
    }
    shapes = {label: (r.status_code, problem(r)) for label, r in answers.items()}
    first = next(iter(shapes.values()))
    assert first[0] == 404 and first[1]["code"] == "target_not_found"
    for label, shape in shapes.items():
        assert shape == first, label
    assert await bed.scalar("SELECT count(*) FROM user_blocks") == 0


async def test_nothing_the_blocked_person_reads_says_blocked(bed: Bed) -> None:
    t = await trio(bed)
    assert (await block(t.ana, t.rec_ana)).status_code == 201
    seen: dict[str, Any] = {}
    for label, path in (
        ("rec", f"/recommendations/{t.rec_ben}"),
        ("feed", "/recommendations"),
        ("matches", "/matches"),
        ("blocks", "/safety/blocks"),
        ("status", "/safety/status"),
    ):
        r = await t.ben.get(path)
        seen[label] = (r.status_code, r.json())
    text = blob(seen).lower()
    for word in ("bloque", "blocked", "blocker", str(t.ana.id), t.ana.email):
        assert word not in text, word
    assert seen["blocks"][1]["items"] == []  # nothing about who blocked him
    assert seen["status"][1]["suspended"] is False and seen["status"][1]["restricted"] == []


async def test_block_effect_is_indistinguishable_from_other_closures_for_the_blocked(
    bed: Bed,
) -> None:
    """Two fresh worlds: in one Ana blocks Ben, in the other Ana's consent is withdrawn. Ben's view
    of his recommendation is identical in status code and error code."""
    t1 = await trio(bed)
    await block(t1.ana, t1.rec_ana)
    r_block = await t1.ben.get(f"/recommendations/{t1.rec_ben}")
    feed_block = (await t1.ben.get("/recommendations")).json()
    # world 2: another opportunity where the counterpart simply withdrew from the app
    from tests.security.phase7.helpers import couple, withdraw_consent

    cleo, dan, opp2 = await couple(bed, 1, ("Cleo", "Dan"))
    await withdraw_consent(bed, cleo.id)
    r_other = await dan.get(f"/recommendations/{opp2.rec[dan.id]}")
    feed_other = (await dan.get("/recommendations")).json()
    assert r_block.status_code == r_other.status_code
    assert r_block.json().get("code") == r_other.json().get("code")
    assert feed_block["items"] == feed_other["items"] == []


async def test_block_out_exposes_only_a_first_name_never_an_account_id(bed: Bed) -> None:
    t = await trio(bed)
    r = await block(t.ana, t.rec_ana)
    assert r.status_code == 201
    out = r.json()
    assert set(out) == {"id", "createdAt", "person", "source"}
    assert set(out["person"]) == {"firstName"}
    listing = (await t.ana.get("/safety/blocks")).json()
    for needle in (str(t.ben.id), t.ben.email, "accountId", "blockerId", "blockedId"):
        assert needle not in blob(listing)
    # Ben has no «blocked by» listing, whatever the query string says
    for qs in ("", "?direction=incoming", "?blockedBy=me", "?limit=50"):
        r = await t.ben.get(f"/safety/blocks{qs}")
        assert r.status_code in (200, 422) and (r.status_code == 422 or r.json()["items"] == [])


async def test_unblocking_somebody_elses_block_is_the_same_404_as_an_unknown_one(bed: Bed) -> None:
    t = await trio(bed)
    block_id = (await block(t.ana, t.rec_ana)).json()["id"]
    h = bed.h.client
    foreign = await h.delete(f"/api/v1/safety/blocks/{block_id}", headers=t.ben.headers())
    unknown = await h.delete(f"/api/v1/safety/blocks/{uuid.uuid4()}", headers=t.ben.headers())
    assert foreign.status_code == unknown.status_code == 404
    assert problem(foreign) == problem(unknown)
    assert await bed.scalar("SELECT status FROM user_blocks WHERE id = :i", i=block_id) == "active"
    # the owner lifts it (204), and repeating is idempotent (204)
    mine = await h.delete(f"/api/v1/safety/blocks/{block_id}", headers=t.ana.headers())
    again = await h.delete(f"/api/v1/safety/blocks/{block_id}", headers=t.ana.headers())
    assert mine.status_code == again.status_code == 204


async def test_a_block_cannot_be_placed_on_oneself(bed: Bed) -> None:
    t = await trio(bed)
    from tests.safety.helpers import block_by_account

    with pytest.raises(Exception):  # noqa: B017  (service or CHECK constraint)
        await block_by_account(bed, t.ana.id, t.ana.id)
    assert await bed.scalar("SELECT count(*) FROM user_blocks") == 0


async def test_concurrent_duplicate_blocks_through_http_create_one_row(bed: Bed) -> None:
    t = await trio(bed)
    results = await asyncio.gather(*(block(t.ana, t.rec_ana) for _ in range(6)))
    codes = sorted(r.status_code for r in results)
    assert codes.count(201) == 1 and codes.count(200) == 5, codes
    assert await bed.scalar("SELECT count(*) FROM user_blocks WHERE status = 'active'") == 1
    assert len({r.json()["id"] for r in results}) == 1


async def test_mutual_concurrent_blocks_through_http_both_succeed_and_do_not_deadlock(
    bed: Bed,
) -> None:
    t = await trio(bed)
    results = await asyncio.gather(block(t.ana, t.rec_ana), block(t.ben, t.rec_ben))
    assert [r.status_code for r in results] == [201, 201], [r.text for r in results]
    assert await bed.scalar("SELECT count(*) FROM user_blocks WHERE status = 'active'") == 2
