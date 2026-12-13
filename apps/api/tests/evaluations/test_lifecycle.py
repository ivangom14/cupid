"""Account deletion: a deleted Cupid's votes are invalidated and anonymised; a deleted candidate's
pair vanishes and the votes about it are detached (no personal link left)."""

import uuid

import pytest

from cupid_api.modules.evaluations.application.cycles import sweep_cycles
from cupid_api.modules.evaluations.application.lifecycle import EvaluationsLifecycle
from cupid_api.modules.matchmaking.application.sync import MatchmakingLifecycle
from tests.evaluations.helpers import cupids, cycle_row, ev_ctx, one_pair, vote_new, votes
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db
PASSWORD = {"password": "horse-staple-lantern-42", "confirm": "DELETE"}


async def _delete_like_identity(bed: Bed, account_id: uuid.UUID) -> None:
    """What the identity service does: every listener, in order, in ONE transaction, then the
    post-commit hooks."""
    listeners = bed.h.app.state.identity.listeners
    async with bed.sm() as s:
        for listener in listeners:
            await listener.on_account_deleted(s, account_id, bed.now)
        await s.commit()
    async with bed.sm() as s:
        for listener in listeners:
            await listener.after_account_deleted(s, account_id)


def test_the_evaluations_listener_runs_before_matchmakings(bed: Bed) -> None:
    listeners = bed.h.app.state.identity.listeners
    kinds = [type(item) for item in listeners]
    assert kinds.index(EvaluationsLifecycle) < kinds.index(MatchmakingLifecycle)


async def test_a_deleted_cupid_keeps_no_trace_but_the_votes_stop_counting(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 4)
    for person in people:
        await vote_new(bed, person, "fit")
    assert (await cycle_row(bed, pair_id)).fits == 4
    await _delete_like_identity(bed, people[0])
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.valid_count, cycle.distinct_cupids) == (3, 3, 3)
    gone = await bed.sql("SELECT * FROM evaluations WHERE status = 'invalidated'")
    assert len(gone) == 1
    row = gone[0]
    assert row.invalid_reason == "account_deleted" and row.invalidated_by == "system"
    assert row.cupid_account_id is None and row.pair_id is None and row.assignment_id is None
    assert row.member_low is None and row.member_high is None and row.detached_at is not None
    assert row.decision == "fit"  # the number survives; the people do not
    for table in ("evaluation_cupid_daily", "evaluation_signals"):
        assert (
            await bed.scalar(
                f"SELECT count(*) FROM {table} WHERE cupid_account_id = :a", a=people[0]
            )
            == 0
        )
    assert len(await votes(bed, status="valid")) == 3


async def test_deleting_a_cupid_over_http_is_complete(bed: Bed) -> None:
    _w, _m, pair_id = await one_pair(bed)
    user = await bed.api_user("cupido@example.com", "Cupido")
    batch = (await user.request(1)).json()["items"][0]
    r = await user.post(
        f"/cupid/assignments/{batch['id']}/evaluation",
        {"decision": "no_fit", "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 201
    other = (await cupids(bed, 1))[0]
    await vote_new(bed, other, "fit")
    deleted = await bed.h.post("/api/v1/account/deletion", PASSWORD, token=user.token)
    assert deleted.status_code == 202, deleted.text
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits, cycle.valid_count) == (1, 0, 1)
    assert (
        await bed.scalar("SELECT count(*) FROM evaluations WHERE cupid_account_id = :a", a=user.id)
        == 0
    )
    assert (
        await bed.scalar(
            "SELECT count(*) FROM evaluation_cupid_daily WHERE cupid_account_id = :a", a=user.id
        )
        == 0
    )
    text = " ".join(
        str(v)
        for r in await bed.sql("SELECT * FROM evaluations WHERE status = 'invalidated'")
        for v in r
    )
    assert str(user.id) not in text


async def test_a_deleted_candidate_detaches_the_votes_without_losing_the_cupids_activity(
    bed: Bed,
) -> None:
    woman, man, pair_id = await one_pair(bed)
    people = await cupids(bed, 2)
    for person in people:
        await vote_new(bed, person, "fit")
    await _delete_like_identity(bed, woman)
    assert await bed.pair_status(woman, man) is None  # matchmaking erased the pair
    assert await bed.scalar("SELECT count(*) FROM evaluation_pair_cycles") == 0  # cascade
    rows = await votes(bed)
    assert len(rows) == 2 and all(
        r.pair_id is None
        and r.member_low is None
        and r.member_high is None
        and r.detached_at is not None
        and r.cupid_account_id in people
        and r.status == "valid"
        for r in rows
    )
    assert await bed.scalar("SELECT sum(fits) FROM evaluation_cupid_daily") == 2  # still theirs
    # The assignment row may survive, but without a pair it points at nobody.
    assert (
        await bed.scalar("SELECT count(*) FROM matchmaking_assignments WHERE pair_id IS NOT NULL")
        == 0
    )
    # Nobody can be linked to the deleted person from the votes.
    text = " ".join(str(v) for r in rows for v in r)
    assert str(woman) not in text and str(man) not in text and str(pair_id) not in text


async def test_the_sweep_stamps_votes_detached_by_the_database(bed: Bed) -> None:
    woman, _m, _p = await one_pair(bed)
    await vote_new(bed, (await cupids(bed, 1))[0], "fit")
    await bed.sql(
        "DELETE FROM matchmaking_pairs WHERE account_low = :a OR account_high = :a", a=woman
    )
    assert (await votes(bed))[
        0
    ].detached_at is None  # the FK nulled the link, nobody stamped it yet
    report = await sweep_cycles(bed.sm, ev_ctx(bed), bed.now)
    assert report.detached == 1 and (await votes(bed))[0].detached_at is not None
