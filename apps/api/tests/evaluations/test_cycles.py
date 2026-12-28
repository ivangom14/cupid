"""Evaluation cycles (ADR 0018): minor vs material changes, the 14-day rule, limits, history."""

import uuid
from dataclasses import replace
from typing import Any

import pytest

from cupid_api.modules.evaluations.application.cycles import sweep_cycles
from cupid_api.modules.matchmaking.application.errors import AssignmentError
from tests.evaluations.helpers import (
    assigned,
    cupid,
    cycle_row,
    ev_ctx,
    one_pair,
    vote,
    vote_new,
)
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db

NEW_BIO = "Trabajo en una galería de arte moderno y colecciono discos de vinilo antiguos."


async def _publish(bed: Bed, who: uuid.UUID, reason: str = "profile") -> None:
    """Tell the account-change hub that `who` changed (what profiles/photos do after a write)."""
    async with bed.sm() as s:
        await bed.h.app.state.account_changes.publish(s, who, reason)
        await s.commit()


async def _sweep(bed: Bed) -> Any:
    return await sweep_cycles(bed.sm, ev_ctx(bed), bed.now)


async def _first_cycle_with_one_vote(bed: Bed) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    woman, man, pair_id = await one_pair(bed)
    await vote_new(bed, await cupid(bed, "C0"), "fit")
    return woman, man, pair_id


async def _pair_cycle(bed: Bed, pair_id: uuid.UUID) -> int:
    return int(
        await bed.scalar("SELECT evaluation_cycle FROM matchmaking_pairs WHERE id = :p", p=pair_id)
    )


async def test_a_minor_change_opens_no_cycle(bed: Bed) -> None:
    woman, _m, pair_id = await _first_cycle_with_one_vote(bed)
    await bed.sql(
        "UPDATE profiles SET bio = 'Me gusta caminar mucho.' WHERE account_id = :a", a=woman
    )
    await bed.sql(
        "INSERT INTO profile_interests (account_id, interest_id, position) VALUES (:a, 'plans', 4)",
        a=woman,
    )
    await _publish(bed, woman)
    assert (await cycle_row(bed, pair_id)).material_change_at is None
    bed.h.clock.advance(days=30)
    report = await _sweep(bed)
    assert report.opened == 0 and await _pair_cycle(bed, pair_id) == 1


async def test_a_material_change_before_14_days_is_noted_and_opens_the_cycle_later(
    bed: Bed,
) -> None:
    woman, _m, pair_id = await _first_cycle_with_one_vote(bed)
    bed.h.clock.advance(days=3)
    await bed.sql("UPDATE profiles SET bio = :b WHERE account_id = :a", b=NEW_BIO, a=woman)
    await _publish(bed, woman)
    cycle = await cycle_row(bed, pair_id)
    assert cycle.material_change_at == bed.now and cycle.material_change_reasons == ["bio"]
    assert (await _sweep(bed)).opened == 0  # too early: the cycle is only 3 days old
    assert await _pair_cycle(bed, pair_id) == 1
    bed.h.clock.advance(days=12)  # 15 days after the opening
    report = await _sweep(bed)
    assert report.opened == 1 and report.pairs == [(pair_id, 2)]
    assert await _pair_cycle(bed, pair_id) == 2
    old, new = await cycle_row(bed, pair_id, 1), await cycle_row(bed, pair_id, 2)
    assert (old.status, old.close_reason, old.closed_at) == (
        "superseded",
        "material_change",
        bed.now,
    )
    assert (new.status, new.support_state, new.valid_count) == ("open", "pending", 0)
    assert old.valid_count == 1 and old.fits == 1  # the history is kept whole
    pair = (await bed.pair_rows())[0]
    assert (pair.assigned_count, pair.evaluation_open, pair.evaluation_priority) == (0, True, 0)
    audit = await bed.sql("SELECT detail FROM evaluation_audit WHERE action = 'new_cycle'")
    assert audit[0].detail["changes"] == ["bio"] and audit[0].detail["to"] == 2
    assert (await _sweep(bed)).opened == 0  # idempotent


async def test_a_cupid_can_evaluate_the_pair_again_in_the_new_cycle(bed: Bed) -> None:
    woman, _m, pair_id = await one_pair(bed)
    c = await cupid(bed, "C0")
    old_item = await assigned(bed, c)
    await vote(bed, c, old_item.assignment.id, "fit")
    other = await cupid(bed, "C1")
    stale = await assigned(bed, other)  # delivered in cycle 1, never voted
    bed.h.clock.advance(minutes=10)
    await bed.sql("UPDATE profiles SET bio = :b WHERE account_id = :a", b=NEW_BIO, a=woman)
    await _publish(bed, woman)
    bed.h.clock.advance(days=15)
    assert (await _sweep(bed)).opened == 1
    # The assignment of the previous cycle is closed and no longer valid.
    assert (await bed.assignments(other))[0].close_reason == "new_cycle"
    with pytest.raises(AssignmentError) as caught:
        await vote(bed, other, stale.assignment.id)
    assert caught.value.status in (404, 410)
    # Both Cupids can now be assigned the pair again, in cycle 2.
    item = await assigned(bed, c)
    assert item.pair.id == pair_id and item.assignment.evaluation_cycle == 2
    receipt = await vote(bed, c, item.assignment.id, "no_fit")
    assert receipt.replayed is False
    rows = await bed.sql(
        "SELECT cycle, decision FROM evaluations WHERE cupid_account_id = :c ORDER BY cycle", c=c
    )
    assert [(r.cycle, r.decision) for r in rows] == [(1, "fit"), (2, "no_fit")]
    assert (await cycle_row(bed, pair_id, 2)).no_fits == 1


async def test_alternating_seeking_does_not_restart_the_cycle(bed: Bed) -> None:
    woman, _m, pair_id = await _first_cycle_with_one_vote(bed)
    for _ in range(3):
        await bed.sql(
            "UPDATE profiles SET is_seeking = false, is_cupid = true WHERE account_id = :a", a=woman
        )
        await bed.refresh(woman)
        await _publish(bed, woman, "roles")
        assert (await bed.pair_status(woman, _m)).status == "invalidated"
        await bed.sql("UPDATE profiles SET is_seeking = true WHERE account_id = :a", a=woman)
        await bed.refresh(woman)
        await _publish(bed, woman, "roles")
        bed.h.clock.advance(days=20)
    assert (await bed.pair_status(woman, _m)).status == "active"  # reactivated
    assert (await _sweep(bed)).opened == 0
    assert await _pair_cycle(bed, pair_id) == 1
    cycle = await cycle_row(bed, pair_id)
    assert cycle.valid_count == 1 and cycle.material_change_at is None  # its vote still counts


async def test_reverting_a_change_clears_the_note(bed: Bed) -> None:
    woman, _m, pair_id = await _first_cycle_with_one_vote(bed)
    original = (await bed.sql("SELECT bio FROM profiles WHERE account_id = :a", a=woman))[0].bio
    await bed.sql("UPDATE profiles SET bio = :b WHERE account_id = :a", b=NEW_BIO, a=woman)
    await _publish(bed, woman)
    assert (await cycle_row(bed, pair_id)).material_change_at is not None
    await bed.sql("UPDATE profiles SET bio = :b WHERE account_id = :a", b=original, a=woman)
    await _publish(bed, woman)
    assert (await cycle_row(bed, pair_id)).material_change_at is None


async def test_a_new_main_photo_is_material(bed: Bed) -> None:
    woman, _m, pair_id = await _first_cycle_with_one_vote(bed)
    await bed.sql(
        "UPDATE profile_photos SET status = 'deleted', deleted_at = now(), position = NULL WHERE account_id = :a",
        a=woman,
    )
    await bed.sql(
        "INSERT INTO profile_photos (id, account_id, client_upload_id, status, position,"
        " storage_key, width, height, byte_size, ready_at) VALUES (gen_random_uuid(), :a,"
        " gen_random_uuid(), 'ready', 0, :k, 800, 1000, 100, now())",
        a=woman,
        k=uuid.uuid4().hex,
    )
    await _publish(bed, woman, "photos")
    cycle = await cycle_row(bed, pair_id)
    assert "photos" in cycle.material_change_reasons


async def test_no_more_than_max_cycles(bed: Bed) -> None:
    woman, _m, pair_id = await one_pair(bed)
    ctx = ev_ctx(bed)
    ctx.policy = replace(ctx.policy, cycle=replace(ctx.policy.cycle, max_cycles=2))
    bios = ["alfa beta gamma delta epsilon", "zeta eta theta iota kappa", "lambda mu nu xi omicron"]
    opened = []
    for n in (1, 2):
        c = await cupid(bed, f"C{n}")
        await vote(bed, c, (await assigned(bed, c)).assignment.id, "fit")
        await bed.sql("UPDATE profiles SET bio = :b WHERE account_id = :a", b=bios[n], a=woman)
        await _publish(bed, woman)
        bed.h.clock.advance(days=15)
        opened.append((await _sweep(bed)).opened)
    assert opened == [1, 0]  # the second cycle is the last one
    assert await _pair_cycle(bed, pair_id) == 2


async def test_a_cycle_with_votes_expires_by_age(bed: Bed) -> None:
    _w, _m, pair_id = await _first_cycle_with_one_vote(bed)
    bed.h.clock.advance(days=181)
    report = await _sweep(bed)
    assert report.opened == 1 and report.expired == 1
    old = await cycle_row(bed, pair_id, 1)
    assert (old.status, old.close_reason) == ("expired", "expired")
    assert await _pair_cycle(bed, pair_id) == 2


async def test_a_cycle_without_votes_never_restarts(bed: Bed) -> None:
    woman, _m, pair_id = await one_pair(bed)
    await bed.sql(
        "INSERT INTO evaluation_pair_cycles (pair_id, cycle, policy_version, cycle_policy_version, opened_at) VALUES (:p, 1, 'sup-1', 'cyc-1', :t)",
        p=pair_id,
        t=bed.now,
    )
    bed.h.clock.advance(days=400)
    assert (await _sweep(bed)).opened == 0
    assert woman is not None


async def test_an_invalidated_pair_keeps_its_cycle_and_does_not_open_new_ones(bed: Bed) -> None:
    woman, man, pair_id = await _first_cycle_with_one_vote(bed)
    await bed.sql(
        "UPDATE search_preferences SET age_min = 40, age_max = 50, version = version + 1 WHERE account_id = :a",
        a=woman,
    )
    await bed.refresh(woman)
    assert (await bed.pair_status(woman, man)).status == "invalidated"
    bed.h.clock.advance(days=200)
    assert (await _sweep(bed)).opened == 0  # nothing to restart while the pair is not valid
    assert await _pair_cycle(bed, pair_id) == 1


async def test_two_sweeps_at_once_open_the_cycle_once(bed: Bed) -> None:
    import asyncio

    _w, _m, pair_id = await _first_cycle_with_one_vote(bed)
    bed.h.clock.advance(days=181)
    results = await asyncio.gather(_sweep(bed), _sweep(bed), _sweep(bed))
    assert sum(r.opened for r in results) == 1
    assert await _pair_cycle(bed, pair_id) == 2
    assert await bed.scalar("SELECT count(*) FROM evaluation_pair_cycles") == 2
