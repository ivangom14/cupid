"""Pure reputation computation (ADR 0025 §2-§4). No I/O: the infrastructure loads facts, this module
turns them into outcomes, applies the anti-abuse rules and returns the statistics. Deterministic
and replayable: the same facts always give the same result (that is what makes reprocessing,
retries and duplicated events harmless).
"""

import math
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from cupid_api.modules.reputation.domain.policy import ReputationPolicy
from cupid_api.modules.reputation.domain.vocabulary import AnomalyKind, Feedback, Outcome, Tier


@dataclass(frozen=True, slots=True)
class ContributionFact:
    """One positive contribution of the Cupid: a VALID `fit` vote referenced by
    `connection_evidence` (`attr-1`). Loaded through the `application` facades of connections
    and chat; never content."""

    opportunity_id: uuid.UUID
    member_low: uuid.UUID
    member_high: uuid.UUID
    status: str  # 'open' | 'matched' | 'closed'
    close_reason: str | None = None  # 'expired' | 'declined' | 'invalidated'
    nobody_decided: bool = False  # both participations still 'pending' when it closed
    resolved_at: datetime | None = None  # matched_at or closed_at
    match_id: uuid.UUID | None = None
    reciprocal: bool = False  # both members sent at least one message (a boolean, nothing else)
    feedback_low: Feedback | None = None
    feedback_high: Feedback | None = None

    @property
    def members(self) -> tuple[uuid.UUID, uuid.UUID]:
        return (self.member_low, self.member_high)


@dataclass(frozen=True, slots=True)
class AbuseContext:
    """Facts about the Cupid's own relationships, for the anti-abuse rules."""

    # People the Cupid has (or had) a match with: recommending them is not independent.
    contacts: frozenset[uuid.UUID] = frozenset()
    # Recommended people who, as Cupids, hold a counted success on a match of THIS Cupid.
    crediting_back: frozenset[uuid.UUID] = frozenset()


@dataclass(frozen=True, slots=True)
class Anomaly:
    kind: AnomalyKind
    opportunity_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class ScoredContribution:
    fact: ContributionFact
    outcome: Outcome
    value: float  # 0..1 for SUCCESS/MISS; 0 otherwise (and not counted)


@dataclass(frozen=True, slots=True)
class ReputationStats:
    recommendations: int = 0  # positive contributions, any state (same notion as «Mi impacto»)
    resolved: int = 0  # counted SUCCESS + MISS
    connections: int = 0  # counted SUCCESS
    reciprocal: int = 0  # counted successes with a reciprocal conversation
    mutual_feedback: int = 0  # counted successes where BOTH members answered «Sí»
    success_sum: float = 0.0
    mean: float = 0.0
    score: float = 0.0  # conservative internal score (never shown)
    months: int = 0  # distinct UTC months of counted connections
    early_connections: int = 0  # successes among the first `early_window` counted resolved
    last_connection_at: datetime | None = None
    anomalies: tuple[Anomaly, ...] = field(default_factory=tuple)


def classify(fact: ContributionFact, policy: ReputationPolicy) -> ScoredContribution:
    """Outcome and value of one contribution, before the anti-abuse rules."""
    if fact.status == "matched":
        value = policy.success_base
        if fact.reciprocal:
            value += policy.conversation_bonus
        for answer in (fact.feedback_low, fact.feedback_high):
            if answer == Feedback.POSITIVE:
                value += policy.feedback_bonus_per_side
        return ScoredContribution(fact, Outcome.SUCCESS, min(1.0, value))
    if fact.status == "closed":
        # Pair invalidated (safety, consent, deletion) or nobody ever decided: no information
        # about the Cupid's judgement, so it neither helps nor hurts.
        if fact.close_reason == "invalidated" or fact.nobody_decided:
            return ScoredContribution(fact, Outcome.NEUTRAL, 0.0)
        return ScoredContribution(fact, Outcome.MISS, 0.0)
    return ScoredContribution(fact, Outcome.PENDING, 0.0)


def _order_key(c: ScoredContribution) -> tuple[float, str]:
    at = c.fact.resolved_at
    return (at.timestamp() if at is not None else math.inf, str(c.fact.opportunity_id))


def apply_abuse_rules(
    scored: Sequence[ScoredContribution], ctx: AbuseContext, policy: ReputationPolicy
) -> tuple[list[ScoredContribution], list[Anomaly]]:
    """Neutralise contributions that are not independent evidence of good judgement.

    * close_contact: the Cupid matched with one of the recommended people (resolved ones).
    * reciprocal_credit: a recommended person credits the Cupid back (successes).
    * person_concentration: more than `max_successes_per_person` successes around one person;
      the earliest ones are kept (deterministic), the rest are neutral.
    """
    out: list[ScoredContribution] = []
    anomalies: list[Anomaly] = []
    per_person: dict[uuid.UUID, int] = defaultdict(int)
    for c in sorted(scored, key=_order_key):
        if c.outcome in (Outcome.PENDING, Outcome.NEUTRAL):
            out.append(c)
            continue
        kind: AnomalyKind | None = None
        members = c.fact.members
        if any(m in ctx.contacts for m in members):
            kind = AnomalyKind.CLOSE_CONTACT
        elif c.outcome is Outcome.SUCCESS and any(m in ctx.crediting_back for m in members):
            kind = AnomalyKind.RECIPROCAL_CREDIT
        elif c.outcome is Outcome.SUCCESS and any(
            per_person[m] >= policy.max_successes_per_person for m in members
        ):
            kind = AnomalyKind.PERSON_CONCENTRATION
        if kind is not None:
            anomalies.append(Anomaly(kind, c.fact.opportunity_id))
            out.append(ScoredContribution(c.fact, Outcome.NEUTRAL, 0.0))
            continue
        if c.outcome is Outcome.SUCCESS:
            for m in members:
                per_person[m] += 1
        out.append(c)
    return out, anomalies


def conservative_score(
    successes: float, trials: int, policy: ReputationPolicy
) -> tuple[float, float]:
    """(posterior mean, lower bound) of Beta(prior_s + S, prior_m + n - S), bound in 0..1."""
    a = policy.prior_successes + successes
    b = policy.prior_misses + max(0.0, trials - successes)
    total = a + b
    mean = a / total
    sd = math.sqrt(a * b / (total * total * (total + 1)))
    return mean, min(1.0, max(0.0, mean - policy.z * sd))


def compute_stats(
    facts: Iterable[ContributionFact], ctx: AbuseContext, policy: ReputationPolicy
) -> ReputationStats:
    facts = list(facts)
    scored, anomalies = apply_abuse_rules([classify(f, policy) for f in facts], ctx, policy)
    counted = [c for c in scored if c.outcome in (Outcome.SUCCESS, Outcome.MISS)]
    successes = [c for c in counted if c.outcome is Outcome.SUCCESS]
    success_sum = sum(c.value for c in successes)
    mean, score = conservative_score(success_sum, len(counted), policy)
    months = {
        (c.fact.resolved_at.year, c.fact.resolved_at.month)
        for c in successes
        if c.fact.resolved_at is not None
    }
    early = sorted(counted, key=_order_key)[: policy.early_window]
    last = max((c.fact.resolved_at for c in successes if c.fact.resolved_at), default=None)
    return ReputationStats(
        recommendations=len(facts),
        resolved=len(counted),
        connections=len(successes),
        reciprocal=sum(1 for c in successes if c.fact.reciprocal),
        mutual_feedback=sum(
            1
            for c in successes
            if c.fact.feedback_low == Feedback.POSITIVE
            and c.fact.feedback_high == Feedback.POSITIVE
        ),
        success_sum=round(success_sum, 6),
        mean=round(mean, 6),
        score=round(score, 6),
        months=len(months),
        early_connections=sum(1 for c in early if c.outcome is Outcome.SUCCESS),
        last_connection_at=last,
        anomalies=tuple(anomalies),
    )


def tier_of(score: float, policy: ReputationPolicy) -> Tier:
    for threshold, tier in policy.tiers:
        if score >= threshold:
            return tier
    return Tier.BUILDING
