"""Undo / withdraw / recover (ADR 0020 §4): limits, windows, matches and idempotency."""

import uuid
from datetime import timedelta

import pytest

from cupid_api.modules.connections.application.errors import ConnectionError_
from tests.connections.factory import (
    decide_as,
    make_opp,
    matched_opp,
    opp_row,
    part_state,
    revert_as,
)
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _code(coro: object) -> tuple[int, str]:
    try:
        await coro  # type: ignore[misc]
    except ConnectionError_ as exc:
        return exc.status, exc.code.value
    raise AssertionError("expected a ConnectionError_")


async def test_undo_the_latest_decision_within_the_window(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "declined")
    receipt = await revert_as(bed, opp, opp.low, "undo", now=bed.now + timedelta(minutes=5))
    assert receipt.state == "pending" and receipt.kind == "undo"
    row = await part_state(bed, opp.rec[opp.low])
    assert row.state == "pending" and row.decided_at is None and row.reversals == 1
    assert row.recoveries == 0
    # A fresh decision is possible again.
    again = await decide_as(bed, opp, opp.low, "interested")
    assert again.state == "interested"


async def test_undo_after_the_window_is_refused(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "interested")
    late = bed.now + timedelta(minutes=11)
    assert await _code(revert_as(bed, opp, opp.low, "undo", now=late)) == (409, "undo_not_allowed")


async def test_undo_only_the_latest_of_the_callers_decisions(bed: Bed) -> None:
    from cupid_api.modules.connections.application import decisions
    from cupid_api.modules.connections.domain.rules import Decision, RevertKind
    from tests.connections.factory import conn_ctx

    first, second = await make_opp(bed), await make_opp(bed)
    person = first.low
    # Fixture shortcut: the same person also takes part in the second opportunity.
    await bed.sql(
        "UPDATE connection_participants SET account_id = :p WHERE id = :r",
        p=person,
        r=second.rec[second.low],
    )
    rec_first, rec_second = first.rec[person], second.rec[second.low]

    async def decide(rec: uuid.UUID, at_seconds: int) -> None:
        async with bed.sm() as s:
            await decisions.decide(
                s,
                conn_ctx(bed),
                person,
                rec,
                Decision.INTERESTED,
                uuid.uuid4(),
                bed.now + timedelta(seconds=at_seconds),
            )

    async def undo(rec: uuid.UUID) -> object:
        async with bed.sm() as s:
            return await decisions.revert(
                s,
                conn_ctx(bed),
                person,
                rec,
                RevertKind.UNDO,
                uuid.uuid4(),
                bed.now + timedelta(seconds=30),
            )

    await decide(rec_first, 1)
    await decide(rec_second, 2)
    assert await _code(undo(rec_first)) == (409, "undo_not_allowed")  # not the latest any more
    assert (await undo(rec_second)).state == "pending"  # type: ignore[attr-defined]
    assert (await undo(rec_first)).state == "pending"  # type: ignore[attr-defined]  # now the latest


async def test_withdraw_an_interest_at_any_time_while_open(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "interested")
    receipt = await revert_as(bed, opp, opp.low, "withdraw", now=bed.now + timedelta(days=3))
    assert receipt.state == "pending"
    # …and a withdrawal blocks the other person's later acceptance from making a match.
    other = await decide_as(bed, opp, opp.high, "interested")
    assert other.match_id is None
    assert (await opp_row(bed, opp.id)).status == "open"


async def test_withdraw_needs_an_interest_and_undo_needs_a_decision(bed: Bed) -> None:
    opp = await make_opp(bed)
    assert await _code(revert_as(bed, opp, opp.low, "withdraw")) == (409, "undo_not_allowed")
    assert await _code(revert_as(bed, opp, opp.low, "undo")) == (409, "undo_not_allowed")
    await decide_as(bed, opp, opp.low, "declined")
    assert await _code(revert_as(bed, opp, opp.low, "withdraw")) == (409, "undo_not_allowed")


async def test_recover_a_decline_once_outside_the_undo_window(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "declined")
    later = bed.now + timedelta(hours=2)
    receipt = await revert_as(bed, opp, opp.low, "recover", now=later)
    assert receipt.state == "pending"
    row = await part_state(bed, opp.rec[opp.low])
    assert row.reversals == 1 and row.recoveries == 1
    await decide_as(bed, opp, opp.low, "declined", now=later)
    assert await _code(revert_as(bed, opp, opp.low, "recover", now=later + timedelta(hours=1))) == (
        409,
        "undo_not_allowed",
    )


async def test_recover_inside_the_window_does_not_spend_the_allowance(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "declined")
    await revert_as(bed, opp, opp.low, "recover")  # still the latest decision within 10 minutes
    assert (await part_state(bed, opp.rec[opp.low])).recoveries == 0


async def test_reversals_are_limited_per_recommendation(bed: Bed) -> None:
    opp = await make_opp(bed)
    for _ in range(3):
        await decide_as(bed, opp, opp.low, "interested")
        await revert_as(bed, opp, opp.low, "withdraw")
    await decide_as(bed, opp, opp.low, "interested")
    assert await _code(revert_as(bed, opp, opp.low, "withdraw")) == (409, "undo_not_allowed")
    assert (await part_state(bed, opp.rec[opp.low])).reversals == 3


async def test_nothing_reverts_once_there_is_a_match(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    for kind in ("undo", "withdraw", "recover"):
        try:
            await revert_as(bed, opp, opp.low, kind)
        except ConnectionError_ as exc:
            assert (exc.status, exc.code.value, exc.match_id) == (409, "already_matched", match_id)
        else:
            raise AssertionError("a match must not be reversible")
    assert (await part_state(bed, opp.rec[opp.low])).state == "interested"


async def test_a_revert_replay_returns_the_stored_result(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "interested")
    op = uuid.uuid4()
    first = await revert_as(bed, opp, opp.low, "withdraw", op)
    again = await revert_as(bed, opp, opp.low, "withdraw", op)
    assert again.replayed and again.recorded_at == first.recorded_at
    assert (await part_state(bed, opp.rec[opp.low])).reversals == 1
    assert await _code(revert_as(bed, opp, opp.low, "undo", op)) == (409, "operation_id_reused")


async def test_reverting_an_expired_recommendation_is_410(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "interested")
    late = bed.now + timedelta(days=15)
    assert await _code(revert_as(bed, opp, opp.low, "withdraw", now=late)) == (
        410,
        "recommendation_expired",
    )
    assert (await opp_row(bed, opp.id)).status == "closed"


async def test_a_foreign_recommendation_cannot_be_reverted(bed: Bed) -> None:
    from cupid_api.modules.connections.application import decisions
    from cupid_api.modules.connections.domain.rules import RevertKind
    from tests.connections.factory import conn_ctx

    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.high, "interested")
    async with bed.sm() as s:
        assert await _code(
            decisions.revert(
                s,
                conn_ctx(bed),
                opp.low,
                opp.rec[opp.high],
                RevertKind.WITHDRAW,
                uuid.uuid4(),
                bed.now,
            )
        ) == (404, "recommendation_not_found")
    assert (await part_state(bed, opp.rec[opp.high])).state == "interested"
