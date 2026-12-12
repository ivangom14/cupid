"""Eligibility of the candidate index (contract §3.2): who is a candidate, and when they stop."""

from datetime import date

import pytest
import sqlalchemy as sa

from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.sync import Refresh
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def indexed(bed: Bed) -> set[str]:
    rows = await bed.sql("SELECT account_id FROM matchmaking_candidates")
    return {str(r[0]) for r in rows}


async def test_complete_seeking_person_is_indexed_with_internal_facts(bed: Bed) -> None:
    ana = await bed.person("Ana", interests=("running", "books"), traits=("curiosity",))
    assert str(ana) in await indexed(bed)
    row = (await bed.sql("SELECT * FROM matchmaking_candidates"))[0]
    assert row.gender == "woman"
    assert row.accepted_genders == ["man"]
    assert (row.age_min, row.age_max, row.max_distance_km) == (25, 45, 50)
    assert row.interests == ["books", "running"]
    assert row.traits == ["curiosity"]
    assert row.active_pair_count == 0
    assert row.profile_version == 1 and row.preferences_version == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"photos": 0},  # incomplete: no photo
        {"genders": ()},  # incomplete: no preference genders
        {"seeking": False},  # Cupid only
        {"consent": False},  # sensitive-data consent missing
        {"status": "disabled"},  # disabled account
        {"born": date(2010, 1, 1)},  # under 18
    ],
)
async def test_not_visible_people_are_not_indexed(bed: Bed, overrides: dict[str, object]) -> None:
    await bed.person("Ana", **overrides)  # type: ignore[arg-type]
    assert await indexed(bed) == set()


async def test_any_gender_is_explicit_and_indexed_without_genders(bed: Bed) -> None:
    ana = await bed.person("Ana", genders=(), any_gender=True)
    row = (await bed.sql("SELECT any_gender, accepted_genders FROM matchmaking_candidates"))[0]
    assert row.any_gender is True and row.accepted_genders == []
    assert str(ana) in await indexed(bed)


async def test_becoming_ineligible_removes_the_row_and_returning_adds_it_back(bed: Bed) -> None:
    ana = await bed.person("Ana")
    ben = await bed.person("Ben", gender="man", genders=("woman",))
    await bed.generate()
    assert await bed.pair_status(ana, ben) is not None
    await bed.sql("UPDATE profiles SET is_seeking = false WHERE account_id = :a", a=ana)
    assert await bed.refresh(ana) == Refresh.REMOVED
    assert str(ana) not in await indexed(bed)
    assert (await bed.pair_status(ana, ben)).status == "invalidated"
    assert (await bed.pair_status(ana, ben)).invalid_reason == "not_visible"
    await bed.sql("UPDATE profiles SET is_seeking = true WHERE account_id = :a", a=ana)
    assert await bed.refresh(ana) == Refresh.ADDED
    # Back in the pool, the old pair is valid again: reactivated in the same row, revision + 1.
    pair = await bed.pair_status(ana, ben)
    assert pair.status == "active" and pair.revision == 2 and pair.invalid_reason is None


async def test_refresh_is_idempotent_and_reports_unchanged(bed: Bed) -> None:
    ana = await bed.person("Ana")
    assert await bed.refresh(ana) == Refresh.UNCHANGED
    assert await bed.refresh(ana) == Refresh.UNCHANGED
    assert (
        await bed.refresh(await bed.person("Cupido", seeking=False, index=False)) == Refresh.ABSENT
    )


async def test_synthetic_accounts_never_enter_the_index_in_production(
    bed: Bed, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await bed.person("Ana", index=False)
    await bed.sql(
        "INSERT INTO dev_synthetic_accounts (account_id, dataset, seed) VALUES (:a, 'd', 1)", a=ana
    )
    monkeypatch.setattr(MatchmakingContext, "exclude_synthetic", property(lambda self: True))
    assert await bed.refresh(ana) == Refresh.ABSENT
    monkeypatch.undo()
    assert await bed.refresh(ana) == Refresh.ADDED  # development: allowed and marked


async def test_index_constraints_reject_inconsistent_rows(bed: Bed) -> None:
    ana = await bed.person("Ana")
    for change in (
        "any_gender = true",  # any_gender together with a non-empty list
        "age_min = 17",
        "age_max = 100",
        "max_distance_km = 0",
        "gender = 'x'",
        "active_pair_count = -1",
    ):
        with pytest.raises(sa.exc.IntegrityError, match=r"check|violates"):
            await bed.sql(
                f"UPDATE matchmaking_candidates SET {change} WHERE account_id = :a",
                a=ana,
            )
