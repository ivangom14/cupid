"""Affinity `aff-1`: deterministic, explainable, integer 0-1000. It only PRIORITISES; never filters.

score = round(1000 * sum(w_c * v_c) / sum(w_c)) over the components known for BOTH people:
  interests / lifestyle / traits: v = min(1, shared / (min(len a, len b) + overlap_smoothing)),
      known only when both lists are non-empty (fewer optional fields are never penalised);
  proximity: v = max(0, 1 - distance / min(max_distance a, max_distance b)), always known.
No gender, age, names, photos, chat or attractiveness signals take part.
"""

from cupid_api.modules.matchmaking.domain.config import EngineConfig
from cupid_api.modules.matchmaking.domain.model import (
    AffinityScore,
    AffinitySignals,
    CandidateFacts,
)


def signals(a: CandidateFacts, b: CandidateFacts, distance_km: float) -> AffinitySignals:
    return AffinitySignals(
        shared_interests=a.interests & b.interests,
        shared_lifestyle=a.lifestyle & b.lifestyle,
        shared_traits=a.traits & b.traits,
        distance_km=distance_km,
        distance_limit_km=float(min(a.max_distance_km, b.max_distance_km)),
        interests_sizes=(len(a.interests), len(b.interests)),
        lifestyle_sizes=(len(a.lifestyle), len(b.lifestyle)),
        traits_sizes=(len(a.traits), len(b.traits)),
    )


def _overlap(shared: int, sizes: tuple[int, int], smoothing: float) -> float | None:
    if min(sizes) <= 0:
        return None  # unknown for at least one side
    return min(1.0, shared / (min(sizes) + smoothing))


def _proximity(distance_km: float, limit_km: float) -> float:
    if limit_km <= 0:
        return 1.0 if distance_km <= 0 else 0.0
    return max(0.0, min(1.0, 1.0 - distance_km / limit_km))


def score(sig: AffinitySignals, config: EngineConfig) -> AffinityScore:
    s = config.overlap_smoothing
    parts: list[tuple[str, float, float | None]] = [
        (
            "interests",
            config.weight_interests,
            _overlap(len(sig.shared_interests), sig.interests_sizes, s),
        ),
        (
            "lifestyle",
            config.weight_lifestyle,
            _overlap(len(sig.shared_lifestyle), sig.lifestyle_sizes, s),
        ),
        ("traits", config.weight_traits, _overlap(len(sig.shared_traits), sig.traits_sizes, s)),
        ("proximity", config.weight_proximity, _proximity(sig.distance_km, sig.distance_limit_km)),
    ]
    known = [(name, w, v) for name, w, v in parts if v is not None and w > 0]
    total_weight = sum(w for _, w, _ in known)
    components = {name: round(1000 * v) for name, _, v in known}
    if total_weight <= 0:
        return AffinityScore(0, components, config.affinity_formula_version)
    total = round(1000 * sum(w * v for _, w, v in known) / total_weight)
    return AffinityScore(max(0, min(1000, total)), components, config.affinity_formula_version)
