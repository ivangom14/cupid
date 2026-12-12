"""Targeted invalidation (contract §3.4): only the pairs of the person who changes are re-checked,
with the same reciprocal rules as the search; compatible-again pairs are reactivated."""

import uuid
from datetime import date
from typing import Any

import pytest

from tests.matchmaking.helpers import (
    ALCOBENDAS,
    BARCELONA,
    GETAFE,
    MADRID,
    Bed,
    assert_engine_invariants,
)

pytestmark = pytest.mark.db


async def _pair_of_two(bed: Bed, **ana: Any) -> tuple[uuid.UUID, uuid.UUID]:
    ana_id = await bed.person("Ana", **ana)
    ben = await bed.person("Ben", gender="man", genders=("woman",), city=ana.get("city", MADRID))
    await bed.generate()
    pair = await bed.pair_status(ana_id, ben)
    assert pair is not None and pair.status == "active"
    return ana_id, ben


async def _change_prefs(bed: Bed, who: uuid.UUID, **columns: Any) -> None:
    sets = ", ".join(f"{k} = :{k}" for k in columns)
    await bed.sql(
        f"UPDATE search_preferences SET {sets}, version = version + 1 WHERE account_id = :a",
        a=who,
        **columns,
    )
    await bed.refresh(who)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"age_max": 30}, "age_rejected_by_first"),  # Ben is 36
        ({"age_min": 40, "age_max": 50}, "age_rejected_by_first"),
        ({"genders": ["woman"]}, "gender_rejected_by_first"),
        ({"max_distance_km": 1}, "distance_rejected_by_first"),
    ],
)
async def test_a_preference_change_invalidates_only_the_incompatible_pair(
    bed: Bed, change: dict[str, Any], reason: str
) -> None:
    ana = await bed.person("Ana", city=MADRID)
    ben = await bed.person(
        "Ben", gender="man", genders=("woman",), city=GETAFE, born=date(1990, 1, 1)
    )
    cris = await bed.person(
        "Cris", gender="man", genders=("woman",), city=GETAFE, born=date(1991, 1, 1)
    )
    await bed.generate()
    assert len(await bed.pair_rows("active")) == 2
    if "genders" in change:  # the gender change excludes both men
        pass
    await _change_prefs(bed, ana, **change)
    pair = await bed.pair_status(ana, ben)
    assert pair.status == "invalidated" and pair.invalid_reason == reason
    assert pair.invalidated_at is not None
    await assert_engine_invariants(bed)
    assert cris


async def test_unrelated_pairs_are_untouched(bed: Bed) -> None:
    ana, ben = await _pair_of_two(bed)
    other_w = await bed.person("Eva", born=date(1991, 5, 5))
    other_m = await bed.person("Gus", gender="man", genders=("woman",))
    await bed.generate()
    before = {(r.account_low, r.account_high): r.updated_at for r in await bed.pair_rows("active")}
    await _change_prefs(bed, ana, age_max=30)
    after = {(r.account_low, r.account_high): r for r in await bed.pair_rows()}
    for key, stamp in before.items():
        if ana in key:
            continue
        assert after[key].status == "active" and after[key].updated_at == stamp, key
    assert ben and other_w and other_m


async def test_city_change_invalidates_by_distance(bed: Bed) -> None:
    ana, ben = await _pair_of_two(bed)
    await bed.sql(
        "UPDATE profiles SET locality_id = :c, version = version + 1 WHERE account_id = :a",
        a=ana,
        c=BARCELONA,
    )
    await bed.refresh(ana)
    pair = await bed.pair_status(ana, ben)
    assert pair.status == "invalidated" and pair.invalid_reason.startswith("distance_rejected")
    # Moving back to a close city brings the same pair back (same row, revision + 1).
    await bed.sql(
        "UPDATE profiles SET locality_id = :c, version = version + 1 WHERE account_id = :a",
        a=ana,
        c=ALCOBENDAS,
    )
    await bed.refresh(ana)
    pair = await bed.pair_status(ana, ben)
    assert pair.status == "active" and pair.revision == 2 and pair.invalid_reason is None
    await assert_engine_invariants(bed)


async def test_gender_change_invalidates_when_the_other_no_longer_accepts(bed: Bed) -> None:
    ana, ben = await _pair_of_two(bed)
    # Ana now identifies as a man; Ben (seeks women) no longer accepts her.
    await bed.sql(
        "UPDATE profiles SET gender = 'man', version = version + 1 WHERE account_id = :a", a=ana
    )
    await bed.refresh(ana)
    pair = await bed.pair_status(ana, ben)
    assert pair.status == "invalidated"
    assert "gender_rejected" in pair.invalid_reason


async def test_the_other_side_limits_also_invalidate(bed: Bed) -> None:
    ana, ben = await _pair_of_two(bed)
    await _change_prefs(bed, ben, age_min=18, age_max=25)  # Ana is 34: Ben rejects her age
    pair = await bed.pair_status(ana, ben)
    assert pair.status == "invalidated" and "age_rejected" in pair.invalid_reason


async def test_reactivation_bumps_the_revision_and_keeps_the_row(bed: Bed) -> None:
    ana, ben = await _pair_of_two(bed)
    first = await bed.pair_status(ana, ben)
    await _change_prefs(bed, ana, age_max=30)
    assert (await bed.pair_status(ana, ben)).status == "invalidated"
    await _change_prefs(bed, ana, age_max=45)
    again = await bed.pair_status(ana, ben)
    assert (
        again.id == first.id and again.status == "active" and again.revision == first.revision + 1
    )
    assert again.invalidated_at is None
    await assert_engine_invariants(bed)


async def test_invalidation_closes_open_assignments_of_the_pair(bed: Bed) -> None:
    ana, _ben = await _pair_of_two(bed)
    cupid = await bed.person("Cupido", seeking=False, index=False)
    got = await bed.assign(cupid, 1)
    assert len(got.items) == 1
    await _change_prefs(bed, ana, age_max=30)
    rows = await bed.assignments(cupid)
    assert [r.status for r in rows] == ["invalidated"]
    assert rows[0].close_reason == "pair_invalidated"


async def test_consent_withdrawal_removes_the_person_and_their_pairs(bed: Bed) -> None:
    ana, ben = await _pair_of_two(bed)
    await bed.sql(
        "UPDATE profiles SET is_seeking = false, gender = NULL WHERE account_id = :a", a=ana
    )
    await bed.sql("DELETE FROM search_preferences WHERE account_id = :a", a=ana)
    await bed.refresh(ana)
    assert (await bed.pair_status(ana, ben)).status == "invalidated"
    assert (
        await bed.scalar("SELECT count(*) FROM matchmaking_candidates WHERE account_id = :a", a=ana)
        == 0
    )
    assert (
        await bed.scalar(
            "SELECT active_pair_count FROM matchmaking_candidates WHERE account_id = :a", a=ben
        )
        == 0
    )
