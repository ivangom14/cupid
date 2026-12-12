"""End-to-end acceptance cases A-E (index -> generation -> assignment -> HTTP), reciprocal limits.

A compatible pair · B age rejected by one side · C distance = the smaller limit ·
D gender rejected by one side / empty list is not «anyone» · E a change after pairing.
"""

import datetime as dt

import pytest

from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db

SESENA = "45161"  # 44.9 km from Madrid


def born(age: int) -> dt.date:
    today = dt.date(2026, 12, 9)
    return dt.date(today.year - age, 1, 15)


async def _served(bed: Bed) -> list[dict[str, object]]:
    bed.counter += 1
    cupid = await bed.api_user(f"cupido{bed.counter}@example.com")
    return list((await cupid.request(3)).json()["items"])


async def test_case_a_compatible_pair_reaches_the_cupid(bed: Bed) -> None:
    a = await bed.person(
        "Ana", gender="woman", born=born(29), genders=("man",), age=(27, 36), km=50
    )
    b = await bed.person(
        "Beto", gender="man", born=born(32), genders=("woman",), age=(25, 35), km=30
    )
    await bed.generate()
    assert (await bed.pair_status(a, b)).status == "active"
    items = await _served(bed)
    assert len(items) == 1
    assert {items[0]["first"]["firstName"], items[0]["second"]["firstName"]} == {"Ana", "Beto"}  # type: ignore[index]


async def test_case_b_age_rejected_by_one_side_is_never_a_pair(bed: Bed) -> None:
    a = await bed.person("Ana", gender="woman", born=born(29), genders=("man",), age=(25, 35))
    b = await bed.person("Beto", gender="man", born=born(32), genders=("woman",), age=(30, 40))
    # Ana accepts Beto (32 in 25-35) but Beto does not accept Ana (29 not in 30-40).
    for _ in range(2):
        await bed.generate()
    assert await bed.pair_status(a, b) is None
    assert await _served(bed) == []


async def test_case_c_distance_is_the_smaller_of_both_limits(bed: Bed) -> None:
    near = await bed.person("Ana", gender="woman", km=40)
    far = await bed.person("Beto", gender="man", genders=("woman",), city=SESENA, km=300)
    await bed.generate()
    assert await bed.pair_status(near, far) is None  # 44.9 km > Ana's 40
    await bed.sql(
        "UPDATE search_preferences SET max_distance_km = 45, version = version + 1 WHERE account_id = :a",
        a=near,
    )
    await bed.refresh(near)
    await bed.generate()
    assert (await bed.pair_status(near, far)).status == "active"  # 44.9 <= min(45, 300)
    await bed.sql(
        "UPDATE search_preferences SET max_distance_km = 44, version = version + 1 WHERE account_id = :a",
        a=near,
    )
    await bed.refresh(near)
    assert (await bed.pair_status(near, far)).invalid_reason == "distance_rejected_by_first"


async def test_case_d_gender_is_one_directional_and_an_empty_list_is_not_anyone(bed: Bed) -> None:
    woman = await bed.person("Ana", gender="woman", genders=("woman",))
    man = await bed.person("Beto", gender="man", genders=("woman",))
    # Beto accepts women, Ana only accepts women: Beto is a man, so Ana rejects him.
    await bed.generate()
    assert await bed.pair_status(woman, man) is None
    # An empty list is NOT «anyone»: that person is not even a candidate (incomplete profile).
    nobody = await bed.person("Nadie", gender="woman", genders=(), any_gender=False, index=False)
    assert await bed.refresh(nobody) == "absent"
    anyone = await bed.person("Cualquiera", gender="woman", genders=(), any_gender=True)
    await bed.generate()
    assert (await bed.pair_status(anyone, man)).status == "active"  # Beto accepts women


async def test_case_e_a_change_after_pairing_never_reaches_the_cupid(bed: Bed) -> None:
    a = await bed.person("Ana", gender="woman", born=born(29), age=(25, 40))
    b = await bed.person("Beto", gender="man", born=born(32), genders=("woman",), age=(25, 40))
    await bed.generate()
    assert (await bed.pair_status(a, b)).status == "active"
    # Beto narrows his age range after the pair was stored but before any Cupid asked.
    await bed.sql(
        "UPDATE search_preferences SET age_min = 35, age_max = 45, version = version + 1"
        " WHERE account_id = :a",
        a=b,
    )
    await bed.refresh(b)
    assert (await bed.pair_status(a, b)).status == "invalidated"
    assert await _served(bed) == []
    # Even if the change happens without any event (CLI/out-of-band), delivery revalidates.
    d = await bed.person("Dora", gender="woman", born=born(36), age=(25, 40))
    await bed.generate()
    assert (await bed.pair_status(d, b)).status == "active"
    await bed.sql(
        "UPDATE search_preferences SET age_min = 40, age_max = 45 WHERE account_id = :a", a=b
    )  # no refresh: nothing published
    assert await _served(bed) == []
    assert (await bed.pair_status(d, b)).status == "invalidated"


async def test_case_d_bis_no_shared_interests_still_becomes_a_pair(bed: Bed) -> None:
    """Encargo §7 caso D: sin aficiones en común pero con todas las restricciones recíprocas
    cumplidas, la pareja se genera (los Cupidos aportan el criterio) y no se inventan chispas."""
    a = await bed.person(
        "Ana",
        gender="woman",
        born=born(30),
        interests=("running", "books"),
        lifestyle=(),
        traits=(),
    )
    b = await bed.person(
        "Beto",
        gender="man",
        born=born(31),
        genders=("woman",),
        interests=("market_cooking", "travel"),
        lifestyle=(),
        traits=(),
        city=SESENA,
    )
    await bed.generate()
    assert (await bed.pair_status(a, b)).status == "active"
    items = await _served(bed)
    assert len(items) == 1
    # Neither shared interests nor «Viven cerca» (44.9 km > 10 km): no invented sparks.
    assert items[0]["sparks"] == []
