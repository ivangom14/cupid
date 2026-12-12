"""Strict, reciprocal compatibility (contract §2). Age, gender and distance are hard limits."""

from datetime import date

from cupid_api.modules.matchmaking.domain.model import (
    CandidateFacts,
    Compatibility,
    IncompatibilityReason,
)
from cupid_api.modules.profiles.domain.catalog import Gender
from cupid_api.modules.profiles.domain.rules import declared_age

R = IncompatibilityReason


def age_on(birth_date: date, today: date) -> int:
    return declared_age(birth_date, today)


def _years_back(today: date, years: int) -> date:
    """`today` shifted `years` back; 29 Feb in a common year becomes 28 Feb."""
    year = today.year - years
    if year < 1:
        return date.min
    try:
        return today.replace(year=year)
    except ValueError:
        return date(year, 2, 28)


def birth_date_window(age_min: int, age_max: int, today: date) -> tuple[date, date]:
    """`(born_after_exclusive, born_on_or_before)` with
    `age_min <= age_on(b, today) <= age_max  <=>  after < b <= on_or_before`.

    age >= n  <=>  b <= today - n years (28 Feb when today is 29 Feb in a common year);
    age <= m  <=>  not (age >= m + 1)  <=>  b > today - (m + 1) years.
    """
    return _years_back(today, age_max + 1), _years_back(today, age_min)


def accepts_gender(viewer: CandidateFacts, other_gender: Gender) -> bool:
    """`any_gender` is explicit; an empty list accepts nobody; own gender never implies anything."""
    if viewer.any_gender:
        return True
    return other_gender in viewer.accepted_genders


def _age_ok(viewer: CandidateFacts, other: CandidateFacts, today: date) -> bool:
    return viewer.age_min <= age_on(other.birth_date, today) <= viewer.age_max


def check_pair(
    a: CandidateFacts, b: CandidateFacts, distance_km: float | None, today: date
) -> Compatibility:
    """Reciprocal check; accumulates ALL reasons. `ok` is symmetric in (a, b)."""
    if a.account_id == b.account_id:
        return Compatibility(False, (R.SAME_PERSON,))
    reasons: list[IncompatibilityReason] = []
    if not accepts_gender(a, b.gender):
        reasons.append(R.GENDER_REJECTED_BY_FIRST)
    if not accepts_gender(b, a.gender):
        reasons.append(R.GENDER_REJECTED_BY_SECOND)
    if not _age_ok(a, b, today):
        reasons.append(R.AGE_REJECTED_BY_FIRST)
    if not _age_ok(b, a, today):
        reasons.append(R.AGE_REJECTED_BY_SECOND)
    if not a.locality_id or not b.locality_id or distance_km is None:
        reasons.append(R.LOCATION_UNKNOWN)
    else:
        if distance_km > a.max_distance_km:
            reasons.append(R.DISTANCE_REJECTED_BY_FIRST)
        if distance_km > b.max_distance_km:
            reasons.append(R.DISTANCE_REJECTED_BY_SECOND)
    return Compatibility(not reasons, tuple(reasons))
