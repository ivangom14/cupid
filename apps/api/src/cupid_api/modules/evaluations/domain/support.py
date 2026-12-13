"""Community support rule (hybrid D: minimums + Wilson lower bound). Pure and deterministic.

Implemented by subagent B (contract §2). `apply_vote` (incremental) and `replay` (reconstruction)
MUST agree for any vote sequence: reconciliation relies on it.
"""

import math
from collections.abc import Sequence
from dataclasses import replace

from cupid_api.modules.evaluations.domain.model import (
    DECIDED_STATES,
    EMPTY_AGGREGATE,
    CycleAggregate,
    Decision,
    SupportCounts,
    SupportDecision,
    SupportState,
    VoteEvent,
)
from cupid_api.modules.evaluations.domain.policy import SupportPolicy

# Tolerance for comparing a float bound with a threshold (exact values such as 0.6 can land on
# either side by 1 ulp).
_EPS = 1e-12


def wilson_bounds(fits: int, n: int, z: float) -> tuple[float, float]:
    """Wilson score interval of `fits/n`; n = 0 => (0.0, 1.0)."""
    if n <= 0:
        return 0.0, 1.0
    p = fits / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = p + z2 / (2.0 * n)
    spread = z * math.sqrt(max(0.0, p * (1.0 - p) / n + z2 / (4.0 * n * n)))
    # Exact at the extremes and always bracketing p (guards against 1-ulp float noise).
    lower = 0.0 if fits <= 0 else min(p, max(0.0, (centre - spread) / denom))
    upper = 1.0 if fits >= n else max(p, min(1.0, (centre + spread) / denom))
    return lower, upper


def _state(fits: int, n: int, lower: float, upper: float, policy: SupportPolicy) -> SupportState:
    if n == 0:
        return SupportState.PENDING
    if (
        n >= policy.min_evaluations
        and fits >= policy.min_fits
        and lower >= policy.support_threshold - _EPS
    ):
        return SupportState.SUPPORTED
    if n >= policy.min_evaluations and upper < policy.support_threshold - _EPS:
        return SupportState.NOT_SUPPORTED
    if n >= policy.max_evaluations_per_cycle:
        return SupportState.INCONCLUSIVE
    return SupportState.COLLECTING


def decide(counts: SupportCounts, policy: SupportPolicy) -> SupportDecision:
    lower, upper = wilson_bounds(counts.fits, counts.n, policy.confidence_z)
    state = _state(counts.fits, counts.n, lower, upper, policy)
    return SupportDecision(state, round(1000 * lower), lower, upper)


def collecting_open(decision: SupportDecision, policy: SupportPolicy) -> bool:
    """Whether the pair still asks for evaluations (pending/collecting)."""
    return decision.state in (SupportState.PENDING, SupportState.COLLECTING)


def assignment_priority(
    counts: SupportCounts, decision: SupportDecision, policy: SupportPolicy
) -> int:
    """0..3 hint for the assignment ranking (contract §5.3). Never overrides constraints."""
    if counts.n == 0 or not collecting_open(decision, policy):
        return 0
    margin = policy.near_decision_margin
    if policy.min_evaluations - counts.n <= margin:
        return 2
    # Could `margin` more unanimous votes decide the pair (supported or not_supported)?
    for k in range(1, margin + 1):
        for extra_fits in (k, 0):
            hypothetical = SupportCounts(counts.fits + extra_fits, counts.no_fits + k - extra_fits)
            if decide(hypothetical, policy).state in (
                SupportState.SUPPORTED,
                SupportState.NOT_SUPPORTED,
            ):
                return 2
    return 1


def apply_vote(agg: CycleAggregate, vote: VoteEvent, policy: SupportPolicy) -> CycleAggregate:
    """Incremental update with one vote (invalid votes leave the aggregate unchanged)."""
    if not vote.valid:
        return agg
    counts = SupportCounts(
        agg.counts.fits + (vote.decision is Decision.FIT),
        agg.counts.no_fits + (vote.decision is Decision.NO_FIT),
    )
    decision = decide(counts, policy)
    supported_at = (
        (agg.supported_at if agg.state is SupportState.SUPPORTED else None) or vote.at
        if decision.state is SupportState.SUPPORTED
        else None
    )
    decided_at = (
        (agg.decided_at if agg.state in DECIDED_STATES else None) or vote.at
        if decision.state in DECIDED_STATES
        else None
    )
    return CycleAggregate(
        counts=counts,
        state=decision.state,
        confidence=decision.confidence,
        first_vote_at=vote.at if agg.first_vote_at is None else min(agg.first_vote_at, vote.at),
        last_vote_at=vote.at if agg.last_vote_at is None else max(agg.last_vote_at, vote.at),
        supported_at=supported_at,
        decided_at=decided_at,
    )


def replay(votes: Sequence[VoteEvent], policy: SupportPolicy) -> CycleAggregate:
    """Rebuild the aggregate from scratch (votes sorted by (at, id) inside)."""
    agg = replace(EMPTY_AGGREGATE)
    for vote in sorted(votes, key=lambda v: (v.at, v.id)):
        agg = apply_vote(agg, vote, policy)
    return agg
