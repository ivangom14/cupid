"""The SQL reciprocal predicate is equivalent to the pure domain `check_pair` (seeded random data,
birthdays, leap years and distance limits right at the geodesic distance)."""

import random
import uuid
from datetime import date, timedelta

import pytest
import sqlalchemy as sa

from cupid_api.modules.matchmaking.domain.compatibility import birth_date_window, check_pair
from cupid_api.modules.matchmaking.domain.model import CandidateFacts
from cupid_api.modules.matchmaking.infrastructure.search import compatible_among
from cupid_api.modules.profiles.application.matchmaking_facts import locality_distances_km
from cupid_api.modules.profiles.domain.catalog import Gender
from cupid_api.modules.profiles.domain.rules import declared_age
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db

CITIES = ["28079", "28065", "28006", "28005", "28092", "08019", "41091", "28007"]
TODAYS = [
    date(2027, 2, 28),
    date(2027, 3, 1),
    date(2028, 2, 29),
    date(2028, 3, 1),
    date(2026, 12, 9),
]


async def _insert(bed: Bed, facts: list[CandidateFacts]) -> None:
    async with bed.sm() as s:
        for f in facts:
            await s.execute(sa.text("INSERT INTO accounts (id) VALUES (:id)"), {"id": f.account_id})
            await s.execute(
                sa.text(
                    "INSERT INTO matchmaking_candidates (account_id, gender, birth_date, any_gender,"
                    " accepted_genders, age_min, age_max, max_distance_km, locality_id, location,"
                    " profile_version, preferences_version)"
                    " SELECT :id, :g, :b, :any, :acc, :lo, :hi, :km, l.id, l.location, 1, 1"
                    " FROM localities l WHERE l.id = :loc"
                ),
                {
                    "id": f.account_id,
                    "g": f.gender.value,
                    "b": f.birth_date,
                    "any": f.any_gender,
                    "acc": sorted(g.value for g in f.accepted_genders),
                    "lo": f.age_min,
                    "hi": f.age_max,
                    "km": f.max_distance_km,
                    "loc": f.locality_id,
                },
            )
        await s.commit()


def _population(rng: random.Random, n: int, today: date, limits: list[int]) -> list[CandidateFacts]:
    genders = list(Gender)
    people: list[CandidateFacts] = []
    for _ in range(n):
        age = rng.randint(18, 45)
        # Birthdays on and around the boundaries, plus 29 February births.
        base = date(today.year - age, today.month, min(today.day, 28))
        born = base + timedelta(days=rng.choice([-1, 0, 1, rng.randint(-200, 200)]))
        if rng.random() < 0.08:
            born = date(rng.choice([1996, 2000, 2004]), 2, 29)
        if declared_age(born, today) < 18:
            born = date(today.year - 18 - rng.randint(0, 6), 1, 1)
        lo = rng.randint(18, 30)
        any_gender = rng.random() < 0.4
        accepted = (
            frozenset(rng.sample(genders, rng.randint(2, 4))) if not any_gender else frozenset()
        )
        people.append(
            CandidateFacts(
                account_id=uuid.uuid4(),
                gender=rng.choice(genders),
                birth_date=born,
                any_gender=any_gender,
                accepted_genders=accepted,
                age_min=lo,
                age_max=min(99, lo + rng.randint(8, 60)),
                max_distance_km=rng.choice(limits + [300] * 3),
                locality_id=rng.choice(CITIES),
            )
        )
    return people


async def test_sql_predicate_equals_domain_check_pair(bed: Bed) -> None:
    rng = random.Random(20261211)  # noqa: S311 (deterministic test data)
    # Distance limits straddling the real distances between the sampled municipalities.
    async with bed.sm() as s:
        base = await locality_distances_km(s, [(a, b) for a in CITIES for b in CITIES if a < b])
    near = sorted({int(d) for d in base.values() if d < 300})
    limits = sorted({max(1, x + k) for x in near for k in (-1, 0, 1)} | {1, 300, 50})
    total = compatible = 0
    for today in TODAYS[:3]:
        bed.h.clock._now = bed.h.clock._now.replace(
            year=today.year, month=today.month, day=today.day
        )
        await bed.sql("TRUNCATE matchmaking_candidates, accounts CASCADE")
        people = _population(rng, 60, today, limits)
        await _insert(bed, people)
        async with bed.sm() as s:
            distances = await locality_distances_km(
                s, [(a.locality_id, b.locality_id) for a in people for b in people]
            )
            for seed in people:
                others = [p for p in people if p.account_id != seed.account_id]
                got = await compatible_among(s, seed, [p.account_id for p in others], today)
                for other in others:
                    expected = check_pair(
                        seed, other, distances[(seed.locality_id, other.locality_id)], today
                    ).ok
                    assert (other.account_id in got) == expected, (today, seed, other)
                    total += 1
                    compatible += expected
    assert total > 10_000
    assert 0.02 < compatible / total < 0.98  # the data exercises both outcomes


@pytest.mark.parametrize("today", [date(2027, 2, 28), date(2027, 3, 1), date(2028, 2, 29)])
async def test_birth_date_window_matches_declared_age_in_sql(bed: Bed, today: date) -> None:
    """The window dates passed to SQL select exactly the people `declared_age` says (leap years)."""
    await bed.sql("TRUNCATE accounts CASCADE")
    born = [date(1990, 1, 1) + timedelta(days=d) for d in range(0, 13_000, 7)]
    born += [date(y, 2, 29) for y in (1992, 1996, 2000, 2004)]
    async with bed.sm() as s:
        for lo, hi in [(18, 18), (25, 40), (29, 30), (18, 99)]:
            after, upto = birth_date_window(lo, hi, today)
            rows = (
                await s.execute(
                    sa.text(
                        "SELECT b FROM unnest(CAST(:bs AS date[])) AS t(b)"
                        " WHERE b > :after AND b <= :upto"
                    ),
                    {"bs": born, "after": after, "upto": upto},
                )
            ).all()
            in_sql = {r[0] for r in rows}
            in_py = {b for b in born if lo <= declared_age(b, today) <= hi}
            assert in_sql == in_py, (lo, hi, today)
