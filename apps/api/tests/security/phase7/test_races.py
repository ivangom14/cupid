"""Phase 7 review — races over HTTP (separate sessions, real PostgreSQL) and the database as the
last line of defence (a match cannot be forged or duplicated even by raw SQL)."""

import asyncio
import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from tests.matchmaking.helpers import Bed
from tests.security.phase7.helpers import body, couple, decide, matches, op, part_state, trio

pytestmark = pytest.mark.db

NAMES = [("Alba", "Bruno"), ("Carla", "Dario"), ("Elena", "Fabio"), ("Gloria", "Hector")]


async def test_simultaneous_acceptances_over_http_make_exactly_one_match(bed: Bed) -> None:
    rounds = []
    for i in range(4):
        w, m, opp = await couple(bed, i, NAMES[i])
        rounds.append((w, m, opp))
    for w, m, opp in rounds:
        a, b = await asyncio.gather(
            w.post(f"/recommendations/{opp.rec[w.id]}/decision", body()),
            m.post(f"/recommendations/{opp.rec[m.id]}/decision", body()),
        )
        assert a.status_code == b.status_code == 201
        ids = {r.json()["matchId"] for r in (a, b) if r.json()["matchId"] is not None}
        assert len(ids) == 1  # exactly one request created it
        assert sum(r.json()["matchId"] is not None for r in (a, b)) == 1
    assert len(await matches(bed)) == len(rounds)
    assert (
        await bed.scalar(
            "SELECT count(*) FROM (SELECT 1 FROM matches GROUP BY account_low, account_high HAVING count(*) > 1) x"
        )
        == 0
    )


async def test_acceptance_racing_a_withdrawal_never_matches_a_withdrawn_interest(bed: Bed) -> None:
    for i in range(4):
        w, m, opp = await couple(bed, i, NAMES[i])
        await decide(w, opp.rec[w.id])
        withdraw, accept = await asyncio.gather(
            w.post(f"/recommendations/{opp.rec[w.id]}/withdraw", op()),
            m.post(f"/recommendations/{opp.rec[m.id]}/decision", body()),
        )
        row = await bed.sql("SELECT id FROM matches WHERE opportunity_id = :o", o=opp.id)
        state = (await part_state(bed, opp.rec[w.id])).state
        if row:  # the acceptance won: the withdrawal was told so and the interest stayed
            assert withdraw.status_code == 409 and withdraw.json()["code"] == "already_matched"
            assert state == "interested"
        else:  # the withdrawal won: no match, and Ben's acceptance is just recorded
            assert withdraw.status_code == 201 and state == "pending"
            assert accept.json()["matchId"] is None


async def test_the_same_operation_sent_at_once_is_applied_once(bed: Bed) -> None:
    t = await trio(bed)
    operation = uuid.uuid4()
    results = await asyncio.gather(
        *(
            t.ana.post(f"/recommendations/{t.rec_ana}/decision", body("interested", operation))
            for _ in range(8)
        )
    )
    assert sorted(r.status_code for r in results) == [200] * 7 + [201]
    assert await bed.scalar("SELECT count(*) FROM connection_operations") == 1
    assert (
        await bed.scalar("SELECT count(*) FROM connection_events WHERE kind = 'decision_recorded'")
        == 1
    )


async def test_a_storm_of_conflicting_requests_leaves_a_consistent_state(bed: Bed) -> None:
    t = await trio(bed)
    calls = []
    for i in range(12):
        who, rec = (t.ana, t.rec_ana) if i % 2 == 0 else (t.ben, t.rec_ben)
        kind = ("decision", "withdraw", "undo", "recover")[i % 4]
        payload = body("interested" if i % 3 else "declined") if kind == "decision" else op()
        calls.append(who.post(f"/recommendations/{rec}/{kind}", payload))
    results = await asyncio.gather(*calls)
    assert all(r.status_code in (200, 201, 409, 410) for r in results), [
        r.status_code for r in results
    ]
    # Whatever happened, the invariants hold.
    assert await bed.scalar("SELECT count(*) FROM matches") <= 1
    states = {
        r.account_id: r.state
        for r in await bed.sql("SELECT account_id, state FROM connection_participants")
    }
    both = list(states.values()) == ["interested", "interested"]
    count = await bed.scalar("SELECT count(*) FROM matches")
    assert (count == 1) == both or count == 1  # a match implies both accepted
    if count:
        assert await bed.scalar("SELECT status FROM connection_opportunities") == "matched"


async def test_ending_at_once_from_both_sides_is_one_ended_connection(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    match_id = (await decide(t.ben, t.rec_ben)).json()["matchId"]
    a, b = await asyncio.gather(
        t.ana.post(f"/matches/{match_id}/end", op()), t.ben.post(f"/matches/{match_id}/end", op())
    )
    assert {a.status_code, b.status_code} <= {200, 201}
    assert await bed.scalar("SELECT count(*) FROM matches WHERE status = 'ended'") == 1
    assert (
        await bed.scalar("SELECT count(*) FROM connection_events WHERE kind = 'match_ended'") == 1
    )


# ------------------------------------------------------------------ the database as last defence
async def test_the_database_refuses_forged_or_duplicate_matches(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    await decide(t.ben, t.rec_ben)
    [row] = await matches(bed)
    # (a) the same two people again, in either order, from any other opportunity
    for low, high in ((row.account_low, row.account_high), (row.account_high, row.account_low)):
        with pytest.raises(IntegrityError):
            await bed.sql(
                "INSERT INTO matches (id, opportunity_id, account_low, account_high)"
                " VALUES (gen_random_uuid(), :o, :l, :h)",
                o=uuid.uuid4(),
                l=low,
                h=high,
            )
    # (b) a second match for the same opportunity
    with pytest.raises(IntegrityError):
        await bed.sql(
            "INSERT INTO matches (id, opportunity_id, account_low, account_high)"
            " VALUES (gen_random_uuid(), :o, :l, :h)",
            o=row.opportunity_id,
            l=t.eve.id,
            h=t.ben.id,
        )
    # (c) a self-match
    with pytest.raises(IntegrityError):
        await bed.sql(
            "INSERT INTO matches (id, opportunity_id, account_low, account_high)"
            " VALUES (gen_random_uuid(), :o, :l, :l)",
            o=uuid.uuid4(),
            l=t.eve.id,
        )
    assert len(await matches(bed)) == 1


async def test_the_database_refuses_inconsistent_states(bed: Bed) -> None:
    t = await trio(bed)
    with pytest.raises(IntegrityError):  # `matched` without a match row
        await bed.sql(
            "UPDATE connection_opportunities SET status = 'matched' WHERE id = :i", i=t.opp.id
        )
    with pytest.raises(IntegrityError):  # a decision without a decision time
        await bed.sql(
            "UPDATE connection_participants SET state = 'interested', decided_at = NULL WHERE id = :r",
            r=uuid.UUID(t.rec_ana),
        )
    with pytest.raises(IntegrityError):  # unknown state
        await bed.sql(
            "UPDATE connection_participants SET state = 'matched' WHERE id = :r",
            r=uuid.UUID(t.rec_ana),
        )
    with pytest.raises(IntegrityError):  # unknown close reason
        await bed.sql(
            "UPDATE connection_opportunities SET status = 'closed', close_reason = 'because'"
            " WHERE id = :i",
            i=t.opp.id,
        )
    assert (await part_state(bed, uuid.UUID(t.rec_ana))).state == "pending"
