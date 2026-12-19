"""Matches: authorisation, listing, ending, celebration (ADR 0020 §6), real PostgreSQL."""

import uuid
from datetime import timedelta

import pytest

from cupid_api.modules.connections.application import matches as match_uc
from cupid_api.modules.connections.application.authorization import authorize_match
from cupid_api.modules.connections.application.errors import ConnectionError_
from tests.connections.factory import conn_ctx, events, matched_opp, matches
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _code(coro: object) -> tuple[int, str]:
    try:
        await coro  # type: ignore[misc]
    except ConnectionError_ as exc:
        return exc.status, exc.code.value
    raise AssertionError("expected a ConnectionError_")


async def _authorize(bed: Bed, who: uuid.UUID, match_id: uuid.UUID):  # type: ignore[no-untyped-def]
    async with bed.sm() as s:
        return await authorize_match(s, who, match_id, bed.now)


async def _end(bed: Bed, who: uuid.UUID, match_id: uuid.UUID, op: uuid.UUID | None = None):  # type: ignore[no-untyped-def]
    async with bed.sm() as s:
        return await match_uc.end_match(
            s, conn_ctx(bed), who, match_id, op or uuid.uuid4(), bed.now
        )


async def test_a_member_is_authorised_and_a_stranger_gets_the_same_404(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    low = await _authorize(bed, opp.low, match_id)
    high = await _authorize(bed, opp.high, match_id)
    assert (low.accessible, low.public_status, low.other_id) == (True, "active", opp.high)
    assert (high.other_id, high.celebrate) == (opp.low, True)
    stranger = await bed.person("Zoe", index=False)
    assert await _code(_authorize(bed, stranger, match_id)) == (404, "match_not_found")
    assert await _code(_authorize(bed, opp.low, uuid.uuid4())) == (404, "match_not_found")


async def test_a_disabled_account_makes_the_connection_unreachable_without_changing_it(
    bed: Bed,
) -> None:
    opp, match_id = await matched_opp(bed)
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=opp.high)
    item = await _authorize(bed, opp.low, match_id)
    assert (item.accessible, item.public_status) == (False, "unavailable")
    assert (await matches(bed))[0].status == "active"  # the row is untouched
    async with bed.sm() as s:
        listed, _ = await match_uc.list_matches(s, conn_ctx(bed), opp.low, None, 10, bed.now)
        assert listed == []
        assert await match_uc.pending_celebrations(s, opp.low) == 0
    await bed.sql("UPDATE accounts SET status = 'active' WHERE id = :a", a=opp.high)
    assert (await _authorize(bed, opp.low, match_id)).accessible  # it comes back with the account


async def test_listing_is_newest_first_with_cursor_and_only_own(bed: Bed) -> None:
    person: uuid.UUID | None = None
    ids: list[uuid.UUID] = []
    others: list[uuid.UUID] = []
    for _ in range(3):
        opp, match_id = await matched_opp(bed)
        person = person or opp.low
        # Fixture shortcut: re-point the match so that ONE person belongs to all three.
        other = opp.high if person == opp.low else opp.low
        if person != opp.low:
            await bed.sql(
                "UPDATE matches SET account_low = :l, account_high = :h WHERE id = :m",
                l=min(person, other),
                h=max(person, other),
                m=match_id,
            )
        ids.append(match_id)
        others.append(other)
        bed.h.clock.advance(minutes=1)
        await bed.sql("UPDATE matches SET created_at = :t WHERE id = :m", t=bed.now, m=match_id)
    assert person is not None
    async with bed.sm() as s:
        page1, cursor = await match_uc.list_matches(s, conn_ctx(bed), person, None, 2, bed.now)
        page2, cursor2 = await match_uc.list_matches(s, conn_ctx(bed), person, cursor, 2, bed.now)
        solo, none = await match_uc.list_matches(s, conn_ctx(bed), others[2], None, 10, bed.now)
    assert [m.match.id for m in page1] == [ids[2], ids[1]] and cursor is not None
    assert [m.match.id for m in page2] == [ids[0]] and cursor2 is None
    assert [m.match.id for m in solo] == [ids[2]] and none is None  # only their own


async def test_ending_is_unilateral_idempotent_and_never_says_who(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    op = uuid.uuid4()
    first = await _end(bed, opp.low, match_id, op)
    assert first.match_status == "ended" and first.match_id == match_id and not first.replayed
    again = await _end(bed, opp.low, match_id, op)
    assert again.replayed and again.recorded_at == first.recorded_at
    # The other person ending an already ended connection changes nothing and says nothing.
    other = await _end(bed, opp.high, match_id)
    assert other.match_status == "ended"
    [row] = await matches(bed)
    assert row.status == "ended" and row.end_reason == "ended_by_participant"
    assert row.ended_by == opp.low  # audit only
    assert len(await events(bed, "match_ended")) == 1
    seen = await _authorize(bed, opp.high, match_id)
    assert (seen.public_status, seen.accessible) == ("ended", False)
    async with bed.sm() as s:
        listed, _ = await match_uc.list_matches(s, conn_ctx(bed), opp.high, None, 10, bed.now)
    assert listed == []  # no longer listed as an active connection


async def test_ending_someone_elses_match_is_404_and_reused_operation_is_409(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    stranger = await bed.person("Zoe", index=False)
    assert await _code(_end(bed, stranger, match_id)) == (404, "match_not_found")
    op = uuid.uuid4()
    await _end(bed, opp.low, match_id, op)
    assert await _code(_end(bed, opp.low, uuid.uuid4(), op)) == (409, "operation_id_reused")


async def test_the_celebration_is_shown_once_per_person(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    async with bed.sm() as s:
        assert await match_uc.pending_celebrations(s, opp.low) == 1
        assert await match_uc.pending_celebrations(s, opp.high) == 1
        await match_uc.mark_celebrated(s, conn_ctx(bed), opp.low, match_id, bed.now)
    async with bed.sm() as s:
        stamp = (await matches(bed))[0].low_celebrated_at if opp.low < opp.high else None
        await match_uc.mark_celebrated(
            s, conn_ctx(bed), opp.low, match_id, bed.now + timedelta(hours=1)
        )
        assert await match_uc.pending_celebrations(s, opp.low) == 0
        assert await match_uc.pending_celebrations(s, opp.high) == 1  # theirs is separate
    row = (await matches(bed))[0]
    assert row.low_celebrated_at is not None and row.high_celebrated_at is None
    assert stamp is not None and row.low_celebrated_at == stamp  # the second call changed nothing
    assert (await _authorize(bed, opp.low, match_id)).celebrate is False
    assert (await _authorize(bed, opp.high, match_id)).celebrate is True
    stranger = await bed.person("Zoe", index=False)
    async with bed.sm() as s:
        assert await _code(
            match_uc.mark_celebrated(s, conn_ctx(bed), stranger, match_id, bed.now)
        ) == (
            404,
            "match_not_found",
        )


async def test_get_match_carries_sparks_only_while_accessible(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    async with bed.sm() as s:
        item = await match_uc.get_match(s, conn_ctx(bed), opp.low, match_id, bed.now)
    assert item.accessible and any(sp.kind.value == "interest" for sp in item.sparks)
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=opp.high)
    async with bed.sm() as s:
        item = await match_uc.get_match(s, conn_ctx(bed), opp.low, match_id, bed.now)
    assert not item.accessible and item.sparks == []


async def test_a_restricted_match_reads_as_unavailable_and_never_as_restricted(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    await bed.sql(
        "UPDATE matches SET status = 'restricted', end_reason = 'safety', ended_at = now()"
        " WHERE id = :m",
        m=match_id,
    )
    item = await _authorize(bed, opp.low, match_id)
    assert (item.accessible, item.public_status) == (False, "unavailable")
    ended = await _end(bed, opp.low, match_id)
    assert ended.match_status == "unavailable"  # nothing changes and nothing new is said
    assert (await matches(bed))[0].status == "restricted"
