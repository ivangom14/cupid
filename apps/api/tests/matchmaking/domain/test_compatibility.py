from datetime import date, timedelta

import pytest

from cupid_api.modules.matchmaking.domain.compatibility import (
    accepts_gender,
    age_on,
    birth_date_window,
    check_pair,
)
from cupid_api.modules.matchmaking.domain.model import IncompatibilityReason as R
from cupid_api.modules.profiles.domain.catalog import Gender
from tests.matchmaking.domain.factories import TODAY, make

W, M, NB, AN = Gender.WOMAN, Gender.MAN, Gender.NONBINARY, Gender.ANOTHER


def born_age(age: int) -> date:
    return date(TODAY.year - age, 1, 15)


def test_case_a_compatible() -> None:
    a = make(gender=W, born=born_age(29), accepts=(M,), age=(27, 36), km=50)
    b = make(gender=M, born=born_age(32), accepts=(W,), age=(25, 35), km=30)
    assert check_pair(a, b, 0.0, TODAY).ok


def test_case_b_age_mismatch() -> None:
    a = make(gender=W, born=born_age(29), accepts=(M,), age=(25, 35))
    b = make(gender=M, born=born_age(32), accepts=(W,), age=(30, 40))
    res = check_pair(a, b, 5.0, TODAY)
    assert not res.ok
    assert res.reasons == (R.AGE_REJECTED_BY_SECOND,)


def test_case_c_distance_uses_min() -> None:
    a = make(gender=W, accepts=(M,), km=40)
    b = make(gender=M, accepts=(W,), km=500)
    res = check_pair(a, b, 50.0, TODAY)
    assert not res.ok and res.reasons == (R.DISTANCE_REJECTED_BY_FIRST,)
    assert check_pair(b, a, 50.0, TODAY).reasons == (R.DISTANCE_REJECTED_BY_SECOND,)


def test_distance_limit_is_inclusive_and_same_municipality() -> None:
    a = make(gender=W, accepts=(M,), km=40)
    b = make(gender=M, accepts=(W,), km=60)
    assert check_pair(a, b, 40.0, TODAY).ok
    assert not check_pair(a, b, 40.01, TODAY).ok
    assert check_pair(a, b, 0.0, TODAY).ok


def test_gender_rules() -> None:
    w_multi = make(gender=W, accepts=(M, NB))
    nb = make(gender=NB, accepts=(W,))
    assert check_pair(w_multi, nb, 1, TODAY).ok
    another = make(gender=AN, accepts=(W,))
    assert not check_pair(w_multi, another, 1, TODAY).ok  # not accepted by w_multi
    anyone = make(gender=M, any_gender=True)
    assert check_pair(anyone, make(gender=AN, accepts=(M,)), 1, TODAY).ok
    assert accepts_gender(anyone, AN)


def test_empty_list_without_any_gender_accepts_nobody() -> None:
    nobody = make(gender=W, accepts=())
    other = make(gender=M, accepts=(W,))
    assert not accepts_gender(nobody, M)
    res = check_pair(nobody, other, 1, TODAY)
    assert not res.ok and R.GENDER_REJECTED_BY_FIRST in res.reasons


def test_own_gender_is_never_deduced() -> None:
    a = make(gender=W, accepts=(M,))
    b = make(gender=W, accepts=(W,))
    assert not check_pair(a, b, 1, TODAY).ok  # a does not accept women
    c = make(gender=W, accepts=(W,))
    assert check_pair(b, c, 1, TODAY).ok


def test_accumulates_all_reasons_and_is_symmetric() -> None:
    a = make(gender=W, accepts=(W,), age=(18, 20), km=5)
    b = make(gender=M, accepts=(M,), age=(18, 20), km=5, born=born_age(40))
    ab, ba = check_pair(a, b, 100.0, TODAY), check_pair(b, a, 100.0, TODAY)
    assert not ab.ok and not ba.ok
    assert set(ab.reasons) >= {
        R.GENDER_REJECTED_BY_FIRST,
        R.GENDER_REJECTED_BY_SECOND,
        R.AGE_REJECTED_BY_FIRST,
        R.DISTANCE_REJECTED_BY_FIRST,
        R.DISTANCE_REJECTED_BY_SECOND,
    }


def test_exact_age_limits_and_birthday() -> None:
    today = date(2026, 6, 10)
    viewer = make(gender=M, accepts=(W,), age=(30, 35))
    on_birthday = make(gender=W, accepts=(M,), born=date(1996, 6, 10))  # turns 30 today
    tomorrow = make(gender=W, accepts=(M,), born=date(1996, 6, 11))  # 29 until tomorrow
    assert age_on(on_birthday.birth_date, today) == 30
    # symmetric acceptance: viewer's range applies to the other side only
    assert check_pair(viewer, on_birthday, 1, today).ok is True
    assert R.AGE_REJECTED_BY_FIRST in check_pair(viewer, tomorrow, 1, today).reasons
    last_day_35 = make(gender=W, accepts=(M,), born=date(1990, 6, 11))  # 35 until 2026-06-11
    assert check_pair(viewer, last_day_35, 1, today).ok
    turned_36 = make(gender=W, accepts=(M,), born=date(1990, 6, 10))
    assert age_on(turned_36.birth_date, date(2026, 6, 10)) == 36
    assert not check_pair(viewer, turned_36, 1, today).ok


def test_leap_day_birthday() -> None:
    viewer = make(gender=M, accepts=(W,), age=(18, 99))
    leap = make(gender=W, accepts=(M,), born=date(2000, 2, 29), age=(25, 30))
    # Turns 25 on 1 March 2025 (common year): on 28 Feb 2025 she is still 24.
    assert age_on(leap.birth_date, date(2025, 2, 28)) == 24
    assert age_on(leap.birth_date, date(2025, 3, 1)) == 25
    assert age_on(leap.birth_date, date(2028, 2, 29)) == 28
    assert check_pair(viewer, leap, 1, TODAY).ok


def test_same_person_and_unknown_location() -> None:
    a = make()
    assert check_pair(a, a, 0.0, TODAY).reasons == (R.SAME_PERSON,)
    b = make(gender=M, accepts=(W,), locality="")
    assert R.LOCATION_UNKNOWN in check_pair(make(), b, 1.0, TODAY).reasons
    assert (
        R.LOCATION_UNKNOWN in check_pair(make(), make(gender=M, accepts=(W,)), None, TODAY).reasons
    )


def _equiv(today: date, age_min: int, age_max: int, start: date, end: date) -> None:
    after, on_or_before = birth_date_window(age_min, age_max, today)
    day = start
    while day <= end:
        expected = age_min <= age_on(day, today) <= age_max
        assert expected == (after < day <= on_or_before), (today, age_min, age_max, day)
        day += timedelta(days=1)


@pytest.mark.parametrize(
    "today",
    [
        date(2024, 2, 28),
        date(2024, 2, 29),
        date(2024, 3, 1),
        date(2025, 2, 28),
        date(2025, 3, 1),
        date(2026, 12, 11),
        date(2028, 2, 29),
        date(2100, 2, 28),  # 2100 is NOT a leap year
        date(2100, 3, 1),
        date(2000, 2, 29),
    ],
)
@pytest.mark.parametrize("ages", [(18, 18), (18, 99), (30, 35), (25, 25), (99, 99)])
def test_birth_date_window_equivalent_exhaustive(today: date, ages: tuple[int, int]) -> None:
    start = date(today.year - 105, 1, 1)
    _equiv(today, ages[0], ages[1], start, date(today.year, 12, 31))
