"""Account deletion and consent withdrawal (ADR 0020 §9), through the real listener chain."""

import uuid

import pytest

from cupid_api.modules.connections.application import impact
from cupid_api.modules.connections.application import matches as match_uc
from cupid_api.modules.connections.application.lifecycle import ConnectionsLifecycle
from cupid_api.modules.evaluations.application.lifecycle import EvaluationsLifecycle
from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.matchmaking.application.sync import MatchmakingLifecycle
from tests.connections.factory import (
    conn_ctx,
    decide_as,
    events,
    make_opp,
    matched_opp,
    matches,
    operations_of,
    opp_row,
    pair_lock,
    part_state,
)
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _delete_like_identity(bed: Bed, account_id: uuid.UUID) -> None:
    listeners = bed.h.app.state.identity.listeners
    async with bed.sm() as s:
        for listener in listeners:
            await listener.on_account_deleted(s, account_id, bed.now)
        await s.commit()
    async with bed.sm() as s:
        for listener in listeners:
            await listener.after_account_deleted(s, account_id)


async def _withdraw_consent(bed: Bed, account_id: uuid.UUID) -> None:
    async with bed.sm() as s:
        for listener in bed.h.app.state.identity.listeners:
            await listener.on_consent_changed(
                s, account_id, ConsentKind.SENSITIVE_PROFILE_DATA, False, bed.now
            )
        await s.commit()


async def _count(bed: Bed, table: str) -> int:
    return int(await bed.scalar(f"SELECT count(*) FROM {table}"))


def test_the_connections_listener_runs_before_evaluations_and_matchmaking(bed: Bed) -> None:
    kinds = [type(item) for item in bed.h.app.state.identity.listeners]
    assert kinds.index(ConnectionsLifecycle) < kinds.index(EvaluationsLifecycle)
    assert kinds.index(ConnectionsLifecycle) < kinds.index(MatchmakingLifecycle)


async def test_deleting_a_person_erases_their_unmatched_opportunities_without_trace(
    bed: Bed,
) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low, "interested")
    await decide_as(bed, opp, opp.high, "declined")
    await _delete_like_identity(bed, opp.low)
    assert await opp_row(bed, opp.id) is None
    assert await _count(bed, "connection_participants") == 0
    assert await _count(bed, "connection_evidence") == 0
    assert await operations_of(bed, opp.low) == []
    assert len(await events(bed, "recommendation_invalidated")) == 1
    # Nothing links the other person to the deleted one any more.
    assert await matches(bed) == []


async def test_deleting_a_matched_person_keeps_the_historical_match_as_unavailable(
    bed: Bed,
) -> None:
    opp, _match_id = await matched_opp(bed)
    await _delete_like_identity(bed, opp.low)
    [match] = await matches(bed)
    assert (match.status, match.end_reason) == ("unavailable", "account_deleted")
    assert match.ended_at is not None and match.opportunity_id == opp.id
    assert (await opp_row(bed, opp.id)).status == "matched"  # the historical fact stays
    assert await part_state(bed, opp.rec[opp.low]) is None  # their personal decision is gone
    assert await part_state(bed, opp.rec[opp.high]) is not None
    assert len(await events(bed, "match_unavailable")) == 1
    # The survivor sees it as unavailable and it is not listed nor celebrated.
    async with bed.sm() as s:
        listed, _ = await match_uc.list_matches(s, conn_ctx(bed), opp.high, None, 10, bed.now)
        assert listed == [] and await match_uc.pending_celebrations(s, opp.high) == 0
    # The Cupids keep their numbers: nobody is identified, nothing is recounted.
    async with bed.sm() as s:
        got = await impact.cupid_impact(s, conn_ctx(bed), opp.cupids[0], bed.now)
    assert got.connections == 1 and got.recommendations == 1


async def test_deleting_a_cupid_erases_their_evidence_and_operations_only(bed: Bed) -> None:
    opp = await make_opp(bed)
    voter, other_voter = opp.cupids[0], opp.cupids[1]
    await bed.sql(
        "INSERT INTO connection_operations (account_id, operation_id, kind, subject_id,"
        " request_key, result_state) VALUES (:a, gen_random_uuid(), 'decide', gen_random_uuid(),"
        " 'interested', 'interested')",
        a=voter,
    )
    await _delete_like_identity(bed, voter)
    assert (
        await bed.scalar(
            "SELECT count(*) FROM connection_evidence WHERE cupid_account_id = :c", c=voter
        )
        == 0
    )
    assert (
        await bed.scalar(
            "SELECT count(*) FROM connection_evidence WHERE cupid_account_id = :c", c=other_voter
        )
        == 1
    )
    assert await operations_of(bed, voter) == []
    assert (await opp_row(bed, opp.id)).status == "open"  # their votes stop backing it later


async def test_deleting_twice_is_harmless(bed: Bed) -> None:
    opp, _match = await matched_opp(bed)
    await _delete_like_identity(bed, opp.low)
    await _delete_like_identity(bed, opp.low)
    assert (await matches(bed))[0].status == "unavailable"
    assert len(await events(bed, "match_unavailable")) == 1


async def test_withdrawing_the_sensitive_consent_invalidates_open_and_ends_active(bed: Bed) -> None:
    open_opp = await make_opp(bed)
    _closed_opp, match_id = await matched_opp(bed)
    [matched] = [m for m in await matches(bed) if m.id == match_id]
    await _withdraw_consent(bed, open_opp.low)
    row = await opp_row(bed, open_opp.id)
    assert (row.status, row.close_reason, row.invalid_reason) == (
        "closed",
        "invalidated",
        "consent_withdrawn",
    )
    assert await pair_lock(bed, open_opp.pair_id) is None
    await _withdraw_consent(bed, matched.account_low)
    after = next(m for m in await matches(bed) if m.id == match_id)
    assert (after.status, after.end_reason) == ("ended", "consent_withdrawn")
    assert after.ended_by is None  # nobody "ended" it
    assert len(await events(bed, "match_ended")) == 1


async def test_granting_or_other_consents_change_nothing(bed: Bed) -> None:
    opp, _match_id = await matched_opp(bed)
    async with bed.sm() as s:
        listener = ConnectionsLifecycle(conn_ctx(bed))
        await listener.on_consent_changed(
            s, opp.low, ConsentKind.SENSITIVE_PROFILE_DATA, True, bed.now
        )
        await listener.on_consent_changed(s, opp.low, ConsentKind.PRIVACY_NOTICE, False, bed.now)
        await s.commit()
    assert (await matches(bed))[0].status == "active"


async def test_ordinary_profile_changes_never_touch_a_match(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    await bed.sql("UPDATE profiles SET is_seeking = false WHERE account_id = :a", a=opp.low)
    await bed.sql(
        "UPDATE search_preferences SET age_min = 60, age_max = 70, version = version + 1"
        " WHERE account_id = :a",
        a=opp.low,
    )
    async with bed.sm() as s:
        item = await match_uc.get_match(s, conn_ctx(bed), opp.high, match_id, bed.now)
    assert item.accessible and item.public_status == "active"
    assert (await matches(bed))[0].status == "active"
