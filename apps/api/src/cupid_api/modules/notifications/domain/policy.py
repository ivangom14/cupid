"""Delivery policy `ntf-1` (ADR 0027 §9). Pure: no I/O. Changing ANY value requires a new version.

Decides, from facts the application gathers, whether a push may be sent now, when to retry a
failed send, and how long things are kept. Priority shapes frequency and timing; it NEVER bypasses
privacy (push mode) or the person's choice to receive a category by push — except that `CRITICAL`
(security) ignores quiet hours, pause and caps.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cupid_api.modules.notifications.domain.catalog import (
    NotificationCategory,
    NotificationKind,
    NotificationPriority,
    spec_of,
)

POLICY_VERSION = "ntf-1"


@dataclass(frozen=True, slots=True)
class NotificationPolicy:
    version: str = POLICY_VERSION
    # Non-critical pushes of priority NORMAL/LOW per person (rolling windows).
    max_push_per_hour: int = 6
    max_push_per_day: int = 20
    # LOW priority (achievements, rewards, Cupid activity) per person per day.
    max_low_push_per_day: int = 2
    # `recommendation.new` pushes per person per day (the in-app entry is grouped anyway).
    max_recommendation_push_per_day: int = 2
    # Chat: wait this long before pushing (a person reading the conversation cancels it) and
    # never push the same conversation twice within the cooldown (later messages are grouped).
    chat_grace: timedelta = timedelta(seconds=20)
    chat_cooldown: timedelta = timedelta(minutes=3)
    # Delay of other pushes (lets a burst of events be grouped in one push).
    default_grace: timedelta = timedelta(seconds=5)
    # Retries of temporary provider failures (attempt n waits `retry_backoff[n-1]`).
    retry_backoff: tuple[timedelta, ...] = (
        timedelta(seconds=30),
        timedelta(minutes=2),
        timedelta(minutes=10),
        timedelta(hours=1),
    )
    # Events that keep failing (bug, missing data) are given up after this many attempts.
    event_max_attempts: int = 5
    # Receipts are checked after this delay and given up after `receipt_give_up`.
    receipt_delay: timedelta = timedelta(minutes=15)
    receipt_give_up: timedelta = timedelta(hours=23)
    # Retention.
    notification_retention: timedelta = timedelta(days=180)
    account_notification_retention: timedelta = timedelta(days=365)
    event_retention: timedelta = timedelta(days=30)
    # Facts older than this are never captured: their dedupe key may already be purged
    # (`event_retention`), so capturing them again would notify twice. Must stay below it.
    capture_horizon: timedelta = timedelta(days=29)
    delivery_retention: timedelta = timedelta(days=30)
    dead_device_retention: timedelta = timedelta(days=30)
    # Devices not seen (no registration refresh) for this long are deactivated.
    device_stale_after: timedelta = timedelta(days=60)
    max_devices_per_account: int = 10
    # Pagination and limits of the API.
    page_size_max: int = 50
    unread_count_cap: int = 99  # the counter stops counting at cap+1 («99+»)
    max_group_refs: int = 10
    # Maximum notifications marked read by one «mark all» (bounded transaction).
    read_all_batch: int = 5000
    # «Mi impacto» is a daily digest, never immediate: an instant notice would date the match
    # (ADR 0020 §10). Released at this UTC hour, at least `impact_min_delay` after the fact.
    impact_digest_hour_utc: int = 18
    impact_min_delay: timedelta = timedelta(hours=6)


DEFAULT_POLICY = NotificationPolicy()

PAUSE_OPTIONS_HOURS: tuple[int, ...] = (1, 8, 24)


class SkipReason(StrEnum):
    """Why a push was not sent (stored as the delivery/event outcome; never shown to others)."""

    PUSH_OFF = "push_off"  # push mode `off`
    CATEGORY_OFF = "category_off"
    QUIET_HOURS = "quiet_hours"
    PAUSED = "paused"
    CAP_HOUR = "cap_hour"
    CAP_DAY = "cap_day"
    CAP_LOW = "cap_low"
    CAP_KIND = "cap_kind"
    NO_DEVICE = "no_device"
    PROVIDER_DISABLED = "provider_disabled"
    EXPIRED = "expired"
    READ = "read"  # chat: read before the push left
    UNAVAILABLE = "unavailable"  # the target is no longer accessible
    RECIPIENT_INACTIVE = "recipient_inactive"  # deleted, disabled or suspended


@dataclass(frozen=True, slots=True)
class QuietHours:
    enabled: bool
    start: time
    end: time
    time_zone: str


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def is_valid_zone(name: str) -> bool:
    if not name or len(name) > 64 or name.startswith(("/", ".")) or ".." in name:
        return False
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


def in_quiet_hours(q: QuietHours, now: datetime) -> bool:
    """Wall-clock comparison in the person's zone, so DST changes move the window with the clock
    (23:00-08:00 is always 23:00-08:00 local). `start == end` means the window is empty."""
    if not q.enabled or q.start == q.end:
        return False
    local = now.astimezone(zone(q.time_zone)).time().replace(tzinfo=None)
    if q.start < q.end:
        return q.start <= local < q.end
    return local >= q.start or local < q.end


@dataclass(frozen=True, slots=True)
class PushFacts:
    """What the application knows about the recipient when deciding a push."""

    push_mode_off: bool
    category_push_on: bool
    quiet: bool
    paused: bool
    sent_last_hour: int  # non-critical NORMAL/LOW pushes in the last hour
    sent_last_day: int  # non-critical NORMAL/LOW pushes in the last 24 h
    low_sent_last_day: int
    kind_sent_last_day: int  # same kind, last 24 h
    last_same_kind_at: datetime | None  # for `min_interval`


def push_decision(
    kind: NotificationKind | str,
    facts: PushFacts,
    now: datetime,
    policy: NotificationPolicy = DEFAULT_POLICY,
) -> SkipReason | None:
    """None = a push may be scheduled; otherwise why not. Order matters: privacy/choice first."""
    spec = spec_of(kind)
    if facts.push_mode_off:
        return SkipReason.PUSH_OFF
    if not facts.category_push_on:
        return SkipReason.CATEGORY_OFF
    if spec.priority == NotificationPriority.CRITICAL:
        return None
    if facts.paused:
        return SkipReason.PAUSED
    if facts.quiet:
        return SkipReason.QUIET_HOURS
    if (
        spec.min_interval is not None
        and facts.last_same_kind_at is not None
        and now - facts.last_same_kind_at < spec.min_interval
    ):
        return SkipReason.CAP_KIND
    if spec.priority == NotificationPriority.HIGH:
        return None  # messages, matches, notices: grouped, never capped by count
    if facts.sent_last_hour >= policy.max_push_per_hour:
        return SkipReason.CAP_HOUR
    if facts.sent_last_day >= policy.max_push_per_day:
        return SkipReason.CAP_DAY
    if (
        spec.priority == NotificationPriority.LOW
        and facts.low_sent_last_day >= policy.max_low_push_per_day
    ):
        return SkipReason.CAP_LOW
    if (
        NotificationKind(kind) == NotificationKind.RECOMMENDATION_NEW
        and facts.kind_sent_last_day >= policy.max_recommendation_push_per_day
    ):
        return SkipReason.CAP_KIND
    return None


def push_not_before(
    kind: NotificationKind | str,
    now: datetime,
    last_group_push_at: datetime | None,
    policy: NotificationPolicy = DEFAULT_POLICY,
) -> datetime:
    """When a scheduled push may leave: a grace period (cancelled if the reason disappears) and,
    for chat, the per-conversation cooldown."""
    k = NotificationKind(kind)
    if spec_of(k).priority == NotificationPriority.CRITICAL:
        return now
    if k == NotificationKind.CHAT_MESSAGE:
        at = now + policy.chat_grace
        if last_group_push_at is not None:
            at = max(at, last_group_push_at + policy.chat_cooldown)
        return at
    return now + policy.default_grace


def impact_digest_at(
    occurred_at: datetime, policy: NotificationPolicy = DEFAULT_POLICY
) -> datetime:
    """When a «Mi impacto» fact may be processed: the first digest hour (UTC) that is at least
    `impact_min_delay` after it. Every impact of a day lands in the same release (and groups)."""
    earliest = occurred_at.astimezone(UTC) + policy.impact_min_delay
    at = earliest.replace(hour=policy.impact_digest_hour_utc, minute=0, second=0, microsecond=0)
    return at if at >= earliest else at + timedelta(days=1)


def next_retry(
    attempts: int, now: datetime, policy: NotificationPolicy = DEFAULT_POLICY
) -> datetime | None:
    """After `attempts` failed temporary attempts: when to retry, or None to give up."""
    if attempts < 1 or attempts > len(policy.retry_backoff):
        return None
    return now + policy.retry_backoff[attempts - 1]


def retention_of(
    category: NotificationCategory, policy: NotificationPolicy = DEFAULT_POLICY
) -> timedelta:
    return (
        policy.account_notification_retention
        if category == NotificationCategory.ACCOUNT
        else policy.notification_retention
    )
