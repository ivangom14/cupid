"""Individual decisions and the creation of the match (ADR 0020 §1-§3), real PostgreSQL."""

import uuid
from datetime import timedelta

import pytest

from cupid_api.modules.connections.application.errors import ConnectionError_
from tests.connections.factory import (
    decide_as,
    events,
    make_opp,
    matches,
    operations_of,
    opp_row,
    pair_lock,
    part_state,
)
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _code(coro: object) -> tuple[int, str]:
    try:
        await coro  # type: ignore[misc]
    except ConnectionError_ as exc:
        return exc.status, exc.code.value
    raise AssertionError("expected a ConnectionError_")


async def test_one_acceptance_alone_is_not_a_match(bed: Bed) -> None:
    opp = await make_opp(bed)
    receipt = await decide_as(bed, opp, opp.low, "interested")
    assert receipt.state == "interested" and receipt.match_id is None and not receipt.replayed
    assert (await part_state(bed, opp.rec[opp.low])).state == "interested"
    assert (await part_state(bed, opp.rec[opp.high])).state == "pending"
    assert await matches(bed) == []
    assert (await opp_row(bed, opp.id)).status == "open"
    assert len(await events(bed, "decision_recorded")) == 1


async def test_two_acceptances_make_exactly_one_match(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low)
    receipt = await decide_as(bed, opp, opp.high)
    assert receipt.match_id is not None and receipt.match_status == "active"
    [match] = await matches(bed)
    assert match.id == receipt.match_id and match.status == "active"
    assert (match.account_low, match.account_high) == (opp.low, opp.high)
    assert match.opportunity_id == opp.id and match.pair_id == opp.pair_id
    assert match.ended_by is None and match.rules_version == "rec-1"
    row = await opp_row(bed, opp.id)
    assert row.status == "matched" and row.matched_at is not None
    assert await pair_lock(bed, opp.pair_id) == "matched"
    [event] = await events(bed, "match_created")
    assert event.match_id == match.id and event.opportunity_id == opp.id


async def test_acceptance_plus_decline_makes_no_match_and_hides_the_decline(bed: Bed) -> None:
    opp = await make_opp(bed)
    first = await decide_as(bed, opp, opp.low, "interested")
    await decide_as(bed, opp, opp.high, "declined")
    assert await matches(bed) == []
    # The opportunity stays open (a decline never closes it early) and the first person's own
    # recommendation is exactly as before.
    assert (await opp_row(bed, opp.id)).status == "open"
    again = await decide_as(bed, opp, opp.low, "interested", first.operation_id)
    assert again.replayed and again.state == "interested" and again.match_id is None


async def test_replays_return_the_original_result_and_change_nothing(bed: Bed) -> None:
    opp = await make_opp(bed)
    op = uuid.uuid4()
    first = await decide_as(bed, opp, opp.low, "interested", op)
    again = await decide_as(bed, opp, opp.low, "interested", op)
    assert again.replayed and again.recorded_at == first.recorded_at and again.state == "interested"
    assert len(await events(bed, "decision_recorded")) == 1
    assert len(await operations_of(bed, opp.low)) == 1


async def test_the_same_operation_id_for_another_request_is_reused(bed: Bed) -> None:
    opp = await make_opp(bed)
    op = uuid.uuid4()
    await decide_as(bed, opp, opp.low, "interested", op)
    assert await _code(decide_as(bed, opp, opp.low, "declined", op)) == (409, "operation_id_reused")
    # Operation ids are per account: the other person can use the same UUID for their own request.
    other = await decide_as(bed, opp, opp.high, "interested", op)
    assert not other.replayed and other.match_id is not None


async def test_the_same_decision_with_a_new_operation_is_a_200_replay(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "declined")
    again = await decide_as(bed, opp, opp.low, "declined")
    assert again.replayed and again.state == "declined"
    assert len(await events(bed, "decision_recorded")) == 1  # nothing new was recorded


async def test_a_different_decision_needs_an_undo_first(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "declined")
    assert await _code(decide_as(bed, opp, opp.low, "interested")) == (409, "decision_conflict")
    assert (await part_state(bed, opp.rec[opp.low])).state == "declined"


async def test_someone_elses_or_unknown_recommendation_is_the_same_404(bed: Bed) -> None:
    from cupid_api.modules.connections.application import decisions
    from cupid_api.modules.connections.domain.rules import Decision
    from tests.connections.factory import conn_ctx

    opp = await make_opp(bed)
    stranger = await bed.person("Zoe", index=False)
    outcomes = []
    for handle in (opp.rec[opp.high], uuid.uuid4()):
        async with bed.sm() as s:
            outcomes.append(
                await _code(
                    decisions.decide(
                        s,
                        conn_ctx(bed),
                        opp.low,
                        handle,
                        Decision.INTERESTED,
                        uuid.uuid4(),
                        bed.now,
                    )
                )
            )
    async with bed.sm() as s:
        outcomes.append(
            await _code(
                decisions.decide(
                    s,
                    conn_ctx(bed),
                    stranger,
                    opp.rec[opp.low],
                    Decision.INTERESTED,
                    uuid.uuid4(),
                    bed.now,
                )
            )
        )
    assert outcomes == [(404, "recommendation_not_found")] * 3
    assert (await part_state(bed, opp.rec[opp.high])).state == "pending"


async def test_an_expired_recommendation_is_closed_and_refused(bed: Bed) -> None:
    opp = await make_opp(bed)
    late = bed.now + timedelta(days=15)
    status, code = await _code(decide_as(bed, opp, opp.low, "interested", now=late))
    assert (status, code) == (410, "recommendation_expired")
    row = await opp_row(bed, opp.id)
    assert row.status == "closed" and row.close_reason == "expired"
    assert await pair_lock(bed, opp.pair_id) is None
    assert len(await events(bed, "recommendation_expired")) == 1
    # The other person gets the very same answer.
    assert await _code(decide_as(bed, opp, opp.high, "interested", now=late)) == (
        410,
        "recommendation_expired",
    )


async def test_an_incompatible_pair_is_invalidated_on_the_spot(bed: Bed) -> None:
    opp = await make_opp(bed)
    await bed.sql(
        "UPDATE search_preferences SET age_min = 60, age_max = 70, version = version + 1"
        " WHERE account_id = :a",
        a=opp.low,
    )
    assert await _code(decide_as(bed, opp, opp.high, "interested")) == (
        410,
        "recommendation_unavailable",
    )
    row = await opp_row(bed, opp.id)
    assert row.status == "closed" and row.close_reason == "invalidated"
    assert await matches(bed) == []
    assert len(await events(bed, "recommendation_invalidated")) == 1


async def test_a_withdrawn_support_invalidates_the_decision(bed: Bed) -> None:
    opp = await make_opp(bed)
    await bed.sql(
        "UPDATE evaluation_pair_cycles SET support_state = 'pending' WHERE pair_id = :p",
        p=opp.pair_id,
    )
    assert await _code(decide_as(bed, opp, opp.low, "interested")) == (
        410,
        "recommendation_unavailable",
    )


async def test_a_disabled_account_blocks_the_decision(bed: Bed) -> None:
    opp = await make_opp(bed)
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=opp.high)
    assert await _code(decide_as(bed, opp, opp.low, "interested")) == (
        410,
        "recommendation_unavailable",
    )
    assert await matches(bed) == []


async def test_a_decline_in_force_leaves_the_decline_memory_when_it_closes(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.high, "declined")
    late = bed.now + timedelta(days=15)
    await _code(decide_as(bed, opp, opp.low, "interested", now=late))
    row = await opp_row(bed, opp.id)
    assert row.close_reason == "declined"
    assert await pair_lock(bed, opp.pair_id) == "declined"


async def test_deciding_again_after_the_match_is_a_replay_or_already_matched(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low)
    first = await decide_as(bed, opp, opp.high)
    again = await decide_as(bed, opp, opp.high, "interested")
    assert again.replayed and again.match_id == first.match_id
    status, code = await _code(decide_as(bed, opp, opp.high, "declined"))
    assert (status, code) == (409, "already_matched")


async def test_the_match_is_unique_even_if_inserted_again_by_sql(bed: Bed) -> None:
    from sqlalchemy.exc import IntegrityError

    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low)
    await decide_as(bed, opp, opp.high)
    with pytest.raises(IntegrityError):
        await bed.sql(
            "INSERT INTO matches (id, account_low, account_high, rules_version)"
            " VALUES (gen_random_uuid(), :l, :h, 'rec-1')",
            l=opp.low,
            h=opp.high,
        )
    with pytest.raises(IntegrityError):  # A-B and B-A are the same pair of people
        await bed.sql(
            "INSERT INTO matches (id, account_low, account_high, rules_version)"
            " VALUES (gen_random_uuid(), :l, :h, 'rec-1')",
            l=opp.high,
            h=opp.low,
        )


async def test_an_existing_match_between_the_two_is_never_recreated(bed: Bed) -> None:
    """Safety net: the UNIQUE (account_low, account_high) wins even if generation let it through."""
    opp = await make_opp(bed)
    await bed.sql(
        "INSERT INTO matches (id, account_low, account_high, status, end_reason, ended_at,"
        " rules_version) VALUES (gen_random_uuid(), :l, :h, 'ended', 'ended_by_participant',"
        " now(), 'rec-1')",
        l=opp.low,
        h=opp.high,
    )
    await decide_as(bed, opp, opp.low)
    assert await _code(decide_as(bed, opp, opp.high)) == (410, "recommendation_unavailable")
    assert len(await matches(bed)) == 1  # still only the old, ended one
    row = await opp_row(bed, opp.id)
    assert row.status == "closed" and row.close_reason == "invalidated"
