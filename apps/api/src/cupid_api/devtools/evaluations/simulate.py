# ruff: noqa: S311, RUF001, E501  (S311: seeded PRNG for reproducible simulations, never for security)
"""In-memory, reproducible simulation of community evaluations (Phase 6C, development only).

What is REAL: the support rule (`decide` / `apply_vote` of the evaluations domain) and the
assignment order (`rank_for_cupid` + `DEFAULT_CONFIG` of matchmaking). What is SIMULATED:

* the community: `candidates` people and `cupids` evaluators (disjoint sets here); the pairs come
  from a SIMPLIFIED generation compatible with Phase 5 (every person gets up to `pairs_per_seed`
  random partners out of a random "compatible" subset of the others, cap 30 active pairs per
  person); no PostGIS, no preferences;
* an ARTIFICIAL latent affinity per pair (a hypothesis, not data about people): 30 % of the pairs
  are "good" (q ~ Beta(6, 2), mean 0.75) and 70 % "poor" (q ~ Beta(2, 6), mean 0.25). The engine
  never sees it; only the Cupids' votes depend on it. It is used to count false positives
  (poor pair supported) and false negatives (good pair not supported);
* Cupid behaviour: honest (votes fit with probability q), random (0.5), very positive (q+0.3),
  very negative (q-0.3), heterogeneous (personal bias ~ N(0, 0.2), 10 % random voters) and
  coordinated (a group that always votes fit on a set of targeted poor pairs);
* every assignment is voted immediately (no expiry); each Cupid sees a pair once (one vote per
  Cupid and pair); every round a participating Cupid receives up to 3 assignments. Votes are
  common random numbers: u(seed, cupid, pair) is fixed, so variants that share an assignment
  are comparable.

It is NOT evidence about real people nor a probability of romantic success.

    python -m cupid_api.devtools.evaluations.simulate [--quick] [--seed N] [--out FILE]
"""

import argparse
import math
import random
import sys
import time
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean, pstdev

from cupid_api.devtools.matchmaking.simulate import gini
from cupid_api.modules.evaluations.domain.model import (
    EMPTY_AGGREGATE,
    CycleAggregate,
    Decision,
    SupportCounts,
    SupportState,
    VoteEvent,
)
from cupid_api.modules.evaluations.domain.policy import PRESETS, SupportPolicy
from cupid_api.modules.evaluations.domain.support import apply_vote, assignment_priority, decide
from cupid_api.modules.matchmaking.domain.config import DEFAULT_CONFIG
from cupid_api.modules.matchmaking.domain.model import PairCandidate
from cupid_api.modules.matchmaking.domain.selection import rank_for_cupid, stable_hash

DEFAULT_SEED = 20261212
PER_ROUND = 3  # = max_open_per_cupid of the engine
WINDOW = 60  # pairs ranked per request (the engine uses 200; smaller here for speed)
GOOD_SHARE = 0.30
CUPID_OFFSET = 1 << 64
PAIR_OFFSET = 1 << 100
T0 = datetime(2026, 12, 12, tzinfo=UTC)

Metrics = dict[str, float]


# --- rules ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Rule:
    """A support rule: state from (fits, no_fits). `policy` is set for the real rule D."""

    key: str
    label: str
    state: Callable[[int, int], SupportState]
    max_n: int
    policy: SupportPolicy | None = None


def _beta_tail(fits: int, no_fits: int, thr: float) -> float:
    """P(p > thr) for p ~ Beta(2 + fits, 2 + no_fits) (integer parameters: exact binomial sum)."""
    a, b = 2 + fits, 2 + no_fits
    m = a + b - 1
    cdf = sum(math.comb(m, j) * thr**j * (1 - thr) ** (m - j) for j in range(a, m + 1))
    return 1.0 - cdf


def rule_a(min_n: int, thr: float, max_n: int) -> Rule:
    """A: minimum n and minimum proportion; decides as soon as n reaches the minimum."""

    def state(f: int, nf: int) -> SupportState:
        n = f + nf
        if n == 0:
            return SupportState.PENDING
        if n < min_n:
            return SupportState.COLLECTING
        return SupportState.SUPPORTED if f / n >= thr else SupportState.NOT_SUPPORTED

    return Rule("A", f"A · %≥{thr:g} con n≥{min_n}", state, max_n)


def rule_b(thr: float, z: float, max_n: int) -> Rule:
    """B: Wilson only (no minimum of evaluations nor of fits)."""
    pol = SupportPolicy("sim-b", 1, 1, thr, z, max_n, 2)
    return Rule(
        "B",
        f"B · Wilson z={z:g} ≥{thr:g}",
        lambda f, nf: decide(SupportCounts(f, nf), pol).state,
        max_n,
    )


def rule_c(min_n: int, thr: float, max_n: int, credibility: float = 0.84) -> Rule:
    """C: Beta-Binomial, prior Beta(2, 2); decides on P(p > thr) (only to compare)."""

    def state(f: int, nf: int) -> SupportState:
        n = f + nf
        if n == 0:
            return SupportState.PENDING
        if n >= min_n:
            tail = _beta_tail(f, nf, thr)
            if tail >= credibility:
                return SupportState.SUPPORTED
            if tail <= 1 - credibility:
                return SupportState.NOT_SUPPORTED
        return SupportState.INCONCLUSIVE if n >= max_n else SupportState.COLLECTING

    return Rule("C", f"C · Beta(2,2) P≥{credibility:g}", state, max_n)


def rule_d(policy: SupportPolicy, label: str | None = None) -> Rule:
    """D: the REAL hybrid rule of the domain (`decide`; the simulation also runs `apply_vote`)."""
    return Rule(
        "D",
        label or f"D · {policy.version}",
        lambda f, nf: decide(SupportCounts(f, nf), policy).state,
        policy.max_evaluations_per_cycle,
        policy,
    )


def policy_of(min_n: int, thr: float, z: float, max_n: int, version: str = "sim") -> SupportPolicy:
    """min_fits scales with the minimum (about 60 %); margin 2."""
    return SupportPolicy(version, min_n, max(2, round(0.6 * min_n)), thr, z, max_n, 2)


BASE = policy_of(5, 0.6, 1.28, 15, "base")


# --- world ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Community:
    name: str
    candidates: int
    cupids: int
    compat: float = 0.3  # share of the other candidates that are mutually compatible


COMMUNITIES = {
    c.name: c
    for c in (
        Community("10×3", 10, 3, 0.5),
        Community("30×10", 30, 10),
        Community("100×20", 100, 20),
        Community("100×100", 100, 100),
        Community("300×5 (muchos candidatos)", 300, 5, 0.1),
        Community("20×150 (muchos Cupidos)", 20, 150, 0.6),
    )
}

KINDS = ("honest", "random", "positive", "negative", "heterogeneous", "coordinated")
KIND_LABEL = {
    "honest": "calibrado",
    "random": "aleatorio",
    "positive": "muy positivo",
    "negative": "muy negativo",
    "heterogeneous": "heterogéneo",
    "coordinated": "coordinado (20 %)",
}


@dataclass(slots=True)
class World:
    community: Community
    seed: int
    pairs: list[tuple[int, int]]
    q: list[float]
    good: list[bool]
    score: list[int]
    bias: list[float]  # per Cupid (heterogeneous)
    random_voter: list[bool]  # per Cupid (heterogeneous)
    group: set[int] = field(default_factory=set)  # coordinated Cupids
    targets: set[int] = field(default_factory=set)  # targeted poor pairs


def build_world(c: Community, seed: int, per_seed: int = 6, cap: int = 30) -> World:
    rng = random.Random(f"world:{c.name}:{seed}")
    active = [0] * c.candidates
    seen: set[tuple[int, int]] = set()
    pairs: list[tuple[int, int]] = []
    order = list(range(c.candidates))
    rng.shuffle(order)
    pool_size = min(c.candidates - 1, max(per_seed, int(c.compat * (c.candidates - 1))))
    for s in order:
        others = [x for x in range(c.candidates) if x != s]
        picked = 0
        for p in rng.sample(others, pool_size):
            if picked >= per_seed or active[s] >= cap:
                break
            key = (min(s, p), max(s, p))
            if key in seen or active[p] >= cap:
                continue
            seen.add(key)
            pairs.append(key)
            active[s] += 1
            active[p] += 1
            picked += 1
    good = [rng.random() < GOOD_SHARE for _ in pairs]
    q = [rng.betavariate(6, 2) if g else rng.betavariate(2, 6) for g in good]
    score = [rng.randint(300, 700) for _ in pairs]  # engine affinity, independent of q
    bias = [rng.gauss(0.0, 0.2) for _ in range(c.cupids)]
    random_voter = [rng.random() < 0.10 for _ in range(c.cupids)]
    group = set(rng.sample(range(c.cupids), max(1, round(0.2 * c.cupids))))
    poor = [i for i, g in enumerate(good) if not g]
    targets = set(rng.sample(poor, min(len(poor), max(1, round(0.1 * len(pairs))))))
    return World(c, seed, pairs, q, good, score, bias, random_voter, group, targets)


def p_fit(w: World, kind: str, cupid: int, pair: int) -> float:
    q = w.q[pair]
    if kind == "random":
        return 0.5
    if kind == "positive":
        return min(1.0, q + 0.3)
    if kind == "negative":
        return max(0.0, q - 0.3)
    if kind == "heterogeneous":
        return 0.5 if w.random_voter[cupid] else min(1.0, max(0.0, q + w.bias[cupid]))
    if kind == "coordinated" and cupid in w.group and pair in w.targets:
        return 1.0
    return q


def uniform(seed: int, cupid: int, pair: int) -> float:
    return stable_hash("vote", seed, cupid, pair) / 2**64


# --- one run --------------------------------------------------------------------------------


@dataclass(slots=True)
class Outcome:
    world: World
    rule: Rule
    fits: list[int]
    no_fits: list[int]
    state: list[SupportState]
    first_decided_n: list[int | None]
    assignments: int
    votes: list[VoteEvent] = field(default_factory=list)


def simulate_once(
    w: World,
    rule: Rule,
    kind: str = "honest",
    participation: str = "regular",
    rounds: int = 60,
    early_stop: bool = True,
    use_priority: bool = False,
) -> Outcome:
    """Rounds of assignment (`rank_for_cupid`) + immediate vote + support rule."""
    c = w.community
    rng = random.Random(f"run:{c.name}:{w.seed}:{kind}:{participation}")
    n_pairs = len(w.pairs)
    fits = [0] * n_pairs
    no_fits = [0] * n_pairs
    state = [SupportState.PENDING] * n_pairs
    first_decided: list[int | None] = [None] * n_pairs
    aggs: list[CycleAggregate] = [EMPTY_AGGREGATE] * n_pairs
    exposure = [0] * c.candidates
    assigned = [0] * n_pairs
    open_pairs = set(range(n_pairs))
    voted: list[set[int]] = [set() for _ in range(c.cupids)]
    total = 0
    clock = 0
    p_active = 1.0 if participation == "regular" else 0.3
    cupid_ids = [uuid.UUID(int=CUPID_OFFSET + i) for i in range(c.cupids)]
    out = Outcome(w, rule, fits, no_fits, state, first_decided, 0)
    for _round in range(rounds):
        if not open_pairs:
            break
        order = list(range(c.cupids))
        rng.shuffle(order)
        for cu in order:
            if rng.random() >= p_active:
                continue
            avail = [p for p in open_pairs if p not in voted[cu]]
            if not avail:
                continue
            avail.sort(key=lambda p: (assigned[p], -w.score[p], p))
            cands = [
                PairCandidate(
                    uuid.UUID(int=PAIR_OFFSET + p),
                    uuid.UUID(int=w.pairs[p][0]),
                    uuid.UUID(int=w.pairs[p][1]),
                    w.score[p],
                    assigned[p],
                    (exposure[w.pairs[p][0]], exposure[w.pairs[p][1]]),
                    (False, False),
                )
                for p in avail[:WINDOW]
            ]
            ranked = rank_for_cupid(cands, DEFAULT_CONFIG, cupid_ids[cu], f"sim{w.seed}")
            if use_priority and rule.policy is not None:
                pol = rule.policy

                def prio(cand: PairCandidate, pol: SupportPolicy = pol) -> int:
                    k = cand.pair_id.int - PAIR_OFFSET
                    cnt = SupportCounts(fits[k], no_fits[k])
                    return assignment_priority(cnt, decide(cnt, pol), pol)

                ranked.sort(key=lambda cand: -prio(cand))  # stable: rank order breaks ties
            given = 0
            for cand in ranked:
                if given >= PER_ROUND:
                    break
                p = cand.pair_id.int - PAIR_OFFSET
                if p not in open_pairs or assigned[p] >= rule.max_n:
                    continue
                given += 1
                assigned[p] += 1
                a, b = w.pairs[p]
                exposure[a] += 1
                exposure[b] += 1
                voted[cu].add(p)
                total += 1
                clock += 1
                fit = uniform(w.seed, cu, p) < p_fit(w, kind, cu, p)
                if fit:
                    fits[p] += 1
                else:
                    no_fits[p] += 1
                st = rule.state(fits[p], no_fits[p])
                if rule.policy is not None:
                    ev = VoteEvent(
                        uuid.UUID(int=clock),
                        T0 + timedelta(seconds=clock),
                        Decision.FIT if fit else Decision.NO_FIT,
                    )
                    aggs[p] = apply_vote(aggs[p], ev, rule.policy)
                    if aggs[p].state is not st:  # incremental must equal the direct decision
                        raise RuntimeError("apply_vote disagrees with decide")
                state[p] = st
                n = fits[p] + no_fits[p]
                if first_decided[p] is None and st in (
                    SupportState.SUPPORTED,
                    SupportState.NOT_SUPPORTED,
                    SupportState.INCONCLUSIVE,
                ):
                    first_decided[p] = n
                stop = st in (
                    SupportState.SUPPORTED,
                    SupportState.NOT_SUPPORTED,
                    SupportState.INCONCLUSIVE,
                )
                if (early_stop and stop) or n >= rule.max_n:
                    open_pairs.discard(p)
    out.assignments = total
    return out


def _count(states: list[SupportState], s: SupportState) -> int:
    return sum(1 for x in states if x is s)


def ratio(a: float, b: float) -> float:
    return a / b if b else 0.0


def metrics_of(o: Outcome) -> Metrics:
    w = o.world
    n_pairs = len(w.pairs)
    st = o.state
    n_of = [f + nf for f, nf in zip(o.fits, o.no_fits, strict=True)]
    good_idx = [i for i in range(n_pairs) if w.good[i]]
    poor_idx = [i for i in range(n_pairs) if not w.good[i]]
    sup = [i for i in range(n_pairs) if st[i] is SupportState.SUPPORTED]
    decided_n = [d for d in o.first_decided_n if d is not None]
    per_cand: dict[int, int] = defaultdict(int)
    for i, (a, b) in enumerate(w.pairs):
        per_cand[a] += n_of[i]
        per_cand[b] += n_of[i]
    cand_counts = [per_cand[i] for i in range(w.community.candidates)]
    targeted = [i for i in w.targets]
    return {
        "pairs": float(n_pairs),
        "evaluated": float(sum(1 for x in n_of if x > 0)),
        "supported": float(len(sup)),
        "not_supported": float(_count(st, SupportState.NOT_SUPPORTED)),
        "inconclusive": float(_count(st, SupportState.INCONCLUSIVE)),
        "collecting": float(_count(st, SupportState.COLLECTING)),
        "pending": float(_count(st, SupportState.PENDING)),
        "assignments": float(o.assignments),
        "to_decide": mean(decided_n) if decided_n else 0.0,
        "fpr": ratio(sum(1 for i in sup if not w.good[i]), len(poor_idx)),
        "fnr": ratio(
            sum(1 for i in good_idx if st[i] is SupportState.NOT_SUPPORTED), len(good_idx)
        ),
        "tpr": ratio(sum(1 for i in sup if w.good[i]), len(good_idx)),
        "precision": ratio(sum(1 for i in sup if w.good[i]), len(sup)),
        "target_supported": ratio(
            sum(1 for i in targeted if st[i] is SupportState.SUPPORTED), len(targeted)
        ),
        "overestimate": (
            mean(o.fits[i] / n_of[i] - w.q[i] for i in sup if n_of[i]) if sup else 0.0
        ),
        "gini_pairs": gini(n_of),
        "gini_cands": gini(cand_counts),
    }


def run_many(
    community: Community,
    rule: Rule,
    seeds: list[int],
    kind: str = "honest",
    participation: str = "regular",
    rounds: int = 60,
    early_stop: bool = True,
    use_priority: bool = False,
) -> dict[str, tuple[float, float]]:
    """Mean and population standard deviation of every metric across seeds."""
    rows = [
        metrics_of(
            simulate_once(
                build_world(community, s),
                rule,
                kind,
                participation,
                rounds,
                early_stop,
                use_priority,
            )
        )
        for s in seeds
    ]
    return {k: (mean(r[k] for r in rows), pstdev(r[k] for r in rows)) for k in rows[0]}


# --- configurations -------------------------------------------------------------------------

CONFIGS: dict[str, SupportPolicy] = {
    "permisiva": policy_of(3, 0.6, 1.0, 10, "perm"),  # = preset small-community
    "ágil": policy_of(5, 0.6, 1.0, 15, "agil"),
    "recomendada": BASE,  # = preset default
    "estricta": policy_of(10, 0.7, 1.28, 20, "estr"),
}


# --- formatting -----------------------------------------------------------------------------


def _f(v: float, nd: int = 1) -> str:
    return f"{v:.{nd}f}"


def _ms(m: tuple[float, float], nd: int = 1) -> str:
    return f"{m[0]:.{nd}f}±{m[1]:.{nd}f}"


def _pct(m: tuple[float, float]) -> str:
    return f"{100 * m[0]:.1f}±{100 * m[1]:.1f}"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


HEAD = [
    "Config.",
    "Parejas",
    "Evaluadas",
    "Resp.",
    "No resp.",
    "Inconcl.",
    "En curso",
    "Pend.",
    "Asig. hasta decidir",
    "FP %",
    "FN %",
    "Prec. %",
    "Gini parejas",
    "Gini cand.",
]


def result_row(label: str, m: dict[str, tuple[float, float]]) -> list[str]:
    return [
        label,
        _f(m["pairs"][0], 0),
        _ms(m["evaluated"], 0),
        _ms(m["supported"]),
        _ms(m["not_supported"]),
        _ms(m["inconclusive"]),
        _ms(m["collecting"]),
        _ms(m["pending"]),
        _ms(m["to_decide"]),
        _pct(m["fpr"]),
        _pct(m["fnr"]),
        _pct(m["precision"]),
        _f(m["gini_pairs"][0], 2),
        _f(m["gini_cands"][0], 2),
    ]


def scenario_table(policies: dict[str, SupportPolicy]) -> str:
    """The statement's scenarios (fits/no_fits): state and Wilson bounds under each policy."""
    cases = [(5, 5), (4, 1), (3, 3), (1, 9), (15, 15)]
    heads = ["Fl./No enc."] + [f"{k} ({p.version})" for k, p in policies.items()]
    rows: list[list[str]] = []
    for f, nf in cases:
        row = [f"{f}/{nf} (n={f + nf})"]
        for p in policies.values():
            d = decide(SupportCounts(f, nf), p)
            row.append(f"{d.state.value} [{d.lower:.3f}, {d.upper:.3f}]")
        rows.append(row)
    return _table(heads, rows)


@dataclass(frozen=True, slots=True)
class Plan:
    seeds: int
    rounds: int
    communities: tuple[str, ...]
    sweep_communities: tuple[str, ...]
    max_communities: tuple[str, ...]  # where the cap per cycle can matter (many Cupids)


FULL = Plan(12, 60, tuple(COMMUNITIES), ("30×10", "100×20"), ("100×100", "20×150 (muchos Cupidos)"))
QUICK = Plan(2, 20, ("10×3", "30×10"), ("30×10",), ("30×10",))


def run_all(seed: int, quick: bool) -> str:
    plan = QUICK if quick else FULL
    seeds = [seed + i for i in range(plan.seeds)]
    t0 = time.perf_counter()
    out: list[str] = []
    add = out.append
    add(
        f"_Semilla base `{seed}`, {plan.seeds} semillas por celda (media±desviación), "
        f"{plan.rounds} rondas, {PER_ROUND} asignaciones por Cupido y ronda. "
        "FP/FN/Prec. se miden frente a la afinidad latente ARTIFICIAL._\n"
    )
    add(
        "### 1. Reglas A, B, C y D (mismos parámetros nominales: n mín. 5, umbral 0.6, z 1.28, máx. 15)\n"
    )
    for cn in plan.sweep_communities:
        com = COMMUNITIES[cn]
        rules = [
            rule_a(5, 0.6, 15),
            rule_b(0.6, 1.28, 15),
            rule_c(5, 0.6, 15, 0.9),
            rule_d(BASE, "D · híbrida recomendada"),
        ]
        add(f"**Comunidad {cn}**\n")
        rows = [result_row(r.label, run_many(com, r, seeds, rounds=plan.rounds)) for r in rules]
        add(_table(HEAD, rows) + "\n")
    add(
        "### 2. Barridos de la regla D (una variable cada vez desde la recomendada 5/3, 0.6, z=1.28, máx. 15)\n"
    )
    sweeps: list[tuple[str, list[tuple[str, SupportPolicy]]]] = [
        ("Mínimo de evaluaciones", [(f"min {m}", policy_of(m, 0.6, 1.28, 15)) for m in (3, 5, 10)]),
        ("Umbral", [(f"umbral {t:g}", policy_of(5, t, 1.28, 15)) for t in (0.6, 0.7, 0.8)]),
        ("z de Wilson", [(f"z {z:g}", policy_of(5, 0.6, z, 15)) for z in (1.0, 1.28, 1.64)]),
        ("Máximo por ciclo", [(f"máx. {m}", policy_of(5, 0.6, 1.28, m)) for m in (10, 15, 20)]),
    ]
    max_sweep = sweeps.pop()
    for cn in plan.sweep_communities:
        com = COMMUNITIES[cn]
        for title, items in sweeps:
            add(f"**{title} — {cn}**\n")
            rows = [
                result_row(lab, run_many(com, rule_d(p, lab), seeds, rounds=plan.rounds))
                for lab, p in items
            ]
            add(_table(HEAD, rows) + "\n")
    for cn in plan.max_communities:
        add(f"**{max_sweep[0]} — {cn}**\n")
        rows = [
            result_row(lab, run_many(COMMUNITIES[cn], rule_d(p, lab), seeds, rounds=plan.rounds))
            for lab, p in max_sweep[1]
        ]
        add(_table(HEAD, rows) + "\n")
    add(
        "### 3. Cuatro configuraciones comparadas por comunidad (Cupidos calibrados, participación regular)\n"
    )
    for cn in plan.communities:
        add(f"**{cn}**\n")
        rows = [
            result_row(k, run_many(COMMUNITIES[cn], rule_d(p, k), seeds, rounds=plan.rounds))
            for k, p in CONFIGS.items()
        ]
        add(_table(HEAD, rows) + "\n")
    add("### 4. Tipos de Cupido y participación (comunidad 30×10)\n")
    com = COMMUNITIES["30×10"]
    for k, p in CONFIGS.items():
        rows = []
        for kind in KINDS:
            rows.append(
                result_row(
                    KIND_LABEL[kind], run_many(com, rule_d(p, k), seeds, kind, rounds=plan.rounds)
                )
            )
        for part in ("occasional",):
            rows.append(
                result_row(
                    "participación ocasional (30 %)",
                    run_many(com, rule_d(p, k), seeds, "honest", part, rounds=plan.rounds),
                )
            )
        add(f"**{k}**\n")
        add(_table(["Tipo", *HEAD[1:]], rows) + "\n")
    add(
        "### 5. Efecto de un grupo coordinado (20 % de los Cupidos vota siempre «fit» sobre el 10 % de las parejas, todas malas)\n"
    )
    rows = []
    for cn in plan.sweep_communities:
        for k, p in CONFIGS.items():
            r = rule_d(p, k)
            base = run_many(COMMUNITIES[cn], r, seeds, "honest", rounds=plan.rounds)
            coord = run_many(COMMUNITIES[cn], r, seeds, "coordinated", rounds=plan.rounds)
            rows.append(
                [
                    cn,
                    k,
                    _pct(base["target_supported"]),
                    _pct(coord["target_supported"]),
                    _pct(base["fpr"]),
                    _pct(coord["fpr"]),
                ]
            )
    add(
        _table(
            [
                "Comunidad",
                "Config.",
                "Dianas respaldadas % (sin grupo)",
                "Dianas respaldadas % (con grupo)",
                "FP % (sin grupo)",
                "FP % (con grupo)",
            ],
            rows,
        )
        + "\n"
    )
    add("### 6. ¿Sesgo por parada temprana? (con parada vs sin parada hasta el máximo)\n")
    rows = []
    for cn in plan.sweep_communities:
        for k, p in CONFIGS.items():
            r = rule_d(p, k)
            es = run_many(COMMUNITIES[cn], r, seeds, rounds=plan.rounds, early_stop=True)
            ns = run_many(COMMUNITIES[cn], r, seeds, rounds=plan.rounds, early_stop=False)
            for lab, m in (("con parada", es), ("sin parada", ns)):
                rows.append(
                    [
                        cn,
                        k,
                        lab,
                        _ms(m["supported"]),
                        _ms(m["assignments"], 0),
                        _ms(m["to_decide"]),
                        _pct(m["fpr"]),
                        _pct(m["fnr"]),
                        _pct(m["precision"]),
                        _f(m["overestimate"][0], 3),
                    ]
                )
    add(
        _table(
            [
                "Comunidad",
                "Config.",
                "Variante",
                "Resp.",
                "Asignaciones totales",
                "Asig. hasta decidir",
                "FP %",
                "FN %",
                "Prec. %",
                "p̂ - q medio (respaldadas)",
            ],
            rows,
        )
        + "\n"
    )
    add("### 7. Prioridad de asignación (`assignment_priority`; recomendada, Cupidos calibrados)\n")
    rows = []
    for cn in plan.sweep_communities:
        for part in ("regular", "occasional"):
            for use in (False, True):
                m = run_many(
                    COMMUNITIES[cn], rule_d(BASE), seeds, "honest", part, plan.rounds, True, use
                )
                rows.append(
                    [
                        cn,
                        part,
                        "con prioridad" if use else "solo `rank_for_cupid`",
                        *result_row("", m)[2:],
                    ]
                )
    add(_table(["Comunidad", "Participación", "Orden", *HEAD[2:]], rows) + "\n")
    add("### 8. Escenarios del enunciado (Flechazos/No encajan) bajo cada configuración y preset\n")
    pol = {**CONFIGS, **{f"preset {n}": pr.support for n, pr in PRESETS.items()}}
    add(scenario_table(pol) + "\n")
    add(f"_CPU: {time.perf_counter() - t0:.0f} s._\n")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Simulación en memoria del respaldo comunitario")
    ap.add_argument("--quick", action="store_true", help="versión reducida (pruebas)")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--out", type=Path, default=None, help="escribe el cuerpo Markdown aquí")
    args = ap.parse_args(argv)
    body = run_all(args.seed, args.quick)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(body, encoding="utf-8")
        print(f"escrito {args.out}", file=sys.stderr)
    else:
        print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
