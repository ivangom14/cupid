"""Exposure periods and priority helpers (contract §2)."""

from datetime import UTC, date, datetime, timedelta

from cupid_api.modules.matchmaking.domain.config import EngineConfig

_EPOCH_MONDAY = date(1970, 1, 5)  # fixed epoch: periods of 7 days align to Monday (UTC)


def _utc_day(now: datetime | date) -> date:
    if isinstance(now, datetime):
        return (now.astimezone(UTC) if now.tzinfo else now).date()
    return now


def period_start(now: datetime | date, period_days: int) -> date:
    """First day of the exposure period containing `now` (UTC), aligned to a fixed Monday epoch."""
    if period_days < 1:
        raise ValueError("period_days debe ser >= 1")
    day = _utc_day(now)
    offset = (day - _EPOCH_MONDAY).days
    return _EPOCH_MONDAY + timedelta(days=(offset // period_days) * period_days)


def exposure_ok(count: int, config: EngineConfig) -> bool:
    """True while a person may still receive assignments in the period (hard cap, never relaxed)."""
    return count < config.max_assignments_per_person_per_period


def below_target(count: int, config: EngineConfig) -> bool:
    """Soft goal: fewer than `min_views_target_per_period` assignments => gets priority."""
    return count < config.min_views_target_per_period


def exposure_priority(count: int, is_new: bool, config: EngineConfig) -> tuple[int, int, int]:
    """Sort key (lower = more urgent): below target first, then new profiles, then least exposed."""
    return (0 if below_target(count, config) else 1, 0 if is_new else 1, count)
