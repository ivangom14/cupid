"""Assignment of pairs to Cupids (contract §5.2): authorisation, caps, expiry, exposure, revalidation."""

import asyncio
import uuid
from datetime import date

import pytest

from cupid_api.modules.matchmaking.application import assignment as svc
from cupid_api.modules.matchmaking.application.errors import AssignmentError
from cupid_api.modules.matchmaking.presentation.schemas import MatchmakingErrorCode
from tests.matchmaking.helpers import Bed, assert_engine_invariants

pytestmark = pytest.mark.db


async def _pool(bed: Bed, women: int = 4, men: int = 4) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    ws = [await bed.person(f"W{i}", born=date(1992, 1, 1 + i)) for i in range(women)]
    ms = [
        await bed.person(f"M{i}", gender="man", genders=("woman",), born=date(1991, 1, 1 + i))
        for i in range(men)
    ]
    await bed.generate(max_seeds=50)
    return ws, ms


async def _cupid(bed: Bed, name: str = "Cupido") -> uuid.UUID:
    return await bed.person(name, seeking=False, index=False, genders=())


async def _expect(coro: object, code: MatchmakingErrorCode, status: int) -> AssignmentError:
    with pytest.raises(AssignmentError) as caught:
        await coro  # type: ignore[misc]
    assert caught.value.code == code and caught.value.status == status
    return caught.value


async def test_a_cupid_receives_valid_pairs_up_to_the_open_cap(bed: Bed) -> None:
    await _pool(bed)
    cupid = await _cupid(bed)
    result = await bed.assign(cupid, 5)  # asks for more than max_open
    assert len(result.items) == bed.ctx.config.max_open_per_cupid == 3
    assert result.exhausted is False
    persons = [m for i in result.items for m in (i.pair.account_low, i.pair.account_high)]
    assert len(persons) == len(set(persons))  # diversity: nobody repeated among the open ones
    rows = await bed.assignments(cupid)
    assert {r.status for r in rows} == {"assigned"} and len(rows) == 3
    assert all(r.pair_revision == 1 and r.engine_version == "mm-1" for r in rows)
    await assert_engine_invariants(bed)


async def test_repeating_the_request_never_creates_more_than_the_cap(bed: Bed) -> None:
    await _pool(bed)
    cupid = await _cupid(bed)
    first = {i.assignment.id for i in (await bed.assign(cupid, 2)).items}
    again = {i.assignment.id for i in (await bed.assign(cupid, 2)).items}
    assert first == again and len(await bed.assignments(cupid)) == 2
    three = await bed.assign(cupid, 3)
    assert len(three.items) == 3 and len(await bed.assignments(cupid)) == 3
    assert first <= {i.assignment.id for i in three.items}


async def test_a_cupid_never_gets_a_pair_they_belong_to(bed: Bed) -> None:
    ws, ms = await _pool(bed, women=3, men=3)
    # w0 is also a Cupid (seeking + Cupid role): none of w0's pairs may be handed to w0.
    for _ in range(4):
        result = await bed.assign(ws[0], 3)
        for item in result.items:
            assert ws[0] not in (item.pair.account_low, item.pair.account_high)
        # free the plazas so the next round selects again
        bed.h.clock.advance(minutes=31)
    assert all(
        ws[0] not in (p.account_low, p.account_high)
        for p in await bed.sql(
            "SELECT p.* FROM matchmaking_assignments a JOIN matchmaking_pairs p ON p.id = a.pair_id"
            " WHERE a.cupid_account_id = :c",
            c=ws[0],
        )
    )
    assert ms


async def test_without_the_cupid_role_the_answer_is_403(bed: Bed) -> None:
    await _pool(bed)
    seeker_only = await bed.person("Solo", seeking=True, cupid=False)
    await _expect(bed.assign(seeker_only, 2), MatchmakingErrorCode.CUPID_ROLE_REQUIRED, 403)
    assert await bed.assignments(seeker_only) == []


async def test_no_pair_twice_to_the_same_cupid_and_exhaustion(bed: Bed) -> None:
    await _pool(bed, women=2, men=2)  # 4 possible pairs, 2 persons per pair
    bed.config(on_demand_seeds=0)
    cupid = await _cupid(bed)
    seen: set[uuid.UUID] = set()
    for _ in range(6):
        got = await bed.assign(cupid, 3)
        ids = {i.pair.id for i in got.items}
        for item in got.items:
            if item.assignment.status == "assigned":
                await svc_view(bed, cupid, item.assignment.id)
        seen |= ids
        bed.h.clock.advance(minutes=31)
    # Viewed + expired assignments are history: the Cupid is told nothing is left (natural state).
    final = await bed.assign(cupid, 3)
    assert final.items == [] and final.exhausted is True
    assert len(seen) == 4
    rows = await bed.assignments(cupid)
    assert len({r.pair_id for r in rows}) == len(rows)  # UNIQUE (pair, cupid)


async def svc_view(bed: Bed, cupid: uuid.UUID, assignment_id: uuid.UUID) -> None:
    async with bed.sm() as s:
        await svc.confirm_view(s, bed.ctx, cupid, assignment_id, bed.now)


async def test_expiry_returns_the_plaza_and_an_unviewed_assignment_can_be_reopened(
    bed: Bed,
) -> None:
    await _pool(bed, women=1, men=1)
    bed.config(on_demand_seeds=0)
    cupid = await _cupid(bed)
    got = await bed.assign(cupid, 1)
    assert len(got.items) == 1
    pair_id = got.items[0].pair.id
    assert await bed.scalar("SELECT assigned_count FROM matchmaking_pairs") == 1
    bed.h.clock.advance(minutes=31)
    async with bed.sm() as s:
        assert await svc.expire_assignments(s, bed.ctx, bed.now, cupid_id=cupid) == 1
        await s.commit()
    row = (await bed.assignments(cupid))[0]
    assert row.status == "expired" and row.close_reason == "ttl"
    assert await bed.scalar("SELECT assigned_count FROM matchmaking_pairs") == 0
    assert await bed.exposure(bed.people["W0"]) == (0, 0)  # the exposure plaza was returned too
    reopened = await bed.assign(cupid, 1)
    assert [i.pair.id for i in reopened.items] == [pair_id]
    assert len(await bed.assignments(cupid)) == 1  # the SAME row
    assert reopened.items[0].assignment.id == row.id
    assert (await bed.assignments(cupid))[0].status == "assigned"


async def test_a_viewed_assignment_that_expires_is_never_reopened(bed: Bed) -> None:
    await _pool(bed, women=1, men=1)
    bed.config(on_demand_seeds=0)
    cupid = await _cupid(bed)
    item = (await bed.assign(cupid, 1)).items[0]
    await svc_view(bed, cupid, item.assignment.id)
    bed.h.clock.advance(minutes=31)
    result = await bed.assign(cupid, 1)
    assert result.items == [] and result.exhausted is True
    assert (await bed.assignments(cupid))[0].status == "expired"
    assert await bed.scalar("SELECT assigned_count FROM matchmaking_pairs") == 1  # it was seen


async def test_exposure_counts_assigned_and_viewed_once(bed: Bed) -> None:
    ws, ms = await _pool(bed, women=1, men=1)
    cupid = await _cupid(bed)
    item = (await bed.assign(cupid, 1)).items[0]
    assert await bed.exposure(ws[0]) == (1, 0) and await bed.exposure(ms[0]) == (1, 0)
    for _ in range(3):  # view is idempotent
        await svc_view(bed, cupid, item.assignment.id)
    assert await bed.exposure(ws[0]) == (1, 1) and await bed.exposure(ms[0]) == (1, 1)
    assert await bed.scalar("SELECT viewed_count FROM matchmaking_pairs") == 1
    assert (await bed.assignments(cupid))[0].status == "viewed"
    await bed.assign(cupid, 1)  # asking again does not recount
    assert await bed.exposure(ws[0]) == (1, 1)


async def test_per_pair_cap_holds_under_concurrent_cupids(bed: Bed) -> None:
    await _pool(bed, women=1, men=1)  # a single pair
    bed.config(max_assignments_per_pair=2, on_demand_seeds=0)
    cupids = [await _cupid(bed, f"C{i}") for i in range(6)]
    results = await asyncio.gather(*(bed.assign(c, 1) for c in cupids))
    assert sum(len(r.items) for r in results) == 2
    assert await bed.scalar("SELECT assigned_count FROM matchmaking_pairs") == 2
    assert await bed.scalar("SELECT count(*) FROM matchmaking_assignments") == 2


async def test_per_person_exposure_cap_holds_under_concurrent_cupids(bed: Bed) -> None:
    await _pool(bed, women=3, men=3)
    bed.config(max_assignments_per_person_per_period=2, on_demand_seeds=0)
    cupids = [await _cupid(bed, f"C{i}") for i in range(8)]
    await asyncio.gather(*(bed.assign(c, 3) for c in cupids))
    rows = await bed.sql("SELECT account_id, assigned FROM matchmaking_exposure")
    assert rows and all(r.assigned <= 2 for r in rows)
    total = await bed.scalar("SELECT count(*) FROM matchmaking_assignments")
    assert total == sum(r.assigned for r in rows) // 2  # two people per assignment


async def test_per_cupid_cap_holds_under_concurrent_requests_of_the_same_cupid(bed: Bed) -> None:
    await _pool(bed, women=4, men=4)
    cupid = await _cupid(bed)
    await asyncio.gather(*(bed.assign(cupid, 5) for _ in range(6)))
    assert (
        await bed.scalar(
            "SELECT count(*) FROM matchmaking_assignments WHERE status IN ('assigned', 'viewed')"
        )
        == 3
    )


async def test_on_demand_generation_runs_when_nothing_is_stored(bed: Bed) -> None:
    ws, ms = [await bed.person("W0")], [await bed.person("M0", gender="man", genders=("woman",))]
    assert await bed.pair_rows() == []  # nothing generated yet
    cupid = await _cupid(bed)
    got = await bed.assign(cupid, 1)
    assert len(got.items) == 1 and got.exhausted is False
    assert ws and ms


async def test_exhausted_when_the_population_has_no_compatible_pairs(bed: Bed) -> None:
    await bed.person("W0")
    await bed.person("W1")  # women seeking men: nobody compatible
    cupid = await _cupid(bed)
    got = await bed.assign(cupid, 2)
    assert got.items == [] and got.exhausted is True


async def test_losing_the_cupid_role_withdraws_open_assignments(bed: Bed) -> None:
    await _pool(bed)
    cupid = await bed.person("Cupido", seeking=True, cupid=True, genders=("man",), index=False)
    await bed.assign(cupid, 2)
    await bed.sql(
        "UPDATE profiles SET is_cupid = false, is_seeking = true WHERE account_id = :a", a=cupid
    )
    from cupid_api.modules.matchmaking.application.sync import withdraw_if_not_cupid

    async with bed.sm() as s:
        assert await withdraw_if_not_cupid(s, bed.ctx, cupid, bed.now) == 2
        await s.commit()
    assert {r.status for r in await bed.assignments(cupid)} == {"withdrawn"}
    assert await bed.scalar("SELECT sum(assigned_count) FROM matchmaking_pairs") == 0  # plazas back


async def test_live_revalidation_drops_a_pair_whose_person_was_disabled(bed: Bed) -> None:
    _ws, ms = await _pool(bed, women=2, men=2)
    cupid = await _cupid(bed)
    got = await bed.assign(cupid, 2)
    assert len(got.items) == 2
    # `identity-disable` publishes nothing: delivery must still notice.
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=ms[0])
    async with bed.sm() as s:
        items = await svc.list_open(s, bed.ctx, cupid, bed.now)
    assert len(items) == 1 and ms[0] not in (items[0].pair.account_low, items[0].pair.account_high)
    doomed = next(i.pair for i in got.items if ms[0] in (i.pair.account_low, i.pair.account_high))
    bad = await bed.pair_status(doomed.account_low, doomed.account_high)
    assert bad.status == "invalidated" and bad.invalid_reason == "not_visible"
    assert sorted(r.status for r in await bed.assignments(cupid)).count("invalidated") == 1
    # And the disabled person is never selected again.
    again = await bed.assign(cupid, 3)
    assert all(ms[0] not in (i.pair.account_low, i.pair.account_high) for i in again.items)


async def test_authorize_assignment_errors(bed: Bed) -> None:
    await _pool(bed)
    cupid, other = await _cupid(bed, "A"), await _cupid(bed, "B")
    item = (await bed.assign(cupid, 1)).items[0]
    aid = item.assignment.id

    async def authorize(who: uuid.UUID, what: uuid.UUID) -> object:
        async with bed.sm() as s:
            return await svc.authorize_assignment(s, bed.ctx, who, what, bed.now)

    ok = await authorize(cupid, aid)
    assert ok.assignment.id == aid  # type: ignore[attr-defined]
    for stranger, target in ((other, aid), (cupid, uuid.uuid4())):  # someone else's / unknown
        err = await _expect(
            authorize(stranger, target), MatchmakingErrorCode.ASSIGNMENT_NOT_FOUND, 404
        )
        assert err.detail == "Not found."  # identical answer
    bed.h.clock.advance(minutes=31)
    await _expect(authorize(cupid, aid), MatchmakingErrorCode.ASSIGNMENT_EXPIRED, 410)
    await _expect(authorize(cupid, aid), MatchmakingErrorCode.ASSIGNMENT_EXPIRED, 410)  # closed


async def test_preview_skip_releases_and_is_forbidden_when_disabled(bed: Bed) -> None:
    await _pool(bed)
    cupid = await _cupid(bed)
    item = (await bed.assign(cupid, 1)).items[0]
    async with bed.sm() as s:
        await svc.preview_skip(s, bed.ctx, cupid, item.assignment.id, bed.now)
    row = (await bed.assignments(cupid))[0]
    assert row.status == "released" and row.close_reason == "preview_skip"
    assert (
        await bed.scalar("SELECT count(*) FROM matchmaking_assignments WHERE status = 'completed'")
        == 0
    )
    # Closed: it can not be skipped again, and it is not reassigned to this Cupid.
    async with bed.sm() as s:
        await _expect(
            svc.preview_skip(s, bed.ctx, cupid, item.assignment.id, bed.now),
            MatchmakingErrorCode.ASSIGNMENT_NOT_FOUND,
            404,
        )
    bed.ctx.settings.matchmaking_preview_navigation = False
    item2 = (await bed.assign(cupid, 1)).items[0]
    async with bed.sm() as s:
        await _expect(
            svc.preview_skip(s, bed.ctx, cupid, item2.assignment.id, bed.now),
            MatchmakingErrorCode.PREVIEW_NAVIGATION_DISABLED,
            403,
        )
    assert item2.pair.id != item.pair.id
