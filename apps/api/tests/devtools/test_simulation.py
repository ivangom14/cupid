"""Fast checks of the in-memory matchmaking simulator (no database)."""

from dataclasses import replace
from datetime import date

import pytest

from cupid_api.devtools.matchmaking.population import (
    CITIES,
    PopulationConfig,
    generate_population,
    haversine_km,
)
from cupid_api.devtools.matchmaking.simulate import (
    STRATEGIES,
    Scenario,
    SimParams,
    Simulation,
    compatible_counts,
    explore_mix,
    gini,
    percentile,
    run_scenario,
    top_share,
)
from cupid_api.modules.matchmaking.domain.config import DEFAULT_CONFIG, validate_config
from cupid_api.modules.profiles.domain.catalog import (
    INTEREST_LABELS,
    LIFESTYLE_LABELS,
    TRAIT_LABELS,
    Gender,
)

TODAY = date(2026, 12, 11)
SMALL = Scenario("t", "test", 60, 15)
FAST = SimParams(rounds=6, brute_force_limit=200)


def test_population_is_deterministic_and_seed_dependent() -> None:
    cfg = PopulationConfig(n_people=80)
    a = generate_population(cfg, 7, TODAY)
    b = generate_population(cfg, 7, TODAY)
    c = generate_population(cfg, 8, TODAY)
    assert [p.facts for p in a.people] == [p.facts for p in b.people]
    assert [p.account_id for p in a.people] != [p.account_id for p in c.people]


def test_population_uses_catalog_ids_and_valid_preferences() -> None:
    pop = generate_population(PopulationConfig(n_people=300), 3, TODAY)
    genders = set()
    for f in pop.candidates:
        genders.add(f.gender)
        assert all(i in INTEREST_LABELS for i in f.interests)
        assert all(i in LIFESTYLE_LABELS for i in f.lifestyle)
        assert all(i in TRAIT_LABELS for i in f.traits)
        assert 18 <= f.age_min <= f.age_max <= 99
        assert 1 <= f.max_distance_km <= 300
        assert f.any_gender or f.accepted_genders  # never an accidental «accepts nobody»
        assert not (f.any_gender and f.accepted_genders)
    assert {Gender.NONBINARY, Gender.ANOTHER} & genders
    assert {c.locality_id for c in CITIES} >= {f.locality_id for f in pop.candidates}


def test_roles_and_new_profiles() -> None:
    cfg = PopulationConfig(n_people=400, share_cupid_only=0.2, share_both=0.2)
    pop = generate_population(cfg, 1, TODAY)
    assert all((p.facts is not None) == p.seeks for p in pop.people)
    assert any(p.cupid and not p.seeks for p in pop.people)
    assert any(p.cupid and p.seeks for p in pop.people)
    assert pop.new_ids and pop.new_ids <= {f.account_id for f in pop.candidates}


def test_haversine_known_distance() -> None:
    madrid, barcelona = CITIES[0], CITIES[1]
    d = haversine_km(madrid.lat, madrid.lon, barcelona.lat, barcelona.lon)
    assert 500 < d < 515


def test_simulation_is_deterministic() -> None:
    first = run_scenario(SMALL, STRATEGIES, 11, params=FAST)
    second = run_scenario(SMALL, STRATEGIES, 11, params=FAST)
    drop = {"cpu_s"}
    for name in first:
        assert {k: v for k, v in first[name].items() if k not in drop} == {
            k: v for k, v in second[name].items() if k not in drop
        }
    other = run_scenario(SMALL, STRATEGIES[:1], 12, params=FAST)
    assert other["A"]["pairs"] != first["A"]["pairs"] or other["A"]["gini"] != first["A"]["gini"]


@pytest.mark.parametrize("strategy", STRATEGIES, ids=lambda s: s.name)
def test_no_violations_duplicates_or_self_pairs(strategy: object) -> None:
    from cupid_api.devtools.matchmaking.simulate import Strategy, build_population

    assert isinstance(strategy, Strategy)
    pop = build_population(SMALL, 5)
    sim = Simulation(pop, DEFAULT_CONFIG, strategy, FAST, 5)
    row = sim.run(compatible_counts(pop))
    assert row["violations"] == 0
    assert row["duplicates"] == 0
    assert row["self_pairs"] == 0
    assert sim.violations() == 0
    assert all(low.int < high.int for low, high in sim.pairs)  # canonical, never (x, x)
    # pairs are a subset of the brute-force compatible ones
    assert isinstance(row["pairs"], int)
    assert isinstance(row["eligible_pairs"], int)
    assert row["pairs"] <= row["eligible_pairs"]
    # caps respected
    assert all(len(v) <= DEFAULT_CONFIG.max_active_pairs_per_person for v in sim.adj.values())
    assert all(p.assigned <= DEFAULT_CONFIG.max_assignments_per_pair for p in sim.pairs.values())
    # a Cupid never gets their own pair nor the same pair twice
    for cupid, idx in sim.cupid_pairs.items():
        by_index = {p.index: p for p in sim.pairs.values()}
        assert all(cupid not in (by_index[i].low, by_index[i].high) for i in idx)


def test_restrictive_preferences_give_fewer_compatible_pairs() -> None:
    broad = replace(SMALL, pref_mode="broad", city_mode="spread")
    tight = replace(SMALL, pref_mode="restrictive", city_mode="spread")
    from cupid_api.devtools.matchmaking.simulate import build_population

    assert (
        compatible_counts(build_population(broad, 2))[0]
        > compatible_counts(build_population(tight, 2))[0]
    )


def test_helpers() -> None:
    assert gini([5, 5, 5, 5]) == pytest.approx(0.0)
    assert gini([0, 0, 0, 10]) == pytest.approx(0.75)
    assert gini([]) == 0.0
    assert percentile([1.0, 2.0, 3.0, 4.0, 5.0], 50) == 3.0
    assert top_share([0, 0, 0, 0, 0, 0, 0, 0, 0, 10]) == 1.0
    for e in (0.0, 0.1, 0.25, 0.4):
        mix = explore_mix(e)
        assert mix["explore"] == e
        validate_config(replace(DEFAULT_CONFIG, bucket_mix=mix))
