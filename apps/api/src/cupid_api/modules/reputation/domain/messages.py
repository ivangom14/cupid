"""Motivation message and trend (ADR 0025 §8). Pure. Messages encourage quality, never volume:
there is no «recomienda más» and nothing pushes anybody to start or keep a conversation."""

from datetime import datetime, timedelta

from cupid_api.modules.reputation.domain.badges import CATALOG, visible_progress
from cupid_api.modules.reputation.domain.policy import ReputationPolicy
from cupid_api.modules.reputation.domain.scoring import ReputationStats
from cupid_api.modules.reputation.domain.vocabulary import MessageKey, Metric, Trend


def message_for(
    stats: ReputationStats,
    metrics: dict[Metric, float],
    earned: set[str],
    *,
    frozen: bool,
    now: datetime,
    policy: ReputationPolicy,
) -> MessageKey:
    if frozen:
        return MessageKey.PAUSED
    if stats.recommendations == 0:
        return MessageKey.GETTING_STARTED
    for badge in CATALOG:
        if badge.id in earned:
            continue
        progress = visible_progress(badge, metrics)
        if progress is not None and policy.near_badge_fraction <= progress < 1.0:
            return MessageKey.NEAR_BADGE
    if stats.last_connection_at is not None and now - stats.last_connection_at <= timedelta(
        days=policy.growing_window_days
    ):
        return MessageKey.CONNECTIONS_GROWING
    return MessageKey.KEEP_QUALITY


def trend_of(current_band: int, past_band: int | None) -> Trend | None:
    """Compared with the snapshot `trend_window_days` ago, in public tiers/bands (never numbers)."""
    if past_band is None:
        return None
    if current_band > past_band:
        return Trend.RISING
    if current_band < past_band:
        return Trend.FALLING
    return Trend.STEADY
