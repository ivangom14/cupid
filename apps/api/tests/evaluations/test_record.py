"""Recording an evaluation: the happy paths, every rejection and the database guarantees."""

import uuid
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError

from cupid_api.modules.matchmaking.application.errors import AssignmentError
from cupid_api.modules.matchmaking.presentation.schemas import MatchmakingErrorCode
from tests.evaluations.helpers import (
    assigned,
    cupid,
    cupids,
    cycle_row,
    one_pair,
    vote,
    vote_new,
    votes,
)
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _expect(coro: Any, code: MatchmakingErrorCode, status: int) -> AssignmentError:
    with pytest.raises(AssignmentError) as caught:
        await coro
    assert caught.value.code == code and caught.value.status == status
    return caught.value


async def test_a_fit_is_recorded_everywhere_in_one_transaction(bed: Bed) -> None:
    woman, man, pair_id = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    op = uuid.uuid4()
    receipt = await vote(bed, c, item.assignment.id, "fit", op)
    assert receipt.replayed is False and receipt.operation_id == op
    assert receipt.decision.value == "fit" and receipt.recorded_at == bed.now
    assert (receipt.activity.evaluated, receipt.activity.fits, receipt.activity.no_fits) == (
        1,
        1,
        0,
    )

    [row] = await votes(bed)
    assert (row.cupid_account_id, row.pair_id, row.assignment_id, row.cycle) == (
        c,
        pair_id,
        item.assignment.id,
        1,
    )
    assert (row.member_low, row.member_high) == tuple(sorted((woman, man)))
    assert row.decision == "fit" and row.status == "valid" and row.invalid_reason is None
    assert row.operation_id == op and row.created_at == bed.now
    assert (row.policy_version, row.cycle_policy_version, row.engine_version) == (
        "sup-1",
        "cyc-1",
        "mm-1",
    )
    assert row.assignment_delivered_at is not None

    assignment = (await bed.assignments(c))[0]
    assert assignment.status == "completed" and assignment.close_reason == "evaluated"
    assert assignment.viewed_at is not None  # a vote implies the pair was seen
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits, cycle.valid_count, cycle.distinct_cupids) == (1, 0, 1, 1)
    assert cycle.support_state == "collecting" and cycle.first_vote_at == bed.now
    assert cycle.baseline_low is not None and cycle.baseline_high is not None
    pair = await bed.pair_status(woman, man)
    assert pair.evaluation_open is True and pair.evaluation_priority == 1
    assert pair.assigned_count == 1  # the plaza is KEPT: the pair has one more evaluation
    assert pair.viewed_count == 1
    for person in (woman, man):
        assert (await bed.exposure(person)) == (1, 1)
        assert (
            await bed.scalar(
                "SELECT evaluated FROM matchmaking_exposure WHERE account_id = :a", a=person
            )
            == 1
        )
    day = (await bed.sql("SELECT * FROM evaluation_cupid_daily WHERE cupid_account_id = :c", c=c))[
        0
    ]
    assert (day.fits, day.no_fits, day.day) == (1, 0, bed.now.date())


async def test_a_no_fit_counts_as_a_no_fit(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    receipt = await vote_new(bed, await cupid(bed, "C0"), "no_fit")
    assert (receipt.activity.fits, receipt.activity.no_fits) == (0, 1)
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits) == (0, 1)


async def test_unknown_foreign_and_wrong_cupid_assignments_are_the_same_404(bed: Bed) -> None:
    await one_pair(bed)
    mine, theirs = await cupid(bed, "Mine"), await cupid(bed, "Theirs")
    item = await assigned(bed, theirs)
    a = await _expect(
        vote(bed, mine, item.assignment.id), MatchmakingErrorCode.ASSIGNMENT_NOT_FOUND, 404
    )
    b = await _expect(vote(bed, mine, uuid.uuid4()), MatchmakingErrorCode.ASSIGNMENT_NOT_FOUND, 404)
    assert a.detail == b.detail == "Not found."
    assert await votes(bed) == []
    assert (await bed.assignments(theirs))[0].status == "assigned"  # untouched


async def test_an_expired_assignment_is_410_and_nothing_is_recorded(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    bed.h.clock.advance(minutes=31)
    await _expect(vote(bed, c, item.assignment.id), MatchmakingErrorCode.ASSIGNMENT_EXPIRED, 410)
    assert await votes(bed) == [] and await cycle_row(bed, pair_id) is None


async def test_an_invalidated_pair_rejects_the_vote_with_410(bed: Bed) -> None:
    woman, _m, _p = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    await bed.sql(
        "UPDATE search_preferences SET age_min = 40, age_max = 50, version = version + 1 WHERE account_id = :a",
        a=woman,
    )
    await bed.refresh(woman)
    await _expect(
        vote(bed, c, item.assignment.id), MatchmakingErrorCode.ASSIGNMENT_UNAVAILABLE, 410
    )
    assert await votes(bed) == []


async def test_a_consent_withdrawal_rejects_the_vote_with_410(bed: Bed) -> None:
    woman, _m, _p = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    await bed.sql("UPDATE consent_records SET status = 'withdrawn' WHERE account_id = :a", a=woman)
    await bed.refresh(woman)
    await _expect(
        vote(bed, c, item.assignment.id), MatchmakingErrorCode.ASSIGNMENT_UNAVAILABLE, 410
    )
    assert await votes(bed) == []


async def test_a_cupid_without_the_role_gets_403(bed: Bed) -> None:
    await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    await bed.sql(
        "UPDATE profiles SET is_cupid = false, is_seeking = true WHERE account_id = :a", a=c
    )
    await _expect(vote(bed, c, item.assignment.id), MatchmakingErrorCode.CUPID_ROLE_REQUIRED, 403)
    assert await votes(bed) == []


async def test_a_disabled_cupid_cannot_vote(bed: Bed) -> None:
    await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=c)
    await _expect(vote(bed, c, item.assignment.id), MatchmakingErrorCode.CUPID_ROLE_REQUIRED, 403)
    assert await votes(bed) == []


async def test_a_completed_assignment_no_longer_serves_photos(bed: Bed) -> None:
    from tests.matchmaking.helpers import write_photo_files

    await one_pair(bed)
    user = await bed.api_user("cupido@example.com", "Cupido")
    await write_photo_files(bed)
    batch = (await user.request(1)).json()["items"][0]
    url = batch["first"]["photos"][0]["urls"]["full"]
    assert (await bed.h.client.get(url)).status_code == 200
    r = await user.post(
        f"/cupid/assignments/{batch['id']}/evaluation",
        {"decision": "fit", "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 201, r.text
    assert (await bed.h.client.get(url)).status_code == 404  # same 404 as any closed assignment


# ---------------------------------------------------------------- idempotency
async def test_the_same_operation_repeated_returns_the_original_result(bed: Bed) -> None:
    await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    op = uuid.uuid4()
    first = await vote(bed, c, item.assignment.id, "fit", op)
    bed.h.clock.advance(minutes=5)
    again = await vote(bed, c, item.assignment.id, "fit", op)  # lost response, same retry
    assert again.replayed is True and again.recorded_at == first.recorded_at
    assert again.activity.evaluated == 1 and len(await votes(bed)) == 1


async def test_the_same_operation_with_another_decision_or_assignment_is_409_reused(
    bed: Bed,
) -> None:
    await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    op = uuid.uuid4()
    await vote(bed, c, item.assignment.id, "fit", op)
    await _expect(
        vote(bed, c, item.assignment.id, "no_fit", op),
        MatchmakingErrorCode.OPERATION_ID_REUSED,
        409,
    )
    await _expect(
        vote(bed, c, uuid.uuid4(), "fit", op), MatchmakingErrorCode.OPERATION_ID_REUSED, 409
    )
    assert len(await votes(bed)) == 1
    kinds = [r.kind for r in await bed.sql("SELECT kind FROM evaluation_signals")]
    assert kinds.count("op_reuse_attempt") == 2


async def test_another_operation_with_the_same_decision_is_a_replay(bed: Bed) -> None:
    await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    await vote(bed, c, item.assignment.id, "fit")
    second = await vote(bed, c, item.assignment.id, "fit")  # double tap: gesture + button
    assert second.replayed is True and second.activity.evaluated == 1
    assert len(await votes(bed)) == 1


async def test_another_operation_with_another_decision_is_409_and_never_replaces(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    await vote(bed, c, item.assignment.id, "fit")
    await _expect(
        vote(bed, c, item.assignment.id, "no_fit"), MatchmakingErrorCode.EVALUATION_CONFLICT, 409
    )
    [row] = await votes(bed)
    assert row.decision == "fit"
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits) == (1, 0)
    kinds = [r.kind for r in await bed.sql("SELECT kind FROM evaluation_signals")]
    assert kinds.count("conflict_attempt") == 1


async def test_an_operation_id_is_scoped_to_its_cupid(bed: Bed) -> None:
    await one_pair(bed)
    a, b = await cupid(bed, "A"), await cupid(bed, "B")
    op = uuid.uuid4()
    await vote(bed, a, (await assigned(bed, a)).assignment.id, "fit", op)
    receipt = await vote(bed, b, (await assigned(bed, b)).assignment.id, "no_fit", op)
    assert receipt.replayed is False and len(await votes(bed)) == 2  # no leak across Cupids


# ---------------------------------------------------------------- one vote per cycle
async def test_a_cupid_cannot_evaluate_the_same_pair_twice_in_a_cycle(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    await vote(bed, c, item.assignment.id, "no_fit")
    again = await bed.assign(c, 3)
    assert again.items == []  # the evaluated pair never comes back to the same Cupid
    with pytest.raises(IntegrityError):  # and the database says so too
        await bed.sql(
            "INSERT INTO evaluations (id, operation_id, cupid_account_id, pair_id, member_low,"
            " member_high, assignment_id, cycle, decision, policy_version, cycle_policy_version,"
            " engine_version) SELECT gen_random_uuid(), gen_random_uuid(), cupid_account_id,"
            " pair_id, member_low, member_high, NULL, cycle, 'fit', 'sup-1', 'cyc-1', 'mm-1'"
            " FROM evaluations"
        )
    assert len(await votes(bed)) == 1 and pair_id is not None


# ---------------------------------------------------------------- database guarantees
async def test_a_cupid_cannot_evaluate_a_pair_they_belong_to_not_even_by_sql(bed: Bed) -> None:
    woman, man, pair_id = await one_pair(bed)
    low, high = sorted((woman, man))
    # An assignment that violates the application rules (a member «assigned» to their own pair):
    assignment_id = uuid.uuid4()
    await bed.sql(
        "INSERT INTO matchmaking_assignments (id, pair_id, cupid_account_id, status,"
        " pair_revision, engine_version, expires_at) VALUES (:i, :p, :c, 'assigned', 1, 'mm-1',"
        " now() + interval '1 hour')",
        i=assignment_id,
        p=pair_id,
        c=woman,
    )
    with pytest.raises(IntegrityError, match="no_self_evaluation"):
        await bed.sql(
            "INSERT INTO evaluations (id, operation_id, cupid_account_id, pair_id, member_low,"
            " member_high, assignment_id, cycle, decision, policy_version, cycle_policy_version,"
            " engine_version) VALUES (gen_random_uuid(), gen_random_uuid(), :c, :p, :l, :h, :a,"
            " 1, 'fit', 'sup-1', 'cyc-1', 'mm-1')",
            c=woman,
            p=pair_id,
            l=low,
            h=high,
            a=assignment_id,
        )
    assert await votes(bed) == []


async def test_a_vote_must_name_its_real_assignment_and_members(bed: Bed) -> None:
    woman, man, pair_id = await one_pair(bed)
    c, other = await cupid(bed, "C0"), await cupid(bed, "C1")
    item = await assigned(bed, c)
    low, high = sorted((woman, man))
    base = (
        "INSERT INTO evaluations (id, operation_id, cupid_account_id, pair_id, member_low,"
        " member_high, assignment_id, cycle, decision, policy_version, cycle_policy_version,"
        " engine_version) VALUES (gen_random_uuid(), gen_random_uuid(), :c, :p, :l, :h, :a, :y,"
        " :d, 'sup-1', 'cyc-1', 'mm-1')"
    )
    good = {"c": c, "p": pair_id, "l": low, "h": high, "a": item.assignment.id, "y": 1, "d": "fit"}
    for change in (
        {"c": other},  # the assignment belongs to another Cupid
        {"y": 2},  # another cycle than the assignment's
        {"l": low, "h": other},  # members that are not the pair's
        {"d": "maybe"},  # not a binary decision
        {"a": uuid.uuid4()},  # an assignment that does not exist
    ):
        with pytest.raises(IntegrityError):
            await bed.sql(base, **{**good, **change})
    await bed.sql(base, **good)  # the faithful one is accepted
    assert len(await votes(bed)) == 1


async def test_the_status_columns_are_consistent_by_constraint(bed: Bed) -> None:
    await one_pair(bed)
    await vote_new(bed, await cupid(bed, "C0"))
    for statement in (
        "UPDATE evaluations SET status = 'invalidated'",  # no reason
        "UPDATE evaluations SET invalid_reason = 'fraud_confirmed'",  # valid with a reason
        "UPDATE evaluations SET cupid_account_id = NULL",  # anonymous but still valid
    ):
        with pytest.raises(IntegrityError):
            await bed.sql(statement)


async def test_a_transaction_that_fails_midway_leaves_nothing_behind(
    bed: Bed, monkeypatch: pytest.MonkeyPatch
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    from cupid_api.modules.matchmaking.application import evaluation_hooks as hooks

    async def boom(*_a: Any, **_k: Any) -> bool:
        raise RuntimeError("simulated failure after the vote was written")

    monkeypatch.setattr(hooks, "set_pair_evaluation_state", boom)
    with pytest.raises(RuntimeError):
        await vote(bed, c, item.assignment.id)
    monkeypatch.undo()
    assert await votes(bed) == [] and await cycle_row(bed, pair_id) is None
    assert await bed.sql("SELECT * FROM evaluation_cupid_daily") == []
    assert (await bed.assignments(c))[0].status == "assigned"  # still open: it can be retried
    assert await bed.scalar("SELECT coalesce(sum(evaluated), 0) FROM matchmaking_exposure") == 0
    ok = await vote(bed, c, item.assignment.id)  # and the retry works
    assert ok.replayed is False and len(await votes(bed)) == 1


async def test_voting_does_not_change_the_other_cupids_assignments(bed: Bed) -> None:
    await one_pair(bed)
    a, b = await cupids(bed, 2)
    item_a, item_b = await assigned(bed, a), await assigned(bed, b)
    await vote(bed, a, item_a.assignment.id)
    assert (await bed.assignments(b))[0].status == "assigned"  # still votable
    await vote(bed, b, item_b.assignment.id)
    assert (await bed.sql("SELECT count(*) FROM evaluations"))[0][0] == 2
