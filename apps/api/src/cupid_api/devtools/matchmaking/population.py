# ruff: noqa: S311  (seeded PRNG for reproducible data, never for security)
"""Synthetic population generation, in memory and reproducible (Phase 5, development only).

Pure Python, no database. Reused by the in-memory simulator and, later, by the DB generator.
All people are fictitious: only opaque ids and catalog ids are produced (no names, no photos).

Distances: the simulator uses the haversine formula between municipality centres. The real engine
uses `ST_Distance` on `geography` (WGS84 spheroid); on the distances of interest (1-300 km) the
difference is below ~0.5 %, negligible for a simulation.
"""

import math
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from cupid_api.modules.matchmaking.domain.model import CandidateFacts
from cupid_api.modules.profiles.domain.catalog import (
    PROFILE_LIMITS,
    Gender,
    InterestId,
    LifestyleId,
    TraitId,
)

CityMode = Literal["realistic", "madrid_dense", "spread"]
PrefMode = Literal["mixed", "broad", "restrictive"]


@dataclass(frozen=True, slots=True)
class City:
    locality_id: str  # INE municipality code (as in the profiles catalog)
    name: str
    lat: float
    lon: float
    weight: float  # relative population (realistic mode)


CITIES: tuple[City, ...] = (
    City("28079", "Madrid", 40.4168, -3.7038, 3.3),
    City("08019", "Barcelona", 41.3874, 2.1686, 1.6),
    City("46250", "Valencia", 39.4699, -0.3763, 0.8),
    City("41091", "Sevilla", 37.3891, -5.9845, 0.68),
    City("50297", "Zaragoza", 41.6488, -0.8891, 0.67),
    City("29067", "Málaga", 36.7213, -4.4214, 0.58),
    City("48020", "Bilbao", 43.2630, -2.9350, 0.35),
    City("47186", "Valladolid", 41.6523, -4.7245, 0.3),
    City("07040", "Palma", 39.5696, 2.6502, 0.42),
    City("35016", "Las Palmas", 28.1235, -15.4363, 0.38),
)
_CITY_BY_ID = {c.locality_id: c for c in CITIES}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance on a sphere of radius 6371 km."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def city_distance_matrix() -> dict[tuple[str, str], float]:
    """Distance between the centres of every pair of cities (0 for the same municipality)."""
    out: dict[tuple[str, str], float] = {}
    for a in CITIES:
        for b in CITIES:
            out[(a.locality_id, b.locality_id)] = (
                0.0 if a is b else haversine_km(a.lat, a.lon, b.lat, b.lon)
            )
    return out


@dataclass(frozen=True, slots=True)
class PopulationConfig:
    """Knobs of the synthetic population. `n_people` counts everyone (Cupid-only included)."""

    n_people: int = 1000
    share_cupid_only: float = 0.10
    share_both: float = 0.15  # rest is seek-only
    city_mode: CityMode = "realistic"
    pref_mode: PrefMode = "mixed"
    share_new: float = 0.10  # profiles that joined within `new_profile_days`
    gender_weights: tuple[float, float, float, float] = (0.47, 0.47, 0.03, 0.03)
    age_mean: float = 31.0
    age_sd: float = 8.0
    share_any_gender: float = 0.06

    def __post_init__(self) -> None:
        if self.n_people < 0:
            raise ValueError("n_people debe ser >= 0")
        if not 0 <= self.share_cupid_only + self.share_both <= 1:
            raise ValueError("las proporciones de roles deben sumar <= 1")


@dataclass(frozen=True, slots=True)
class SyntheticPerson:
    account_id: UUID
    seeks: bool
    cupid: bool
    is_new: bool
    facts: CandidateFacts | None  # None for Cupid-only people (they are not candidates)


@dataclass(slots=True)
class Population:
    people: list[SyntheticPerson]
    today: date
    config: PopulationConfig
    seed: int
    candidates: list[CandidateFacts] = field(default_factory=list)  # ordered by account_id
    cupids: list[UUID] = field(default_factory=list)
    new_ids: set[UUID] = field(default_factory=set)


def _uuid(rng: random.Random) -> UUID:
    return UUID(int=rng.getrandbits(128), version=4)


def _pick_city(rng: random.Random, mode: CityMode) -> City:
    if mode == "spread":
        return rng.choice(CITIES)
    if mode == "madrid_dense":
        return CITIES[0] if rng.random() < 0.70 else rng.choice(CITIES[1:])
    return rng.choices(CITIES, weights=[c.weight for c in CITIES])[0]


def _pick_gender(rng: random.Random, weights: tuple[float, float, float, float]) -> Gender:
    order = (Gender.WOMAN, Gender.MAN, Gender.NONBINARY, Gender.ANOTHER)
    return rng.choices(order, weights=weights)[0]


def _pick_accepted(
    rng: random.Random, gender: Gender, share_any: float
) -> tuple[bool, frozenset[Gender]]:
    """(any_gender, accepted_genders). Never an empty non-any list (that accepts nobody)."""
    roll = rng.random()
    if roll < share_any:
        return True, frozenset()
    if gender in (Gender.NONBINARY, Gender.ANOTHER):
        if roll < 0.5:
            return True, frozenset()
        pool = list(Gender)
        return False, frozenset(rng.sample(pool, rng.randint(1, 3)))
    other = Gender.MAN if gender is Gender.WOMAN else Gender.WOMAN
    r = rng.random()
    if r < 0.80:
        return False, frozenset({other})
    if r < 0.90:
        return False, frozenset({gender})
    if r < 0.96:
        return False, frozenset({Gender.WOMAN, Gender.MAN})
    return False, frozenset({other, Gender.NONBINARY, Gender.ANOTHER})


def _pick_limits(rng: random.Random, mode: PrefMode, age: int) -> tuple[int, int, int]:
    """(age_min, age_max, max_distance_km), all within catalog limits."""
    if mode == "mixed":
        mode = "restrictive" if rng.random() < 0.30 else "broad"
    if mode == "broad":
        below, above = rng.randint(6, 15), rng.randint(8, 25)
        km = rng.choice((50, 100, 150, 300))
    else:
        below, above = rng.randint(1, 4), rng.randint(1, 5)
        km = rng.choice((5, 10, 15, 30))
    lo = max(PROFILE_LIMITS.min_age, age - below)
    hi = min(PROFILE_LIMITS.max_age, age + above)
    km = max(PROFILE_LIMITS.distance_min_km, min(PROFILE_LIMITS.distance_max_km, km))
    return lo, hi, km


def _zipf_sample[T](rng: random.Random, items: list[T], k: int) -> frozenset[T]:
    """k distinct items with popularity skew (first items are more popular)."""
    weights = [1.0 / (i + 3) for i in range(len(items))]
    chosen: set[int] = set()
    k = min(k, len(items))
    while len(chosen) < k:
        chosen.add(rng.choices(range(len(items)), weights=weights)[0])
    return frozenset(items[i] for i in chosen)


def _birth_date(today: date, age: int, rng: random.Random) -> date:
    base = date(today.year - age, today.month, min(today.day, 28))
    return base - timedelta(days=rng.randint(0, 364))


def generate_population(
    config: PopulationConfig, seed: int, today: date = date(2026, 12, 11)
) -> Population:
    """Deterministic for (config, seed). Candidates are seek-only + both; Cupids are cupid-only +
    both. Interests/lifestyle/traits use real catalog ids; optional lists may be empty."""
    rng = random.Random(f"population|{seed}")
    interest_ids = list(InterestId)
    lifestyle_ids = list(LifestyleId)
    trait_ids = list(TraitId)
    rng.shuffle(interest_ids)  # which interests are "popular" depends on the seed
    people: list[SyntheticPerson] = []
    for _ in range(config.n_people):
        roll = rng.random()
        if roll < config.share_cupid_only:
            seeks, cupid = False, True
        elif roll < config.share_cupid_only + config.share_both:
            seeks, cupid = True, True
        else:
            seeks, cupid = True, False
        account_id = _uuid(rng)
        is_new = rng.random() < config.share_new
        facts: CandidateFacts | None = None
        if seeks:
            gender = _pick_gender(rng, config.gender_weights)
            age = max(18, min(70, round(rng.gauss(config.age_mean, config.age_sd))))
            any_gender, accepted = _pick_accepted(rng, gender, config.share_any_gender)
            lo, hi, km = _pick_limits(rng, config.pref_mode, age)
            facts = CandidateFacts(
                account_id=account_id,
                gender=gender,
                birth_date=_birth_date(today, age, rng),
                any_gender=any_gender,
                accepted_genders=accepted,
                age_min=lo,
                age_max=hi,
                max_distance_km=km,
                locality_id=_pick_city(rng, config.city_mode).locality_id,
                interests=_zipf_sample(rng, interest_ids, rng.randint(3, 10)),
                lifestyle=_zipf_sample(rng, lifestyle_ids, rng.choice((0, 0, 1, 2, 3, 4, 5))),
                traits=_zipf_sample(rng, trait_ids, rng.choice((0, 0, 1, 2, 3, 4))),
            )
        people.append(SyntheticPerson(account_id, seeks, cupid, is_new, facts))
    candidates = sorted(
        (p.facts for p in people if p.facts is not None), key=lambda f: f.account_id.int
    )
    return Population(
        people=people,
        today=today,
        config=config,
        seed=seed,
        candidates=candidates,
        cupids=[p.account_id for p in people if p.cupid],
        new_ids={p.account_id for p in people if p.seeks and p.is_new},
    )
