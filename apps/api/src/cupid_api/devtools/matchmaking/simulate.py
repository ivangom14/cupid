# ruff: noqa: S311  (seeded PRNG for reproducible simulations, never for security)
"""In-memory, reproducible simulation of the matchmaking engine (Phase 5, development only).

Uses EXACTLY the domain functions (`check_pair`, `choose_partners`, `rank_for_cupid`,
`exposure_ok`, ...); only the persistence is modelled with dictionaries. Models:

* generation rounds: seeds ordered by (active pairs, last seeded), a scan budget of rows examined
  per seed over a rotating cursor, `max_active_pairs_per_person`, `pairs_per_seed`;
* assignment rounds: a selection window of stored pairs in index order (assigned_count, score
  desc), `rank_for_cupid`, per-pair and per-person caps, no own pairs, no repeat per Cupid,
  one person at most once per batch; a fraction of assignments is viewed, the rest expires and
  returns its slot (so exposure = viewed assignments).

Rows examined are counted as rows VISITED along the cursor (upper bound: the real SQL discards
many through indexes). Distances are haversine between municipality centres (real: ST_Distance on
geography; negligible difference). Not evidence of romantic success: it measures coverage,
fairness and cost on synthetic data.

    python -m cupid_api.devtools.matchmaking.simulate [--scenario NAME|all] [--seed N] [--out FILE]
"""

import argparse
import random
import sys
import time
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from statistics import median
from uuid import UUID

from cupid_api.devtools.matchmaking.population import (
    CityMode,
    Population,
    PopulationConfig,
    PrefMode,
    city_distance_matrix,
    generate_population,
)
from cupid_api.modules.matchmaking.domain.compatibility import check_pair
from cupid_api.modules.matchmaking.domain.config import DEFAULT_CONFIG, EngineConfig
from cupid_api.modules.matchmaking.domain.exposure import below_target, exposure_ok
from cupid_api.modules.matchmaking.domain.model import (
    CandidateFacts,
    PairCandidate,
    PartnerOption,
)
from cupid_api.modules.matchmaking.domain.selection import (
    choose_partners,
    rank_for_cupid,
    stable_hash,
)

TODAY = date(2026, 12, 11)
_DIST = city_distance_matrix()

Number = int | float | None
Row = dict[str, Number]


@dataclass(frozen=True, slots=True)
class Strategy:
    name: str
    bucket_mix: dict[str, float]
    exposure_priority: bool  # False: no target, no "new" flags (pure affinity)


STRATEGY_A = Strategy(
    "A", {"affinity": 1.0, "moderate": 0.0, "explore": 0.0, "exposure": 0.0}, False
)
STRATEGY_B = Strategy(
    "B", {"affinity": 0.6, "moderate": 0.0, "explore": 0.0, "exposure": 0.4}, True
)
STRATEGY_C = Strategy("C", dict(DEFAULT_CONFIG.bucket_mix), True)
STRATEGIES = (STRATEGY_A, STRATEGY_B, STRATEGY_C)


def explore_mix(explore: float) -> dict[str, float]:
    """Default mix with `explore` share; the rest keeps the default proportions."""
    base = DEFAULT_CONFIG.bucket_mix
    rest = 1.0 - explore
    scale = rest / (1.0 - base["explore"])
    mix = {k: round(v * scale, 6) for k, v in base.items() if k != "explore"}
    mix["explore"] = explore
    mix["exposure"] = round(1.0 - sum(v for k, v in mix.items() if k != "exposure"), 6)
    return mix


@dataclass(frozen=True, slots=True)
class SimParams:
    rounds: int = 40  # each: one generation run + one assignment round
    cupid_request_rate: float = 0.3  # share of Cupids asking in a round
    view_fraction: float = 0.8  # assigned that are really viewed (rest expires)
    resort_every: int = 20  # re-sort the stored-pairs index every N Cupid requests
    random_start_cursor: bool = True
    rank_variant: str = "domain"  # "domain" (rank_for_cupid) | "max_member" (experiment)
    brute_force_limit: int = 1000


@dataclass(slots=True)
class _Pair:
    low: UUID
    high: UUID
    score: int
    bucket: str
    index: int
    assigned: int = 0


def percentile(values: list[float], p: float) -> float:
    """Linear-interpolated percentile (p in 0..100); 0.0 for an empty list."""
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def gini(values: list[int]) -> float:
    """Gini coefficient (0 equal, 1 concentrated); 0.0 when the total is 0."""
    n = len(values)
    total = sum(values)
    if n == 0 or total == 0:
        return 0.0
    ordered = sorted(values)
    cum = sum((i + 1) * v for i, v in enumerate(ordered))
    return (2 * cum) / (n * total) - (n + 1) / n


def top_share(values: list[int], fraction: float = 0.10) -> float:
    total = sum(values)
    if not values or total == 0:
        return 0.0
    k = max(1, round(len(values) * fraction))
    return sum(sorted(values, reverse=True)[:k]) / total


def _dist(a: CandidateFacts, b: CandidateFacts) -> float:
    return _DIST[(a.locality_id, b.locality_id)]


def compatible_counts(pop: Population) -> tuple[int, dict[UUID, int]]:
    """Brute force (all pairs through `check_pair`): (compatible pairs, per-person count)."""
    counts: dict[UUID, int] = {c.account_id: 0 for c in pop.candidates}
    total = 0
    cands = pop.candidates
    for i, a in enumerate(cands):
        for b in cands[i + 1 :]:
            if check_pair(a, b, _dist(a, b), pop.today).ok:
                total += 1
                counts[a.account_id] += 1
                counts[b.account_id] += 1
    return total, counts


class Simulation:
    """One run: population + engine config + strategy -> metrics."""

    def __init__(
        self,
        pop: Population,
        config: EngineConfig,
        strategy: Strategy,
        params: SimParams,
        seed: int,
    ) -> None:
        self.pop = pop
        self.params = params
        self.strategy = strategy
        self.config = replace(
            config,
            bucket_mix=dict(strategy.bucket_mix),
            min_views_target_per_period=(
                config.min_views_target_per_period if strategy.exposure_priority else 0
            ),
        )
        self.salt = f"sim|{seed}"
        self.rng = random.Random(f"run|{seed}|{strategy.name}")
        self.by_id = {c.account_id: c for c in pop.candidates}
        self.is_new = pop.new_ids if strategy.exposure_priority else set()
        self.pairs: dict[tuple[UUID, UUID], _Pair] = {}
        self.adj: dict[UUID, set[UUID]] = {c.account_id: set() for c in pop.candidates}
        self.cursor: dict[UUID, int] = {}
        self.last_seeded: dict[UUID, int] = {}
        self.exposure: dict[UUID, int] = {c.account_id: 0 for c in pop.candidates}
        self.history: set[tuple[UUID, UUID]] = set()  # (cupid, person_low) per pair index key
        self.cupid_pairs: dict[UUID, set[int]] = {}
        self.cupid_persons: dict[UUID, set[UUID]] = {}
        self.rows_examined = 0
        self.seeds_run = 0
        self.seeds_empty = 0
        self.issued = 0
        self.viewed = 0
        self.exhausted = 0
        self.requests = 0
        self.duplicate_attempts = 0
        self.self_pairs = 0
        self.distinct_pairs_viewed: set[int] = set()
        self.cpu = 0.0

    # --- generation ---------------------------------------------------------------------
    def _seed_order(self, round_no: int) -> list[CandidateFacts]:
        cap = self.config.max_active_pairs_per_person
        eligible = [c for c in self.pop.candidates if len(self.adj[c.account_id]) < cap]
        eligible.sort(
            key=lambda c: (len(self.adj[c.account_id]), self.last_seeded.get(c.account_id, -1))
        )
        return eligible[: self.config.seeds_per_run]

    def _seed_one(self, seed: CandidateFacts, round_no: int) -> None:
        cfg = self.config
        pool = self.pop.candidates
        n = len(pool)
        self.seeds_run += 1
        self.last_seeded[seed.account_id] = round_no
        if seed.account_id not in self.cursor:
            start = 0
            if self.params.random_start_cursor and n:
                start = self.rng.randrange(n)
            self.cursor[seed.account_id] = start
        pos = self.cursor[seed.account_id]
        examined = min(cfg.scan_budget_rows, n)
        mine = self.adj[seed.account_id]
        options: list[PartnerOption] = []
        for step in range(examined):
            other = pool[(pos + step) % n]
            if other.account_id == seed.account_id or other.account_id in mine:
                continue
            if len(self.adj[other.account_id]) >= cfg.max_active_pairs_per_person:
                continue
            d = _dist(seed, other)
            if not check_pair(seed, other, d, self.pop.today).ok:
                continue
            options.append(
                PartnerOption(
                    facts=other,
                    distance_km=d,
                    active_pairs=len(self.adj[other.account_id]),
                    exposure=self.exposure[other.account_id],
                    is_new=other.account_id in self.is_new,
                )
            )
        self.rows_examined += examined
        self.cursor[seed.account_id] = (pos + examined) % n if n else 0
        if not options:
            self.seeds_empty += 1
            return
        room = cfg.max_active_pairs_per_person - len(mine)
        for choice in choose_partners(seed, options, cfg, self.salt)[:room]:
            other_id = choice.option.facts.account_id
            if other_id == seed.account_id:
                self.self_pairs += 1
                continue
            low, high = sorted((seed.account_id, other_id), key=lambda u: u.int)
            if (low, high) in self.pairs:
                self.duplicate_attempts += 1
                continue
            if len(self.adj[other_id]) >= cfg.max_active_pairs_per_person:
                continue
            self.pairs[(low, high)] = _Pair(
                low, high, choice.score.total, choice.bucket.value, len(self.pairs)
            )
            mine.add(other_id)
            self.adj[other_id].add(seed.account_id)

    def generation_round(self, round_no: int) -> None:
        for seed in self._seed_order(round_no):
            self._seed_one(seed, round_no)

    # --- assignment ---------------------------------------------------------------------
    def assignment_round(self) -> None:
        cfg = self.config
        cupids = self.pop.cupids
        index = sorted(self.pairs.values(), key=lambda p: (p.assigned, -p.score))
        for n_req, cupid in enumerate(cupids):
            if self.rng.random() >= self.params.cupid_request_rate:
                continue
            if n_req % self.params.resort_every == 0:
                index = sorted(self.pairs.values(), key=lambda p: (p.assigned, -p.score))
            self._request(cupid, index, cfg)

    def _request(self, cupid: UUID, index: list[_Pair], cfg: EngineConfig) -> None:
        self.requests += 1
        mine = self.cupid_pairs.setdefault(cupid, set())
        window: list[_Pair] = []
        for p in index:
            if len(window) >= cfg.selection_window:
                break
            if cupid in (p.low, p.high) or p.index in mine:
                continue
            if p.assigned >= cfg.max_assignments_per_pair:
                continue
            window.append(p)
        by_uuid: dict[UUID, _Pair] = {UUID(int=p.index + 1): p for p in window}
        cands = [
            PairCandidate(
                pair_id=uid,
                account_low=p.low,
                account_high=p.high,
                score=p.score,
                assigned_count=p.assigned,
                member_exposures=(self.exposure[p.low], self.exposure[p.high]),
                member_is_new=(p.low in self.is_new, p.high in self.is_new),
            )
            for uid, p in by_uuid.items()
        ]
        picked: list[_Pair] = []
        used: set[UUID] = set()
        ranked = (
            self._rank_max_member(cands, cfg, cupid)
            if self.params.rank_variant == "max_member"
            else rank_for_cupid(cands, cfg, cupid, self.salt)
        )
        for c in ranked:
            if len(picked) >= cfg.max_open_per_cupid:
                break
            if not (
                exposure_ok(c.member_exposures[0], cfg) and exposure_ok(c.member_exposures[1], cfg)
            ):
                continue
            if c.account_low in used or c.account_high in used:
                continue
            used.update((c.account_low, c.account_high))
            picked.append(by_uuid[c.pair_id])
        if not picked:
            self.exhausted += 1
            return
        for p in picked:
            self.issued += 1
            if self.rng.random() >= self.params.view_fraction:
                continue  # expired unseen: the slot is returned, nothing is counted
            if p.index in mine:
                self.duplicate_attempts += 1
                continue
            mine.add(p.index)
            p.assigned += 1
            self.exposure[p.low] += 1
            self.exposure[p.high] += 1
            self.viewed += 1
            self.distinct_pairs_viewed.add(p.index)
            self.cupid_persons.setdefault(cupid, set()).update((p.low, p.high))

    def _rank_max_member(
        self, cands: list[PairCandidate], cfg: EngineConfig, cupid: UUID
    ) -> list[PairCandidate]:
        """EXPERIMENT (not the domain function): like `rank_for_cupid` but, inside the
        «below target» group, orders by the MOST exposed member so that an under-exposed person
        does not drag an already popular partner along."""

        def key(c: PairCandidate) -> tuple[int, int, int, int, int, int]:
            group = 0 if any(below_target(e, cfg) for e in c.member_exposures) else 1
            return (
                group,
                max(c.member_exposures) if group == 0 else 0,
                0 if any(c.member_is_new) else 1,
                c.assigned_count,
                -c.score,
                stable_hash(self.salt, cupid, c.pair_id),
            )

        return sorted((c for c in cands if cupid not in (c.account_low, c.account_high)), key=key)

    # --- run + metrics ------------------------------------------------------------------
    def run(self, compat: tuple[int, dict[UUID, int]] | None) -> Row:
        start = time.process_time()
        for r in range(self.params.rounds):
            self.generation_round(r)
            self.assignment_round()
        self.cpu = time.process_time() - start
        return self.metrics(compat)

    def violations(self) -> int:
        bad = 0
        for low, high in self.pairs:
            a, b = self.by_id[low], self.by_id[high]
            if not check_pair(a, b, _dist(a, b), self.pop.today).ok:
                bad += 1
        return bad

    def metrics(self, compat: tuple[int, dict[UUID, int]] | None) -> Row:
        ids = [c.account_id for c in self.pop.candidates]
        n = len(ids)
        scores = [float(p.score) for p in self.pairs.values()]
        exp = [self.exposure[i] for i in ids]
        active = [len(self.adj[i]) for i in ids]
        fl = [float(x) for x in exp]
        new_ids = [i for i in ids if i in self.pop.new_ids]
        row: Row = {
            "candidatos": n,
            "cupidos": len(self.pop.cupids),
            "eligible_pairs": compat[0] if compat else None,
            "pairs": len(self.pairs),
            "aff_p10": percentile(scores, 10),
            "aff_p50": percentile(scores, 50),
            "aff_p90": percentile(scores, 90),
            "exp_min": min(exp) if exp else 0,
            "exp_p10": percentile(fl, 10),
            "exp_p50": percentile(fl, 50),
            "exp_p90": percentile(fl, 90),
            "exp_max": max(exp) if exp else 0,
            "gini": gini(exp),
            "top10_share": top_share(exp),
            "with_pair_pct": 100.0 * sum(1 for a in active if a >= 1) / n if n else 0.0,
            "viewed_pct": 100.0 * sum(1 for e in exp if e >= 1) / n if n else 0.0,
            "assignments": self.viewed,
            "issued": self.issued,
            "exhausted_requests": self.exhausted,
            "requests": self.requests,
            "variety_pairs": len(self.distinct_pairs_viewed) / self.viewed if self.viewed else 0.0,
            "variety_persons": (
                median(
                    len(s) / (2 * len(self.cupid_pairs[c])) for c, s in self.cupid_persons.items()
                )
                if self.cupid_persons
                else 0.0
            ),
            "duplicates": self.duplicate_attempts,
            "self_pairs": self.self_pairs,
            "violations": self.violations(),
            "rows_examined": self.rows_examined,
            "rows_per_seed": self.rows_examined / self.seeds_run if self.seeds_run else 0.0,
            "seeds_empty_pct": 100.0 * self.seeds_empty / self.seeds_run if self.seeds_run else 0.0,
            "cpu_s": self.cpu,
        }
        if compat:
            counts = compat[1]
            with_compat = [i for i in ids if counts[i] > 0]
            row["no_compat"] = sum(1 for i in ids if counts[i] == 0)
            row["few_alt"] = sum(1 for i in ids if counts[i] < 3)
            row["viewed_of_compat_pct"] = (
                100.0 * sum(1 for i in with_compat if self.exposure[i] >= 1) / len(with_compat)
                if with_compat
                else 0.0
            )
            new_c = [i for i in new_ids if counts[i] > 0]
            row["new_viewed_pct"] = (
                100.0 * sum(1 for i in new_c if self.exposure[i] >= 1) / len(new_c)
                if new_c
                else None
            )
        else:
            row["no_compat"] = row["few_alt"] = row["viewed_of_compat_pct"] = None
            new_a = [i for i in new_ids if self.adj[i]]
            row["new_viewed_pct"] = (
                100.0 * sum(1 for i in new_a if self.exposure[i] >= 1) / len(new_a)
                if new_a
                else None
            )
        return row


# --- scenarios ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    description: str
    candidates: int
    cupid_only: int  # extra Cupid-only people
    city_mode: CityMode = "realistic"
    pref_mode: PrefMode = "mixed"
    both_share: float = 0.15  # share of candidates that are also Cupids


def build_population(sc: Scenario, seed: int) -> Population:
    total = sc.candidates + sc.cupid_only
    both = sc.both_share * sc.candidates / total if total else 0.0
    cfg = PopulationConfig(
        n_people=total,
        share_cupid_only=sc.cupid_only / total if total else 0.0,
        share_both=both,
        city_mode=sc.city_mode,
        pref_mode=sc.pref_mode,
    )
    return generate_population(cfg, seed, TODAY)


SCENARIOS: dict[str, Scenario] = {
    s.name: s
    for s in (
        Scenario("n10", "10 candidatos, 3 Cupidos", 10, 3),
        Scenario("n30", "30 candidatos, 8 Cupidos", 30, 8),
        Scenario("n100", "100 candidatos, 25 Cupidos", 100, 25),
        Scenario("n1000", "1.000 candidatos, 250 Cupidos", 1000, 200),
        Scenario("n5000", "5.000 candidatos, 1.250 Cupidos", 5000, 1000),
        Scenario("muchos_cupidos", "30 candidatos, 300 Cupidos", 30, 296, both_share=0.15),
        Scenario("pocos_cupidos", "1.000 candidatos, 5 Cupidos", 1000, 5, both_share=0.0),
        Scenario("madrid_denso", "500 candidatos, 70 % en Madrid", 500, 100, "madrid_dense"),
        Scenario("repartido", "500 candidatos repartidos en 10 ciudades", 500, 100, "spread"),
        Scenario(
            "prefs_amplias", "500 candidatos, preferencias amplias", 500, 100, pref_mode="broad"
        ),
        Scenario(
            "prefs_restrictivas",
            "500 candidatos, preferencias restrictivas",
            500,
            100,
            "spread",
            "restrictive",
        ),
    )
}
SIZE_SCENARIOS = ("n10", "n30", "n100", "n1000", "n5000")
SPECIAL_SCENARIOS = (
    "muchos_cupidos",
    "pocos_cupidos",
    "madrid_denso",
    "repartido",
    "prefs_amplias",
    "prefs_restrictivas",
)


def run_scenario(
    sc: Scenario,
    strategies: tuple[Strategy, ...],
    seed: int,
    *,
    config: EngineConfig = DEFAULT_CONFIG,
    params: SimParams = SimParams(),
) -> dict[str, Row]:
    pop = build_population(sc, seed)
    compat = compatible_counts(pop) if len(pop.candidates) <= params.brute_force_limit else None
    return {s.name: Simulation(pop, config, s, params, seed).run(compat) for s in strategies}


# --- report ------------------------------------------------------------------------------
def _f(v: Number, nd: int = 1) -> str:
    if v is None:
        return "n/d"
    if isinstance(v, int):
        return str(v)
    return f"{v:.{nd}f}"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


COMPARE_COLS: tuple[tuple[str, str], ...] = (
    ("Estr.", ""),
    ("Elegibles", "eligible_pairs"),
    ("Parejas gen.", "pairs"),
    ("Afin. p10/50/90", "aff"),
    ("Expos. min/p10/p50/p90/max", "exp"),
    ("Gini", "gini"),
    ("Top10 %", "top10"),
    ("≥1 pareja %", "with_pair_pct"),
    ("Vistos ≥1 %", "viewed_pct"),
    ("Nuevos vistos %", "new_viewed_pct"),
    ("Sin compat.", "no_compat"),
    ("<3 alt.", "few_alt"),
    ("Parejas dist./asig.", "variety_pairs"),
    ("Pers. dist./Cupido", "variety_persons"),
    ("Dup/Auto/Viol", "dups"),
    ("Filas exam.", "rows_examined"),
    ("CPU s", "cpu_s"),
)


def _cell(row: Row, key: str) -> str:
    if key == "aff":
        return f"{row['aff_p10']:.0f}/{row['aff_p50']:.0f}/{row['aff_p90']:.0f}"
    if key == "exp":
        return (
            f"{row['exp_min']}/{_f(row['exp_p10'], 0)}/{_f(row['exp_p50'], 0)}/"
            f"{_f(row['exp_p90'], 0)}/{row['exp_max']}"
        )
    if key == "gini":
        return _f(row["gini"], 2)
    if key == "top10":
        return _f(100 * (row["top10_share"] or 0.0))
    if key == "variety_pairs":
        return _f(row["variety_pairs"], 2)
    if key == "variety_persons":
        return _f(row["variety_persons"], 2)
    if key == "dups":
        return f"{row['duplicates']}/{row['self_pairs']}/{row['violations']}"
    if key == "cpu_s":
        return _f(row["cpu_s"], 1)
    if key in ("eligible_pairs", "pairs", "no_compat", "few_alt", "rows_examined"):
        return _f(row[key])
    return _f(row[key])


def compare_table(results: dict[str, Row]) -> str:
    headers = [h for h, _ in COMPARE_COLS]
    rows = [[name] + [_cell(r, k) for _, k in COMPARE_COLS[1:]] for name, r in results.items()]
    return _table(headers, rows)


def sweep_table(label: str, results: dict[str, Row]) -> str:
    headers = [
        label,
        "Parejas",
        "Afin. p50",
        "Gini",
        "Top10 %",
        "Vistos ≥1 %",
        "Nuevos vistos %",
        "Pers. dist./Cupido",
        "Filas exam.",
        "Semillas vacías %",
        "CPU s",
    ]
    rows = [
        [
            k,
            _f(r["pairs"]),
            _f(r["aff_p50"], 0),
            _f(r["gini"], 2),
            _f(100 * (r["top10_share"] or 0.0)),
            _f(r["viewed_pct"]),
            _f(r["new_viewed_pct"]),
            _f(r["variety_persons"], 2),
            _f(r["rows_examined"]),
            _f(r["seeds_empty_pct"]),
            _f(r["cpu_s"], 1),
        ]
        for k, r in results.items()
    ]
    return _table(headers, rows)


def explore_sweep(seed: int, params: SimParams) -> dict[str, Row]:
    sc = SCENARIOS["n1000"]
    pop = build_population(sc, seed)
    compat = compatible_counts(pop)
    out: dict[str, Row] = {}
    for e in (0.0, 0.1, 0.25, 0.4):
        strat = Strategy(f"explore={e}", explore_mix(e), True)
        out[f"{e:.2f}"] = Simulation(pop, DEFAULT_CONFIG, strat, params, seed).run(compat)
    return out


def limits_sweep(seed: int, params: SimParams) -> dict[str, dict[str, Row]]:
    sc = SCENARIOS["n1000"]
    pop = build_population(sc, seed)
    compat = compatible_counts(pop)
    grid: dict[str, list[tuple[str, EngineConfig]]] = {
        "pairs_per_seed": [(str(v), replace(DEFAULT_CONFIG, pairs_per_seed=v)) for v in (3, 6, 12)],
        "max_active_pairs_per_person": [
            (str(v), replace(DEFAULT_CONFIG, max_active_pairs_per_person=v)) for v in (10, 30, 60)
        ],
        "scan_budget_rows": [
            (str(v), replace(DEFAULT_CONFIG, scan_budget_rows=v)) for v in (100, 400, 1000)
        ],
    }
    out: dict[str, dict[str, Row]] = {}
    for key, variants in grid.items():
        out[key] = {
            label: Simulation(pop, cfg, STRATEGY_C, params, seed).run(compat)
            for label, cfg in variants
        }
    return out


def cursor_sweep(seed: int, params: SimParams) -> dict[str, Row]:
    pop = build_population(SCENARIOS["n1000"], seed)
    compat = compatible_counts(pop)
    return {
        label: Simulation(
            pop, DEFAULT_CONFIG, STRATEGY_C, replace(params, random_start_cursor=flag), seed
        ).run(compat)
        for label, flag in (("cursor inicial aleatorio", True), ("cursor inicial = 0", False))
    }


def demand_sweep(seed: int, params: SimParams) -> dict[str, Row]:
    """Strategies A/B/C under scarce, medium and abundant Cupid demand (n1000)."""
    pop = build_population(SCENARIOS["n1000"], seed)
    compat = compatible_counts(pop)
    out: dict[str, Row] = {}
    for rate in (0.03, 0.1, 0.3):
        for strat in STRATEGIES:
            p = replace(params, cupid_request_rate=rate)
            out[f"{strat.name} @ {rate}"] = Simulation(pop, DEFAULT_CONFIG, strat, p, seed).run(
                compat
            )
    return out


def selection_experiments(seed: int, params: SimParams) -> dict[str, Row]:
    """Does the stored-pair selection spread exposure? (n1000, demand 0.03 and 0.1)."""
    pop = build_population(SCENARIOS["n1000"], seed)
    compat = compatible_counts(pop)
    out: dict[str, Row] = {}

    def win(n: int) -> EngineConfig:
        return replace(DEFAULT_CONFIG, selection_window=n)

    for rate in (0.03, 0.1):
        base = replace(params, cupid_request_rate=rate)
        mm = replace(base, rank_variant="max_member")
        variants: list[tuple[str, Strategy, EngineConfig, SimParams]] = [
            ("A (dominio, ventana 60)", STRATEGY_A, DEFAULT_CONFIG, base),
            ("C (dominio, ventana 60)", STRATEGY_C, DEFAULT_CONFIG, base),
            ("C ventana 120", STRATEGY_C, win(120), base),
            ("C ventana 200", STRATEGY_C, win(200), base),
            ("C ventana 300", STRATEGY_C, win(300), base),
            ("A ventana 200", STRATEGY_A, win(200), base),
            ("C rank max-miembro (ventana 60)", STRATEGY_C, DEFAULT_CONFIG, mm),
            ("C rank max-miembro + ventana 200", STRATEGY_C, win(200), mm),
        ]
        for label, strat, cfg, prm in variants:
            out[f"{label} @ {rate}"] = Simulation(pop, cfg, strat, prm, seed).run(compat)
    return out


def run_all(seed: int, only: str | None = None, params: SimParams = SimParams()) -> str:
    """Run the experiments and return the Markdown report body."""
    parts: list[str] = []
    names = [only] if only and only != "all" else list(SIZE_SCENARIOS + SPECIAL_SCENARIOS)
    for name in names:
        sc = SCENARIOS[name]
        print(f"[{name}] {sc.description}", file=sys.stderr)
        res = run_scenario(sc, STRATEGIES, seed, params=params)
        parts.append(f"### {name}: {sc.description}\n\n{compare_table(res)}\n")
    if only in (None, "all"):
        print("[sweeps]", file=sys.stderr)
        parts.append("## Barrido de exploración (n1000, estrategia C variando `explore`)\n")
        parts.append(sweep_table("explore", explore_sweep(seed, params)) + "\n")
        for key, variants in limits_sweep(seed, params).items():
            parts.append(f"## Barrido de límites: `{key}` (n1000, estrategia C)\n")
            parts.append(sweep_table(key, variants) + "\n")
        parts.append(
            "## Demanda de Cupidos (n1000; tasa = fracción de Cupidos que piden en cada ronda)\n"
        )
        parts.append(sweep_table("estrategia @ tasa", demand_sweep(seed, params)) + "\n")
        parts.append(
            "## Experimento de selección (n1000; NO es el dominio actual salvo filas «dominio»)\n"
        )
        parts.append(sweep_table("variante @ tasa", selection_experiments(seed, params)) + "\n")
        parts.append("## Cursor de escaneo (n1000, estrategia C)\n")
        parts.append(sweep_table("cursor", cursor_sweep(seed, params)) + "\n")
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Simulación en memoria del motor de emparejamiento")
    ap.add_argument("--scenario", default="all", help=f"all | {' | '.join(SCENARIOS)}")
    ap.add_argument("--seed", type=int, default=20261211)
    ap.add_argument("--rounds", type=int, default=SimParams().rounds)
    ap.add_argument("--out", type=Path, default=None, help="escribe el cuerpo Markdown aquí")
    args = ap.parse_args(argv)
    if args.scenario != "all" and args.scenario not in SCENARIOS:
        ap.error(f"escenario desconocido: {args.scenario}")
    params = replace(SimParams(), rounds=args.rounds)
    body = run_all(args.seed, args.scenario, params)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(body, encoding="utf-8")
        print(f"escrito {args.out}", file=sys.stderr)
    else:
        print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
