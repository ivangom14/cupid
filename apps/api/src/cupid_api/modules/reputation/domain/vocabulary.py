"""Closed vocabularies of the reputation module (Phase 10, ADR 0025). Stable ids, never UI text
(badge names and descriptions are the one exception: they live in `badges.py`, the single place
to edit when the catalog grows)."""

from enum import IntEnum, StrEnum


class LevelId(IntEnum):
    """Cupid levels (`rep-1`). The integer is the rank; the app maps it to its name."""

    NEW = 1  # «Nuevo Cupido»
    APPRENTICE = 2  # «Cupido en prácticas»
    NOTABLE = 3  # «Cupido destacado»
    EXPERT = 4  # «Cupido experto»
    TRUSTED = 5  # «Cupido de confianza»
    REFERENCE = 6  # «Cupido referente»


# Public names of the levels (same as the app), for texts the server composes (Phase 12).
LEVEL_NAMES: dict[LevelId, str] = {
    LevelId.NEW: "Nuevo Cupido",
    LevelId.APPRENTICE: "Cupido en prácticas",
    LevelId.NOTABLE: "Cupido destacado",
    LevelId.EXPERT: "Cupido experto",
    LevelId.TRUSTED: "Cupido de confianza",
    LevelId.REFERENCE: "Cupido referente",
}


class Outcome(StrEnum):
    """What one positive contribution (a valid Flechazo referenced by `attr-1`) ended in."""

    PENDING = "pending"  # the opportunity is still open: not counted yet
    SUCCESS = "success"  # mutual acceptance (a match was born)
    MISS = "miss"  # closed without a match after at least one person decided (or let it expire)
    NEUTRAL = "neutral"  # invalidated, nobody ever looked, or neutralised by an anti-abuse rule


class Requirement(StrEnum):
    """Requirements of levels. `QUALITY` and `CONVERSATIONS` are only ever shown as met/unmet."""

    RECOMMENDATIONS = "recommendations"  # Flechazos that became community recommendations
    CONNECTIONS = "connections"  # counted mutual acceptances
    MONTHS = "months"  # distinct calendar months with at least one counted connection
    QUALITY = "quality"  # internal score threshold (never shown as a number)
    CONVERSATIONS = "conversations"  # matches with a reciprocal conversation (never a count)


HIDDEN_REQUIREMENTS: frozenset[Requirement] = frozenset(
    {Requirement.QUALITY, Requirement.CONVERSATIONS}
)


class Metric(StrEnum):
    """Inputs of badge conditions (all computed by the backend)."""

    CONNECTIONS = "connections"
    RECIPROCAL = "reciprocal"
    MUTUAL_FEEDBACK = "mutual_feedback"
    MONTHS = "months"
    SCORE = "score"
    RESOLVED = "resolved"
    EARLY_CONNECTIONS = "early_connections"
    SUSTAINED_DAYS = "sustained_days"


# Metrics a badge may use but whose progress is never shown (privacy: they would reveal what a
# recommended couple did, or give a falsely precise number).
HIDDEN_METRICS: frozenset[Metric] = frozenset(
    {Metric.RECIPROCAL, Metric.MUTUAL_FEEDBACK, Metric.SCORE, Metric.RESOLVED}
)


class BadgeCategory(StrEnum):
    QUALITY = "quality"
    CONSISTENCY = "consistency"
    EXPERIENCE = "experience"


class Tier(StrEnum):
    """Public, coarse reputation indicator (never the internal number)."""

    BUILDING = "building"
    GOOD = "good"
    HIGH = "high"
    VERY_HIGH = "very_high"
    EXCELLENT = "excellent"


class Trend(StrEnum):
    RISING = "rising"
    STEADY = "steady"
    FALLING = "falling"


class MessageKey(StrEnum):
    """Motivation copy chosen by the backend; the app owns the text. Never «recommend more»."""

    GETTING_STARTED = "getting_started"
    CONNECTIONS_GROWING = "connections_growing"
    NEAR_BADGE = "near_badge"
    KEEP_QUALITY = "keep_quality"
    PAUSED = "paused"


class Feedback(StrEnum):
    """Voluntary, private answer of one member of a match about the recommendation."""

    POSITIVE = "positive"  # «Sí, tenía sentido»
    NEGATIVE = "negative"  # «No mucho» (never a penalty: it only withholds the bonus)


class AnomalyKind(StrEnum):
    """Anti-abuse rules. They neutralise credit and may hold a Cupid out of the ranking; they never
    sanction anybody on their own (moderation decides, Phase 8)."""

    CLOSE_CONTACT = "close_contact"  # the Cupid has/had a match with one of the recommended people
    RECIPROCAL_CREDIT = "reciprocal_credit"  # the recommended person credits the Cupid back
    PERSON_CONCENTRATION = "person_concentration"  # too many successes around the same person


class LedgerKind(StrEnum):
    SCORE_CHANGED = "score_changed"  # only when the public tier or the ranking band changes
    LEVEL_CHANGED = "level_changed"
    BADGE_GRANTED = "badge_granted"
    BADGE_REVOKED = "badge_revoked"
    RANKING_JOINED = "ranking_joined"
    RANKING_LEFT = "ranking_left"
    RANKING_HOLD = "ranking_hold"
    RANKING_RELEASED = "ranking_released"
    FROZEN = "frozen"
    UNFROZEN = "unfrozen"
    ANOMALY_DETECTED = "anomaly_detected"
    ANOMALY_DISMISSED = "anomaly_dismissed"
    REPROCESSED = "reprocessed"
    # Phase 11 (ADR 0026): rewards and the «Descubrir Cupidos» spaces.
    REWARD_GRANTED = "reward_granted"
    REWARD_EXPIRED = "reward_expired"
    REWARD_REVOKED = "reward_revoked"
    SPOTLIGHT_JOINED = "spotlight_joined"
    SPOTLIGHT_LEFT = "spotlight_left"


class RevokeReason(StrEnum):
    FRAUD_CONFIRMED = "fraud_confirmed"  # operator, after a confirmed fraud
    TECHNICAL_ERROR = "technical_error"  # operator, a granting bug
    FRAUD_RECALCULATION = "fraud_recalculation"  # automatic: votes invalidated for fraud


def sql_in(values: type[StrEnum]) -> str:
    return ", ".join(f"'{v.value}'" for v in values)
