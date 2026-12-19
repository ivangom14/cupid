"""Generation of opportunities (7B): requirements, idempotence, concurrency, recovery."""

import asyncio

import pytest

from cupid_api.modules.connections.application.generation import (
    CREATED,
    generate_one,
)
from cupid_api.modules.evaluations.application.support_queries import supported_pairs
from tests.connections.test_engine_helpers import (
    cctx,
    generate,
    lazy,
    make_supported,
    opportunities,
    participants,
    people,
    supported_cupids,
)
from tests.matchmaking.helpers import CONSENT_VERSION, Bed

pytestmark = pytest.mark.db


async def test_a_supported_pair_becomes_one_shared_opportunity_with_two_participants(
    bed: Bed,
) -> None:
    w, m = await people(bed, "A")
    voters = await supported_cupids(bed)
    pair_id = await make_supported(bed, w, m, voters)

    report = await generate(bed)

    assert (report.ran, report.scanned, report.created) == (True, 1, 1)
    [opp] = await opportunities(bed)
    low, high = sorted((w, m))
    assert (opp.pair_id, opp.account_low, opp.account_high, opp.cycle) == (pair_id, low, high, 1)
    assert opp.status == "open" and opp.close_reason is None
    assert (opp.support_valid_count, opp.support_fits) == (5, 5)
    assert (opp.rules_version, opp.attribution_version) == ("rec-1", "attr-1")
    assert opp.support_policy_version == "sup-1"
    assert opp.available_at == bed.now and (opp.expires_at - opp.available_at).days == 14
    parts = await participants(bed, opp.id)
    assert len(parts) == 2 and parts[0].id != parts[1].id
    assert {p.account_id for p in parts} == {w, m}
    assert all(p.other_account_id != p.account_id and p.state == "pending" for p in parts)
    assert all(p.decided_at is None and p.delivered_at is None for p in parts)
    # The pair is locked, the evidence has one row per Cupid and both events were written.
    assert await bed.scalar("SELECT recommendation_lock FROM matchmaking_pairs") == "recommended"
    rows = await bed.sql(
        "SELECT cupid_account_id, decision FROM connection_evidence WHERE opportunity_id = :o",
        o=opp.id,
    )
    assert {r.cupid_account_id for r in rows} == set(voters) and {r.decision for r in rows} == {
        "fit"
    }
    kinds = await bed.sql("SELECT kind FROM connection_events ORDER BY id")
    assert [k.kind for k in kinds] == ["recommendation_created", "contribution_recorded"]


async def test_a_pair_without_support_gets_nothing(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await bed.make_pair(w, m)
    from tests.evaluations.helpers import vote_new

    for c in await supported_cupids(bed, 2):
        await vote_new(bed, c, "fit")  # 2 votes: collecting, not supported
    report = await generate(bed)
    assert report.scanned == 0 and report.created == 0
    assert await opportunities(bed) == []
    assert await bed.scalar("SELECT recommendation_lock FROM matchmaking_pairs") is None


async def test_the_evidence_references_every_valid_vote_of_the_cycle(bed: Bed) -> None:
    w, m = await people(bed, "A")
    voters = await supported_cupids(bed, 7)
    await make_supported(bed, w, m, voters, ("no_fit", *("fit",) * 6))
    await generate(bed)
    [opp] = await opportunities(bed)
    assert (opp.support_valid_count, opp.support_fits) == (7, 6)
    evidence = await bed.sql(
        "SELECT cupid_account_id, decision FROM connection_evidence WHERE opportunity_id = :o",
        o=opp.id,
    )
    assert {e.cupid_account_id for e in evidence} == set(voters)
    assert sorted(e.decision for e in evidence) == ["fit"] * 6 + ["no_fit"]


async def test_generation_is_idempotent(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    first, second = await generate(bed), await generate(bed)
    assert first.created == 1
    # D-06: frozen pairs are not even scanned by the periodic pass.
    assert second.created == 0 and second.scanned == 0
    assert len(await opportunities(bed)) == 1 and len(await participants(bed)) == 2


async def test_two_generators_at_once_create_one_opportunity(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    results = await asyncio.gather(lazy(bed, w), lazy(bed, m), generate(bed), generate(bed))
    assert len(await opportunities(bed)) == 1
    assert len(await participants(bed)) == 2
    created = results[0] + results[1] + results[2].created + results[3].created
    assert created == 1


async def test_the_unique_constraints_are_the_safety_net_of_generate_one(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    async with bed.sm() as s:
        page = await supported_pairs(s)
        await s.rollback()
    [pair] = page.items
    async with bed.sm() as s1, bed.sm() as s2:
        assert await generate_one(s1, cctx(bed), pair, bed.now) == CREATED
        await s1.commit()
        # A stale copy of the same pair (taken before the first commit) must be a no-op.
        outcome = await generate_one(s2, cctx(bed), pair, bed.now)
        await s2.rollback()
    assert outcome in {"locked", "conflict", "has_opportunity"}
    assert len(await opportunities(bed)) == 1


async def test_lazy_generation_creates_only_the_callers_pairs(bed: Bed) -> None:
    w1, m1 = await people(bed, "A", born_day=1)
    w2, m2 = await people(bed, "B", born_day=2)
    voters = await supported_cupids(bed)
    await make_supported(bed, w1, m1, voters)
    await make_supported(bed, w2, m2, voters)
    assert await lazy(bed, w1) == 1
    [opp] = await opportunities(bed)
    assert {opp.account_low, opp.account_high} == {w1, m1}
    assert await lazy(bed, w1) == 0  # nothing left for her


async def test_lazy_generation_is_bounded(bed: Bed) -> None:
    from tests.connections.test_engine_helpers import policy

    policy(bed, lazy_generation_limit=1)
    w, m1 = await people(bed, "A", born_day=1)
    _w2, m2 = await people(bed, "B", born_day=2)
    voters = await supported_cupids(bed)
    await make_supported(bed, w, m1, voters)
    await make_supported(bed, w, m2, voters)
    assert await lazy(bed, w) == 1
    assert await lazy(bed, w) == 1  # the next call takes the next one
    assert len(await opportunities(bed)) == 2


async def test_a_pair_whose_members_are_no_longer_compatible_is_not_recommended(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    # She stops accepting men: reciprocal preferences are broken (checked live, not from the index).
    await bed.sql(
        "UPDATE search_preferences SET genders = ARRAY['woman'] WHERE account_id = :a", a=w
    )
    report = await generate(bed)
    assert report.created == 0 and report.skipped.get("not_compatible") == 1
    assert await opportunities(bed) == []


async def test_withdrawn_consent_or_seeking_off_blocks_generation(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await bed.sql(
        "INSERT INTO consent_records (account_id, kind, version, status)"
        " VALUES (:a, 'sensitive_profile_data', :v, 'withdrawn')",
        a=m,
        v=CONSENT_VERSION,
    )
    assert (await generate(bed)).created == 0
    assert await opportunities(bed) == []


async def test_a_member_who_stopped_seeking_blocks_generation(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await bed.sql("UPDATE profiles SET is_seeking = false WHERE account_id = :a", a=w)
    assert (await generate(bed)).created == 0


async def test_a_disabled_account_blocks_generation(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=w)
    assert (await generate(bed)).created == 0


async def test_an_invalidated_pair_is_not_recommended(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await bed.sql("UPDATE matchmaking_pairs SET status = 'invalidated', invalid_reason = 'test'")
    report = await generate(bed)
    assert report.created == 0 and await opportunities(bed) == []


async def test_a_pair_that_moved_to_another_cycle_is_not_recommended_from_the_old_one(
    bed: Bed,
) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    async with bed.sm() as s:
        [pair] = (await supported_pairs(s)).items
        await s.rollback()
    await bed.sql("UPDATE matchmaking_pairs SET evaluation_cycle = 2")
    async with bed.sm() as s:
        outcome = await generate_one(s, cctx(bed), pair, bed.now)  # stale snapshot
        await s.rollback()
    assert outcome == "cycle_changed"
    assert (await generate(bed)).created == 0  # the walk only sees the CURRENT cycle


async def test_after_a_match_no_opportunity_is_ever_created_again(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    low, high = sorted((w, m))
    await bed.sql(
        "INSERT INTO matches (id, account_low, account_high, rules_version)"
        " VALUES (gen_random_uuid(), :l, :h, 'rec-1')",
        l=low,
        h=high,
    )
    report = await generate(bed)
    assert report.created == 0 and report.skipped.get("matched") == 1


async def test_a_declined_pair_is_never_recommended_again(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await generate(bed)
    [opp] = await opportunities(bed)
    # Simulate: it expired while a decline was in force (what B's decision + expiry leave behind).
    await bed.sql(
        "UPDATE connection_participants SET state = 'declined', decided_at = now() WHERE account_id = :a",
        a=w,
    )
    await bed.sql(
        "UPDATE connection_opportunities SET status = 'closed', close_reason = 'declined',"
        " closed_at = now() WHERE id = :o",
        o=opp.id,
    )
    await bed.sql(
        "UPDATE matchmaking_pairs SET recommendation_lock = NULL"
    )  # even without the lock
    report = await generate(bed)
    assert report.created == 0 and report.skipped.get("declined_memory") == 1
    assert len(await opportunities(bed)) == 1


async def test_a_run_recovers_a_supported_pair_that_never_got_its_opportunity(bed: Bed) -> None:
    """Crash between the vote and the generation: the persisted `supported` state is enough."""
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    assert await opportunities(bed) == []  # nothing was generated "in time"
    bed.h.clock.advance(days=3)  # the pair waited; generation is not time-sensitive
    report = await generate(bed)
    assert report.created == 1
    [opp] = await opportunities(bed)
    assert opp.available_at == bed.now


async def test_a_second_runner_holding_the_lock_makes_the_first_a_no_op(bed: Bed) -> None:
    import sqlalchemy as sa

    from cupid_api.modules.connections.application.generation import GENERATION_LOCK_NAMESPACE

    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    async with bed.sm() as holder:
        await holder.execute(
            sa.text("SELECT pg_advisory_xact_lock(:ns, 0)"), {"ns": GENERATION_LOCK_NAMESPACE}
        )
        report = await generate(bed)
        assert report.ran is False and report.created == 0
        await holder.rollback()
    assert (await generate(bed)).created == 1


async def test_the_report_only_carries_counts(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    counts = (await generate(bed)).as_counts()
    assert set(counts) <= {"scanned", "created", "deferred_caps"} | {
        f"skipped_{k}" for k in ("locked",)
    }
    assert all(isinstance(v, int) for v in counts.values())
