"""Reputation policy `rep-1` (ADR 0025). Pure and versioned: the ONE place for coefficients and
thresholds. Changing ANY value requires a new `version` (stored on every reputation row, ledger
entry and ranking run), exactly like the evaluation and recommendation policies.

Why these numbers (worked examples in ADR 0025 §3 and in `tests/reputation/domain`):

* Outcome value of a recommendation that ended in a match: `success_base` 0.60 for the mutual
  acceptance (the strongest verifiable signal: two people chose it), +0.25 if both members wrote
  in the chat (`conversation_bonus`; a fact about participation, never about content or volume),
  +0.075 per member that answered «Sí, tenía sentido» (`feedback_bonus_per_side`; the weakest and
  most manipulable signal, so the smallest weight). A miss is worth 0, never negative.
* Score = lower bound of a Beta posterior: `prior_successes`/`prior_misses` (1/4: prior mean 0.20,
  strength of 5 recommendations) shrink small samples; subtracting `z` standard deviations
  (1.28 ≈ the 10th percentile) keeps one lucky result from looking extraordinary and makes
  volume without results sink (200 recommendations with 20 matches score below 15 with 9).
* No time decay: inactivity never lowers anybody (decaying both sides only widens the uncertainty).
"""

from dataclasses import dataclass, field, replace

from cupid_api.modules.reputation.domain.vocabulary import LevelId, Tier

POLICY_VERSION = "rep-1"


@dataclass(frozen=True, slots=True)
class LevelRule:
    level: LevelId
    min_recommendations: int = 0
    min_connections: int = 0
    min_months: int = 0
    min_score: float = 0.0
    min_conversations: int = 0


DEFAULT_LEVELS: tuple[LevelRule, ...] = (
    LevelRule(LevelId.NEW),
    LevelRule(LevelId.APPRENTICE, min_recommendations=3),
    LevelRule(LevelId.NOTABLE, min_recommendations=5, min_connections=2, min_score=0.10),
    LevelRule(
        LevelId.EXPERT, min_recommendations=10, min_connections=4, min_months=2, min_score=0.15
    ),
    LevelRule(
        LevelId.TRUSTED,
        min_recommendations=20,
        min_connections=8,
        min_months=3,
        min_score=0.19,
        min_conversations=3,
    ),
    LevelRule(
        LevelId.REFERENCE,
        min_recommendations=40,
        min_connections=15,
        min_months=6,
        min_score=0.23,
        min_conversations=8,
    ),
)

# Public tier by internal score (lower bound included). Aligned with the level score thresholds.
DEFAULT_TIERS: tuple[tuple[float, Tier], ...] = (
    (0.23, Tier.EXCELLENT),
    (0.19, Tier.VERY_HIGH),
    (0.15, Tier.HIGH),
    (0.10, Tier.GOOD),
)


@dataclass(frozen=True, slots=True)
class ReputationPolicy:
    version: str = POLICY_VERSION
    # Outcome values.
    success_base: float = 0.60
    conversation_bonus: float = 0.25
    feedback_bonus_per_side: float = 0.075
    # Bayesian shrinkage and conservativeness.
    prior_successes: float = 1.0
    prior_misses: float = 4.0
    z: float = 1.28
    # Levels: promotion is immediate; demotion needs the score below (threshold - margin) or a
    # requirement unmet for `demotion_grace_days` in a row (never for mere inactivity).
    levels: tuple[LevelRule, ...] = DEFAULT_LEVELS
    demotion_margin: float = 0.02
    demotion_grace_days: int = 14
    sustain_level: LevelId = LevelId.NOTABLE  # «Trayectoria» counts days at or above this level
    tiers: tuple[tuple[float, Tier], ...] = DEFAULT_TIERS
    # «Buen ojo»: connections among the first N counted resolved recommendations.
    early_window: int = 5
    # Anti-abuse.
    max_successes_per_person: int = 2  # counted successes around the same recommended person
    hold_open_anomalies: int = 3  # open anomalies that hold a Cupid out of the ranking
    # Ranking.
    ranking_min_level: LevelId = LevelId.NOTABLE
    ranking_min_resolved: int = 10
    ranking_min_entries: int = 5  # fewer eligible Cupids ⇒ no ranking at all (no artificial list)
    ranking_band_width: float = 0.02  # scores within a band share the position
    ranking_refresh_minutes: int = 60
    ranking_delta_days: int = 7  # position change is shown against a run this old
    ranking_page_size: int = 20
    ranking_max_page_size: int = 50
    featured_badges: int = 3
    # Messages and trend.
    growing_window_days: int = 60
    near_badge_fraction: float = 0.75
    trend_window_days: int = 30
    history_months: int = 12
    # Processing.
    batch_size: int = 200
    sweep_hours: int = 24
    snapshot_retention_days: int = 400
    ledger_retention_days: int = 730
    ranking_retention_days: int = 35
    feedback_rate_per_minute: int = 20
    levels_by_id: dict[LevelId, LevelRule] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "levels_by_id", {r.level: r for r in self.levels})

    def rule(self, level: LevelId) -> LevelRule:
        return self.levels_by_id[level]


PRESETS: dict[str, ReputationPolicy] = {"default": ReputationPolicy()}


def validate_policy(p: ReputationPolicy) -> ReputationPolicy:
    levels = [r.level for r in p.levels]
    monotonic = all(
        a.min_recommendations <= b.min_recommendations
        and a.min_connections <= b.min_connections
        and a.min_months <= b.min_months
        and a.min_score <= b.min_score
        and a.min_conversations <= b.min_conversations
        for a, b in zip(p.levels, p.levels[1:], strict=False)
    )
    max_success = p.success_base + p.conversation_bonus + 2 * p.feedback_bonus_per_side
    checks = [
        bool(p.version.strip()),
        levels == sorted(LevelId) and p.levels[0] == LevelRule(LevelId.NEW),
        monotonic,
        0 < p.success_base <= max_success <= 1.0,
        p.conversation_bonus >= 0 and p.feedback_bonus_per_side >= 0,
        p.prior_successes > 0 and p.prior_misses > 0 and p.z >= 0,
        0 <= p.demotion_margin < 0.1 and p.demotion_grace_days >= 1,
        [t for t, _ in p.tiers] == sorted((t for t, _ in p.tiers), reverse=True),
        p.early_window >= 1,
        p.max_successes_per_person >= 1 and p.hold_open_anomalies >= 1,
        p.ranking_min_entries >= 2 and p.ranking_min_resolved >= 1,
        0 < p.ranking_band_width <= 0.1,
        p.ranking_refresh_minutes >= 1 and p.ranking_delta_days >= 1,
        1 <= p.ranking_page_size <= p.ranking_max_page_size <= 100,
        0 < p.near_badge_fraction < 1,
        p.batch_size >= 1 and p.sweep_hours >= 1,
        p.feedback_rate_per_minute >= 1,
    ]
    if not all(checks):
        raise ValueError("invalid reputation policy")
    return p


def load_reputation_policy(preset: str = "default") -> ReputationPolicy:
    try:
        policy = PRESETS[preset]
    except KeyError as exc:
        raise ValueError(f"unknown reputation policy preset: {preset!r}") from exc
    return validate_policy(policy)


def with_overrides(p: ReputationPolicy, **changes: object) -> ReputationPolicy:
    """Tests and tools only: a modified copy (callers must also change `version`)."""
    return validate_policy(replace(p, **changes))  # type: ignore[arg-type]
