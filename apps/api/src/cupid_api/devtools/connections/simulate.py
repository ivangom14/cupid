# ruff: noqa: S311, E501  (S311: seeded PRNG for reproducible simulations, never security)
"""In-memory, reproducible simulation of the WHOLE recommendation cycle (Phase 7B, development only).

candidates -> pairs -> Cupids vote -> community support (REAL `sup-1` rule of the evaluations
domain: `apply_vote`) -> opportunities with caps and TTL (REAL `rec-1` numbers of the connections
policy; exposure balance as in `generation.plan_batch`) -> individual decisions -> mutual
acceptance -> matches -> attribution to the Cupids that voted `fit` on the pair.

Everything else is a HYPOTHESIS, not data about people and not a forecast:

* the pair quality `q` is an artificial latent value (30 % "good" ~ Beta(6, 2), 70 % "poor" ~
  Beta(2, 6)); a Cupid votes `fit` with probability `q`; a person accepts a recommendation with
  probability `accept * (0.5 + q)` (clipped), declines with probability `decline`, and otherwise
  leaves it pending until it expires;
* app usage: "daily" people open «Para ti» with probability 0.5 per day, "weekly" 1/7, "sporadic"
  1/21; each visit decides at most `page_size` pending recommendations (best support first);
* Cupids evaluate `votes_per_week` pairs each, least-evaluated pairs first;
* generation runs every day (the real loop runs every minute, so this is conservative);
* pairs: every person is offered `pairs_per_person` partners among random "compatible" others
  (no PostGIS, no preferences), at most 30 active pairs per person.

Metrics keep their denominators apart (pairs, opportunities, participations, people) as the funnel
of contract 07 §7 does. Run: `python -m cupid_api.devtools.connections.simulate [--quick] [--seed N] [--out FILE]`.
"""

import argparse
import math
import random
import sys
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean, median

from cupid_api.devtools.matchmaking.simulate import gini
from cupid_api.modules.connections.domain.policy import RecommendationPolicy
from cupid_api.modules.evaluations.domain.model import (
    EMPTY_AGGREGATE,
    CycleAggregate,
    Decision,
    SupportState,
    VoteEvent,
)
from cupid_api.modules.evaluations.domain.policy import PRESETS as SUPPORT_PRESETS
from cupid_api.modules.evaluations.domain.policy import SupportPolicy
from cupid_api.modules.evaluations.domain.support import apply_vote

DEFAULT_SEED = 20261219
BASE_DAY = datetime(2026, 1, 1, tzinfo=UTC)
MAX_PAIRS_PER_PERSON = 30
OPEN_STATES = (SupportState.PENDING, SupportState.COLLECTING)


@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    people: int = 300
    cupids: int = 60
    compat: float = 0.30  # probability that two random people are compatible
    pairs_per_person: int = 6
    votes_per_week: int = 30  # evaluations per Cupid and week
    days: int = 84
    support: SupportPolicy = field(default_factory=lambda: SUPPORT_PRESETS["default"].support)
    rec: RecommendationPolicy = field(default_factory=RecommendationPolicy)
    mix: tuple[float, float, float] = (0.25, 0.45, 0.30)  # daily / weekly / sporadic
    accept: float = 0.35
    decline: float = 0.40


def with_rec(s: Scenario, **changes: object) -> Scenario:
    return replace(s, rec=replace(s.rec, **changes))  # type: ignore[arg-type]


BASE = Scenario("base")
# Many Cupids and many compatible partners: enough supported pairs for the caps to matter.
DENSE = replace(BASE, people=200, cupids=150, pairs_per_person=15, compat=0.5, votes_per_week=40)
VISIT_P = (0.5, 1 / 7, 1 / 21)


def scenarios(quick: bool = False) -> list[Scenario]:
    if quick:
        small = replace(BASE, people=60, cupids=20, days=42)
        return [replace(small, name="base"), replace(small, name="few_cupids", cupids=5)]
    small_support = SUPPORT_PRESETS["small-community"].support
    return [
        BASE,
        replace(BASE, name="few_cupids (15)", cupids=15),
        replace(
            BASE,
            name="few_cupids (15) + small-community",
            cupids=15,
            support=small_support,
            rec=replace(BASE.rec, version="rec-1-small", ttl_days=21),
        ),
        replace(BASE, name="few_candidates (30)", people=30),
        replace(BASE, name="restrictive prefs (compat 5 %)", compat=0.05),
        replace(BASE, name="weekly users only", mix=(0.0, 1.0, 0.0)),
        replace(BASE, name="sporadic-heavy users", mix=(0.05, 0.25, 0.70)),
        with_rec(
            replace(DENSE, name="dense, caps 5/10"),
            max_pending_per_person=5,
            max_open_per_person=10,
        ),
        with_rec(replace(DENSE, name="dense, caps 10/20 (default)")),
        with_rec(
            replace(DENSE, name="dense, caps 20/40"),
            max_pending_per_person=20,
            max_open_per_person=40,
        ),
        with_rec(replace(BASE, name="TTL 7 d"), ttl_days=7),
        with_rec(replace(BASE, name="TTL 14 d (default)"), ttl_days=14),
        with_rec(replace(BASE, name="TTL 30 d"), ttl_days=30),
        replace(BASE, name="low acceptance (15 %)", accept=0.15),
        replace(BASE, name="high acceptance (60 %)", accept=0.60),
    ]


# ----------------------------------------------------------------------------- world
@dataclass
class Pair:
    a: int
    b: int
    q: float
    votes: list[tuple[int, bool]] = field(default_factory=list)  # (cupid, fit)
    agg: CycleAggregate = EMPTY_AGGREGATE
    supported_day: int | None = None
    opp: "Opp | None" = None

    @property
    def open_for_votes(self) -> bool:
        return self.agg.state in OPEN_STATES


@dataclass
class Opp:
    pair: Pair
    created: int
    expires: int
    state: dict[int, str]  # person -> pending | interested | declined
    status: str = "open"  # open | matched | closed
    close_reason: str | None = None
    ended: int | None = None


def build_pairs(sc: Scenario, rng: random.Random) -> list[Pair]:
    n = sc.people
    degree = [0] * n
    seen: set[tuple[int, int]] = set()
    pairs: list[Pair] = []
    tries = min(n - 1, math.ceil(sc.pairs_per_person / max(sc.compat, 1e-9)))
    order = list(range(n))
    rng.shuffle(order)
    for i in order:
        others = (
            rng.sample([j for j in range(n) if j != i], tries)
            if tries < n - 1
            else [j for j in range(n) if j != i]
        )
        got = 0
        for j in others:
            if got >= sc.pairs_per_person or degree[i] >= MAX_PAIRS_PER_PERSON:
                break
            key = (min(i, j), max(i, j))
            if key in seen or degree[j] >= MAX_PAIRS_PER_PERSON or rng.random() > sc.compat:
                continue
            seen.add(key)
            good = rng.random() < 0.30
            q = rng.betavariate(6, 2) if good else rng.betavariate(2, 6)
            pairs.append(Pair(key[0], key[1], q))
            degree[i] += 1
            degree[j] += 1
            got += 1
    return pairs


# ----------------------------------------------------------------------------- run
@dataclass
class Run:
    sc: Scenario
    pairs: list[Pair]
    opps: list[Opp]
    visits_class: list[int]
    cupid_connections: dict[int, int]
    deferred_days: int
    peak_open: list[int]
    recs_received: list[int]
    unanswered_at_close: int
    decisions: dict[str, int]


def simulate_once(sc: Scenario, seed: int) -> Run:
    rng = random.Random(seed)
    pairs = build_pairs(sc, rng)
    n = sc.people
    cls = rng.choices(range(3), weights=sc.mix, k=n)
    pol = sc.rec
    open_n = [0] * n
    pending_n = [0] * n
    peak = [0] * n
    received = [0] * n
    voted: list[set[int]] = [set() for _ in range(sc.cupids)]
    assigned = [0] * len(pairs)
    open_pairs = [i for i in range(len(pairs))]
    credit = [0.0] * sc.cupids
    backlog: list[int] = []  # supported pairs without an opportunity (retried every day)
    opps: list[Opp] = []
    live: list[Opp] = []
    connections: dict[int, int] = defaultdict(int)
    deferred_days = 0
    unanswered = 0
    decisions = {"interested": 0, "declined": 0}
    vote_seq = 0
    by_person_opps: dict[int, list[Opp]] = defaultdict(list)

    def close(o: Opp, day: int, reason: str, status: str = "closed") -> None:
        nonlocal unanswered
        o.status, o.ended = status, day
        o.close_reason = reason if status == "closed" else None
        for p, st in o.state.items():
            open_n[p] -= 1
            if st == "pending":
                pending_n[p] -= 1
                if status == "closed":
                    unanswered += 1

    for day in range(sc.days):
        now = BASE_DAY + timedelta(days=day)
        # 1. Cupids evaluate (real support rule).
        if sc.cupids and open_pairs:
            for c in range(sc.cupids):
                credit[c] += sc.votes_per_week / 7
                while credit[c] >= 1 and open_pairs:
                    credit[c] -= 1
                    sample = rng.sample(open_pairs, min(20, len(open_pairs)))
                    options = [i for i in sample if c not in {v[0] for v in pairs[i].votes}]
                    if not options:
                        break
                    i = min(options, key=lambda x: (assigned[x], rng.random()))
                    pair = pairs[i]
                    fit = rng.random() < pair.q
                    assigned[i] += 1
                    vote_seq += 1
                    pair.votes.append((c, fit))
                    pair.agg = apply_vote(
                        pair.agg,
                        VoteEvent(
                            uuid.UUID(int=vote_seq), now, Decision.FIT if fit else Decision.NO_FIT
                        ),
                        sc.support,
                    )
                    voted[c].add(i)
                    if not pair.open_for_votes:
                        open_pairs.remove(i)
                        if pair.agg.state is SupportState.SUPPORTED:
                            pair.supported_day = day
                            backlog.append(i)
        # 2. Generation: exposure balance, caps; deferred pairs stay in the backlog.
        backlog.sort(key=lambda i: max(open_n[pairs[i].a], open_n[pairs[i].b]))
        still: list[int] = []
        for i in backlog:
            p = pairs[i]
            if any(
                pending_n[x] >= pol.max_pending_per_person or open_n[x] >= pol.max_open_per_person
                for x in (p.a, p.b)
            ):
                still.append(i)
                deferred_days += 1
                continue
            o = Opp(p, day, day + pol.ttl_days, {p.a: "pending", p.b: "pending"})
            p.opp = o
            opps.append(o)
            live.append(o)
            for x in (p.a, p.b):
                open_n[x] += 1
                pending_n[x] += 1
                received[x] += 1
                peak[x] = max(peak[x], open_n[x])
                by_person_opps[x].append(o)
        backlog = still
        # 3. People visit «Para ti» and decide (best support first).
        for person in range(n):
            if rng.random() >= VISIT_P[cls[person]]:
                continue
            mine = [
                o
                for o in by_person_opps[person]
                if o.status == "open" and o.state[person] == "pending"
            ]
            mine.sort(key=lambda o: (-int(o.pair.agg.confidence // 100), o.expires))
            for o in mine[: pol.page_size]:
                r = rng.random()
                accept_p = min(0.95, sc.accept * (0.5 + o.pair.q))
                if r < accept_p:
                    o.state[person] = "interested"
                    decisions["interested"] += 1
                elif r < accept_p + sc.decline:
                    o.state[person] = "declined"
                    decisions["declined"] += 1
                else:
                    continue  # saw it, left it pending
                pending_n[person] -= 1
                if all(s == "interested" for s in o.state.values()):
                    close(o, day, "", status="matched")
                    for cupid, fit in o.pair.votes:
                        if fit:
                            connections[cupid] += 1
        # 4. Expiry (a decline in force is remembered as `declined`).
        for o in live:
            if o.status == "open" and o.expires <= day:
                declined = any(s == "declined" for s in o.state.values())
                close(o, day, "declined" if declined else "expired")
        live = [o for o in live if o.status == "open"]
    return Run(
        sc,
        pairs,
        opps,
        cls,
        dict(connections),
        deferred_days,
        peak,
        received,
        unanswered,
        decisions,
    )


# ----------------------------------------------------------------------------- metrics
def p90(values: list[int]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return float(ordered[min(len(ordered) - 1, math.ceil(0.9 * len(ordered)) - 1)])


def metrics_of(run: Run) -> dict[str, float]:
    sc = run.sc
    pairs, opps = run.pairs, run.opps
    matched = [o for o in opps if o.status == "matched"]
    closed = [o for o in opps if o.status == "closed"]
    supported = [p for p in pairs if p.agg.state is SupportState.SUPPORTED]
    matched_people = {x for o in matched for x in (o.pair.a, o.pair.b)}
    with_rec = sum(1 for c in run.recs_received if c > 0)
    participations = 2 * len(opps)
    interested = sum(1 for o in opps for s in o.state.values() if s == "interested")
    declined = sum(1 for o in opps for s in o.state.values() if s == "declined")
    pending_end = sum(
        1 for o in opps if o.status == "open" for s in o.state.values() if s == "pending"
    )
    lead = [o.created - (o.pair.supported_day or 0) for o in opps]
    to_match = [(o.ended or 0) - o.created for o in matched]
    cupids = sc.cupids
    contrib = [run.cupid_connections.get(c, 0) for c in range(cupids)]
    return {
        # pairs
        "pairs": len(pairs),
        "pairs_evaluated": sum(1 for p in pairs if p.votes),
        "pairs_supported": len(supported),
        "pairs_not_supported": sum(1 for p in pairs if p.agg.state is SupportState.NOT_SUPPORTED),
        "pairs_with_opportunity": len(opps),
        "pairs_with_match": len(matched),
        "supported_waiting_for_caps": len(supported) - len(opps),
        # opportunities
        "opp_open_end": sum(1 for o in opps if o.status == "open"),
        "opp_matched": len(matched),
        "opp_closed_expired": sum(1 for o in closed if o.close_reason == "expired"),
        "opp_closed_declined": sum(1 for o in closed if o.close_reason == "declined"),
        "opp_match_rate": len(matched) / len(opps) if opps else 0.0,
        # participations
        "part_total": participations,
        "part_interested": interested,
        "part_declined": declined,
        "part_unanswered_at_close": run.unanswered_at_close,
        "part_pending_open_end": pending_end,
        # people
        "people": sc.people,
        "people_with_recommendation": with_rec,
        "people_with_match": len(matched_people),
        "people_with_match_pct": 100 * len(matched_people) / sc.people,
        "matches_per_100_people": 100 * len(matched) / sc.people,
        # time
        "days_supported_to_opportunity_mean": mean(lead) if lead else 0.0,
        "days_opportunity_to_match_median": median(to_match) if to_match else 0.0,
        "deferred_pair_days": run.deferred_days,
        # distribution of recommendations received per person
        "recs_per_person_mean": mean(run.recs_received),
        "recs_per_person_p90": p90(run.recs_received),
        "recs_per_person_max": max(run.recs_received),
        "recs_per_person_gini": gini(run.recs_received),
        "open_peak_max": max(run.peak_open),
        "people_without_recs_pct": 100 * (1 - with_rec / sc.people),
        # attribution
        "cupids": cupids,
        "cupids_with_connection_pct": 100 * sum(1 for c in contrib if c > 0) / cupids
        if cupids
        else 0.0,
        "cupid_connections_gini": gini(contrib),
        "cupid_connections_max": max(contrib) if contrib else 0,
    }


def aggregate(sc: Scenario, seeds: list[int]) -> dict[str, float]:
    runs = [metrics_of(simulate_once(sc, s)) for s in seeds]
    return {k: mean(r[k] for r in runs) for k in runs[0]}


# ----------------------------------------------------------------------------- report
def _fmt(v: float, digits: int = 1) -> str:
    return f"{v:.{digits}f}".replace(".", ",")


def table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def run_all(seed: int, quick: bool = False) -> str:
    started = time.perf_counter()
    seeds = [seed + i for i in range(1 if quick else 3)]
    results = [(sc, aggregate(sc, seeds)) for sc in scenarios(quick)]
    out: list[str] = []
    add = out.append
    add(
        f"_Semilla base {seed}; {len(seeds)} semilla(s) por escenario (media); horizonte en días en cada tabla._\n"
    )
    add("### 1. Embudo de parejas, oportunidades y participaciones (unidades separadas)\n")
    add(
        table(
            [
                "Escenario",
                "Parejas",
                "Evaluadas",
                "Respaldadas",
                "Con oportunidad",
                "En espera (topes)",
                "Opp. matched",
                "Opp. caducadas",
                "Opp. declined",
                "Opp. abiertas",
            ],
            [
                [
                    sc.name,
                    _fmt(m["pairs"], 0),
                    _fmt(m["pairs_evaluated"], 0),
                    _fmt(m["pairs_supported"], 0),
                    _fmt(m["pairs_with_opportunity"], 0),
                    _fmt(m["supported_waiting_for_caps"], 0),
                    _fmt(m["opp_matched"], 0),
                    _fmt(m["opp_closed_expired"], 0),
                    _fmt(m["opp_closed_declined"], 0),
                    _fmt(m["opp_open_end"], 0),
                ]
                for sc, m in results
            ],
        )
        + "\n"
    )
    add("### 2. Participaciones y personas\n")
    add(
        table(
            [
                "Escenario",
                "Participaciones",
                "Interesadas",
                "Descartadas",
                "Sin respuesta al cerrar",
                "Personas con rec. %",
                "Personas con match %",
                "Matches / 100 personas",
                "Opp→match %",
            ],
            [
                [
                    sc.name,
                    _fmt(m["part_total"], 0),
                    _fmt(m["part_interested"], 0),
                    _fmt(m["part_declined"], 0),
                    _fmt(m["part_unanswered_at_close"], 0),
                    _fmt(100 - m["people_without_recs_pct"]),
                    _fmt(m["people_with_match_pct"]),
                    _fmt(m["matches_per_100_people"]),
                    _fmt(100 * m["opp_match_rate"]),
                ]
                for sc, m in results
            ],
        )
        + "\n"
    )
    add("### 3. Reparto de recomendaciones por persona y tiempos\n")
    add(
        table(
            [
                "Escenario",
                "Recs/persona media",
                "p90",
                "máx.",
                "Gini",
                "Pico abiertas (máx.)",
                "Días respaldo→opp. (media)",
                "Días opp.→match (mediana)",
                "Pares-día aplazados",
            ],
            [
                [
                    sc.name,
                    _fmt(m["recs_per_person_mean"], 2),
                    _fmt(m["recs_per_person_p90"], 0),
                    _fmt(m["recs_per_person_max"], 0),
                    _fmt(m["recs_per_person_gini"], 2),
                    _fmt(m["open_peak_max"], 0),
                    _fmt(m["days_supported_to_opportunity_mean"], 1),
                    _fmt(m["days_opportunity_to_match_median"], 1),
                    _fmt(m["deferred_pair_days"], 0),
                ]
                for sc, m in results
            ],
        )
        + "\n"
    )
    add("### 4. Atribución a Cupidos\n")
    add(
        table(
            [
                "Escenario",
                "Cupidos",
                "Cupidos con ≥ 1 conexión %",
                "Gini de conexiones por Cupido",
                "Máx. conexiones de un Cupido",
            ],
            [
                [
                    sc.name,
                    _fmt(m["cupids"], 0),
                    _fmt(m["cupids_with_connection_pct"]),
                    _fmt(m["cupid_connections_gini"], 2),
                    _fmt(m["cupid_connections_max"], 0),
                ]
                for sc, m in results
            ],
        )
        + "\n"
    )
    add(f"_CPU: {time.perf_counter() - started:.0f} s._\n")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Simulación en memoria del ciclo de recomendaciones")
    ap.add_argument("--quick", action="store_true", help="versión reducida (pruebas)")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--out", type=Path, default=None, help="escribe el cuerpo Markdown aquí")
    args = ap.parse_args(argv)
    body = run_all(args.seed, args.quick)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(body, encoding="utf-8")
        sys.stderr.write(f"escrito {args.out}\n")
    else:
        sys.stdout.write(body + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
