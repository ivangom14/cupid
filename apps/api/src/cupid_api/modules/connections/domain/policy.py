"""Recommendation policy `rec-1` (ADR 0019 §5-§6, ADR 0020 §4). Pure, versioned.

Changing ANY parameter of a preset requires a new `version` (it is stored on every opportunity
and match). Presets are explicit; there is no silent relaxation for small communities.
"""

from dataclasses import dataclass, replace

RULES_VERSION = "rec-1"
ATTRIBUTION_VERSION = "attr-1"


@dataclass(frozen=True, slots=True)
class RecommendationPolicy:
    version: str = RULES_VERSION
    attribution_version: str = ATTRIBUTION_VERSION
    # Life of a recommendation (shared by both participants).
    ttl_days: int = 14
    # Caps per person (generation defers a pair when either member is at a cap).
    max_pending_per_person: int = 10  # open opportunities where the person has not decided yet
    max_open_per_person: int = 20  # open opportunities in any individual state
    # Delivery.
    page_size: int = 5
    max_page_size: int = 10
    expiring_soon_hours: int = 48
    # Reversals in «Para ti».
    undo_window_seconds: int = 600
    max_reversals_per_recommendation: int = 3
    max_recoveries_per_recommendation: int = 1
    # Media URLs of recommendations and matches.
    media_url_ttl_seconds: int = 600
    # Generation batch sizes.
    generation_batch: int = 200
    lazy_generation_limit: int = 20
    expiry_batch: int = 500
    # Retention of idempotency records and outbox events.
    operations_retention_days: int = 30
    events_retention_days: int = 30


PRESETS: dict[str, RecommendationPolicy] = {
    "default": RecommendationPolicy(),
    "small-community": RecommendationPolicy(version="rec-1-small", ttl_days=21),
}


def load_recommendation_policy(preset: str = "default") -> RecommendationPolicy:
    try:
        policy = PRESETS[preset]
    except KeyError as exc:
        raise ValueError(f"unknown recommendation policy preset: {preset!r}") from exc
    return validate_policy(policy)


def validate_policy(p: RecommendationPolicy) -> RecommendationPolicy:
    checks = [
        p.ttl_days >= 1,
        1 <= p.max_pending_per_person <= p.max_open_per_person,
        1 <= p.page_size <= p.max_page_size <= 20,
        p.expiring_soon_hours >= 0,
        p.undo_window_seconds >= 0,
        p.max_reversals_per_recommendation >= 0,
        0 <= p.max_recoveries_per_recommendation <= p.max_reversals_per_recommendation,
        p.media_url_ttl_seconds >= 60,
        p.generation_batch >= 1 and p.lazy_generation_limit >= 0 and p.expiry_batch >= 1,
        p.operations_retention_days >= 1 and p.events_retention_days >= 1,
        bool(p.version.strip()) and bool(p.attribution_version.strip()),
    ]
    if not all(checks):
        raise ValueError("invalid recommendation policy")
    return p


def with_overrides(p: RecommendationPolicy, **changes: object) -> RecommendationPolicy:
    """Tests and tools only: a modified copy (callers must also change `version`)."""
    return validate_policy(replace(p, **changes))  # type: ignore[arg-type]
