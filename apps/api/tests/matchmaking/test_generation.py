"""Pair generation (contract §5.1): strict, bounded, incremental, idempotent, single generator."""

import asyncio
import uuid
from datetime import date, timedelta

import pytest
import sqlalchemy as sa

from cupid_api.modules.matchmaking.application.generation import (
    GENERATOR_LOCK,
    GenerationReport,
    seed_one,
)
from tests.matchmaking.helpers import (
    BARCELONA,
    Bed,
    assert_engine_invariants,
)

pytestmark = pytest.mark.db


async def _population(bed: Bed) -> dict[str, uuid.UUID]:
    people = {
        "ana": await bed.person("Ana"),  # woman, seeks men 25-45 / 50 km
        "ben": await bed.person("Ben", gender="man", genders=("woman",), born=date(1990, 6, 1)),
        "carlos": await bed.person("Carlos", gender="man", genders=("woman",)),
        # Incompatible in exactly one way each:
        "dani_far": await bed.person("DaniFar", gender="man", genders=("woman",), city=BARCELONA),
        "eli_young": await bed.person(
            "EliYoung",
            gender="man",
            genders=("woman",),
            born=date(2006, 1, 1),
        ),
        "fran_gay": await bed.person("Fran", gender="man", genders=("man",)),
        "gina_other": await bed.person("Gina", gender="woman", genders=("man",)),
    }
    return people


async def test_generates_only_compatible_pairs_in_canonical_order(bed: Bed) -> None:
    p = await _population(bed)
    report = await bed.generate()
    assert report.ran and report.errors == 0
    pairs = {(r.account_low, r.account_high) for r in await bed.pair_rows("active")}
    expected = {tuple(sorted((p["ana"], p[m]))) for m in ("ben", "carlos")}
    # Gina (woman seeking men) is compatible with Ben and Carlos too: women-men pairs only.
    expected |= {tuple(sorted((p["gina_other"], p[m]))) for m in ("ben", "carlos")}
    assert pairs == expected
    for incompatible in ("dani_far", "eli_young", "fran_gay"):
        assert all(p[incompatible] not in pair for pair in pairs), incompatible
    await assert_engine_invariants(bed)


async def test_never_pairs_a_person_with_themselves(bed: Bed) -> None:
    ana = await bed.person("Ana", gender="woman", genders=("woman",))
    await bed.generate()
    assert await bed.pair_rows() == []
    with pytest.raises(Exception, match="canonical_order"):
        await bed.sql(
            "INSERT INTO matchmaking_pairs (id, account_low, account_high, bucket, score,"
            " engine_version, low_profile_version, high_profile_version, low_preferences_version,"
            " high_preferences_version) VALUES (gen_random_uuid(), :a, :a, 'explore', 1, 'x',"
            " 1, 1, 1, 1)",
            a=ana,
        )


async def test_generation_is_idempotent(bed: Bed) -> None:
    await _population(bed)
    first = await bed.generate()
    assert first.pairs_created > 0
    before = [(r.id, r.revision, r.updated_at) for r in await bed.pair_rows()]
    for _ in range(3):
        again = await bed.generate()
        assert again.pairs_created == 0 and again.pairs_reactivated == 0
    assert [(r.id, r.revision, r.updated_at) for r in await bed.pair_rows()] == before
    await assert_engine_invariants(bed)


async def test_per_person_cap_is_never_exceeded(bed: Bed) -> None:
    bed.config(max_active_pairs_per_person=2, pairs_per_seed=6)
    women = [await bed.person(f"W{i}", born=date(1992, 1, 1 + i)) for i in range(5)]
    men = [
        await bed.person(
            f"M{i}",
            gender="man",
            genders=("woman",),
            born=date(1991, 1, 1 + i),
        )
        for i in range(5)
    ]
    for _ in range(4):
        await bed.generate()
    counts = await bed.sql("SELECT account_id, active_pair_count FROM matchmaking_candidates")
    assert counts and all(r.active_pair_count <= 2 for r in counts)
    assert sum(r.active_pair_count for r in counts) == 2 * len(await bed.pair_rows("active"))
    await assert_engine_invariants(bed)
    assert women and men


async def test_scan_is_bounded_and_the_cursor_reaches_everyone_over_time(bed: Bed) -> None:
    bed.config(scan_budget_rows=3, pairs_per_seed=2, max_active_pairs_per_person=50)
    seed = await bed.person("Seed")
    men = [
        await bed.person(f"M{i}", gender="man", genders=("woman",), born=date(1991, 1, 1 + i))
        for i in range(9)
    ]
    scanned: list[int] = []
    for _ in range(12):
        async with bed.sm() as s:
            report = GenerationReport()
            await seed_one(s, bed.ctx, bed.ctx.config, seed, bed.now, report)
            await s.commit()
        scanned.append(report.scanned)
    assert max(scanned) <= 3  # never more than the scan budget per seed run
    paired = {
        r.account_high if r.account_low == seed else r.account_low
        for r in await bed.pair_rows("active")
    }
    assert paired == set(men)  # the rotating cursor did not exclude anyone for ever
    last = (
        await bed.sql(
            "SELECT last_found_count, last_seeded_at FROM matchmaking_candidates WHERE account_id = :a",
            a=seed,
        )
    )[0]
    assert last.last_seeded_at is not None and last.last_found_count is not None
    await assert_engine_invariants(bed)


async def test_pair_budget_per_seed_is_respected(bed: Bed) -> None:
    bed.config(pairs_per_seed=3, max_active_pairs_per_person=50)
    seed = await bed.person("Seed")
    for i in range(10):
        await bed.person(f"M{i}", gender="man", genders=("woman",), born=date(1991, 1, 1 + i))
    async with bed.sm() as s:
        report = GenerationReport()
        await seed_one(s, bed.ctx, bed.ctx.config, seed, bed.now, report)
        await s.commit()
    assert report.pairs_created == 3


async def test_two_concurrent_generations_leave_a_consistent_state(bed: Bed) -> None:
    for i in range(6):
        await bed.person(f"W{i}", born=date(1992, 1, 1 + i))
        await bed.person(f"M{i}", gender="man", genders=("woman",), born=date(1991, 1, 1 + i))
    reports = await asyncio.gather(
        *(bed.generate(max_seeds=20) for _ in range(4)), return_exceptions=False
    )
    assert any(r.ran for r in reports)  # at least one generator worked; the rest backed off
    assert all(r.errors == 0 for r in reports)
    await assert_engine_invariants(bed)
    # Whatever was missed (a back-off) is completed by the next run; the result is the same set.
    await bed.generate(max_seeds=20)
    await assert_engine_invariants(bed)


async def test_only_one_generator_runs_at_a_time(bed: Bed) -> None:
    await bed.person("Ana")
    async with bed.sm() as holder:
        await holder.execute(
            sa.text("SELECT pg_advisory_xact_lock(:a, :b)"),
            {"a": GENERATOR_LOCK[0], "b": GENERATOR_LOCK[1]},
        )
        report = await bed.generate()
        assert report.ran is False and report.seeds == 0
        await holder.rollback()
    assert (await bed.generate()).ran is True


async def test_reconcile_adds_missing_people_and_drops_stale_invisible_ones(bed: Bed) -> None:
    missing = await bed.person("Missing", index=False)
    gone = await bed.person("Gone")
    await bed.sql("UPDATE profiles SET is_seeking = false WHERE account_id = :a", a=gone)
    await bed.sql(
        "UPDATE matchmaking_candidates SET refreshed_at = :t WHERE account_id = :a",
        a=gone,
        t=bed.now - timedelta(hours=25),
    )
    report = await bed.generate(max_seeds=0, reconcile=True)
    assert report.refreshed >= 1 and report.removed == 1
    ids = {str(r[0]) for r in await bed.sql("SELECT account_id FROM matchmaking_candidates")}
    assert ids == {str(missing)}


async def test_new_and_unexposed_people_get_pairs_too(bed: Bed) -> None:
    """The exposure bucket exists: a person with nothing yet is offered (never invisible)."""
    bed.config(
        pairs_per_seed=1,
        bucket_mix={"affinity": 0.0, "moderate": 0.0, "explore": 0.0, "exposure": 1.0},
    )
    seed = await bed.person("Seed")
    men = [
        await bed.person(f"M{i}", gender="man", genders=("woman",), born=date(1991, 1, 1 + i))
        for i in range(4)
    ]
    # Everyone but the last man was already shown a lot.
    for m in men[:-1]:
        await bed.sql(
            "INSERT INTO matchmaking_exposure (account_id, period_start, assigned) VALUES (:a, :p, 40)",
            a=m,
            p=__import__(
                "cupid_api.modules.matchmaking.domain.exposure", fromlist=["period_start"]
            ).period_start(bed.now, 7),
        )
    async with bed.sm() as s:
        await seed_one(s, bed.ctx, bed.ctx.config, seed, bed.now, GenerationReport())
        await s.commit()
    rows = await bed.pair_rows("active")
    assert len(rows) == 1
    assert men[-1] in (rows[0].account_low, rows[0].account_high)
    assert rows[0].bucket == "exposure"
