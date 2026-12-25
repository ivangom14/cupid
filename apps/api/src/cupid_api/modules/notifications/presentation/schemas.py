"""Wire schemas of the notification routes (Phase 12, ADR 0027 §11). camelCase JSON.

Privacy: no response carries account ids, push tokens, names of other people, message bodies or
moderation internals. Targets are a kind + an opaque ref the client validates and maps to its own
route (never a path or URL).
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.notifications.domain.catalog import (
    NotificationCategory,
    NotificationIcon,
    NotificationKind,
    NotificationPriority,
    NotificationTargetKind,
)
from cupid_api.modules.notifications.domain.devices import (
    DevicePlatform,
    DeviceStatus,
    PushPermission,
    PushProviderName,
)
from cupid_api.modules.notifications.domain.rendering import PushMode


class NotificationErrorCode(StrEnum):
    NOTIFICATION_NOT_FOUND = "notification_not_found"  # 404: unknown OR someone else's
    DEVICE_NOT_FOUND = "device_not_found"  # 404: unknown OR someone else's
    INVALID_TOKEN = "invalid_token"  # noqa: S105 - 422: not a valid provider token
    INVALID_TIME_ZONE = "invalid_time_zone"  # 422
    INVALID_CURSOR = "invalid_cursor"  # 422
    VERSION_CONFLICT = "version_conflict"  # 409: stale `expectedVersion`
    RATE_LIMITED = "rate_limited"  # 429


class NotificationProblem(ApiModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    code: NotificationErrorCode | None = None
    retry_after_seconds: int | None = None


# ---- center ----


class NotificationTarget(ApiModel):
    kind: NotificationTargetKind
    # A uuid (connection, conversation) or a catalog id (reward); null for list destinations.
    ref: str | None = None


class NotificationView(ApiModel):
    id: UUID
    kind: NotificationKind
    category: NotificationCategory
    priority: NotificationPriority
    icon: NotificationIcon
    title: str
    body: str
    created_at: datetime
    # Last time something was merged into this notification (grouping).
    updated_at: datetime
    read_at: datetime | None
    # How many events this notification groups (1 = not grouped).
    group_count: int = Field(ge=1)
    target: NotificationTarget
    # Computed live: false if the destination is no longer accessible (ended connection, …).
    target_available: bool
    # Past its expiry (shown, not navigable).
    expired: bool


class NotificationPage(ApiModel):
    items: list[NotificationView]
    next_cursor: str | None
    unread_count: int = Field(ge=0)
    # True if `unread_count` stopped counting at the cap (show «99+»).
    unread_capped: bool


class UnreadCount(ApiModel):
    unread_count: int = Field(ge=0)
    unread_capped: bool


class ReadAllIn(ApiModel):
    # Only notifications created at or before this instant (what the person saw); default now.
    up_to: datetime | None = None


class ReadAllOut(ApiModel):
    updated: int = Field(ge=0)
    unread_count: int = Field(ge=0)
    unread_capped: bool


# ---- preferences ----


class CategoryPreference(ApiModel):
    category: NotificationCategory
    in_app: bool
    push: bool
    # False when the in-app channel is fixed (account: always; messages: lives in «Mensajes»).
    in_app_configurable: bool
    push_configurable: bool = True


class QuietHoursView(ApiModel):
    enabled: bool
    start: Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]  # "HH:MM", local time
    end: Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
    time_zone: Annotated[str, Field(min_length=1, max_length=64)]  # IANA, e.g. Europe/Madrid


class NotificationPreferences(ApiModel):
    version: int = Field(ge=1)
    push_mode: PushMode
    categories: list[CategoryPreference]
    quiet_hours: QuietHoursView
    paused_until: datetime | None
    # Security emails (password changed, account deleted) are always sent by identity.
    security_emails_always: bool = True
    policy_version: str


class CategoryPreferenceIn(ApiModel):
    category: NotificationCategory
    in_app: bool | None = None
    push: bool | None = None


class NotificationPreferencesIn(ApiModel):
    expected_version: int = Field(ge=1)
    push_mode: PushMode | None = None
    categories: Annotated[list[CategoryPreferenceIn], Field(max_length=16)] | None = None
    quiet_hours: QuietHoursView | None = None


class PauseIn(ApiModel):
    # 0 resumes now; otherwise pause non-critical push for 1, 8 or 24 hours.
    hours: Literal[0, 1, 8, 24]


# ---- devices ----


class DeviceRegistrationIn(ApiModel):
    provider: PushProviderName = PushProviderName.EXPO
    token: Annotated[str, Field(min_length=10, max_length=200)]
    platform: DevicePlatform
    permission: PushPermission
    app_version: Annotated[str, Field(max_length=32)] | None = None
    # Device-local label chosen by the client (e.g. "iPhone"); never shown to anybody else.
    label: Annotated[str, Field(max_length=40)] | None = None


class DeviceUpdateIn(ApiModel):
    permission: PushPermission | None = None
    push_enabled: bool | None = None
    # A rotated token for the same installation (same rules as registration).
    token: Annotated[str, Field(min_length=10, max_length=200)] | None = None


class DeviceView(ApiModel):
    id: UUID
    platform: DevicePlatform
    label: str | None
    permission: PushPermission
    push_enabled: bool
    status: DeviceStatus
    # True if registered from the session making this request.
    current: bool
    created_at: datetime
    last_seen_at: datetime


class DeviceList(ApiModel):
    items: list[DeviceView]
    # False when the server has no push provider configured (development without credentials).
    push_available: bool


# ---- administration (aggregates only; require_admin) ----


class CountByCode(ApiModel):
    code: str
    count: int = Field(ge=0)


class NotificationOpsStats(ApiModel):
    generated_at: datetime
    provider: str
    events_by_status: list[CountByCode]
    deliveries_by_status: list[CountByCode]
    failures_last_day: list[CountByCode]  # error codes of failed/invalid deliveries (24 h)
    oldest_pending_event_seconds: int | None
    active_devices: int = Field(ge=0)
    policy_version: str
    catalog_version: str
