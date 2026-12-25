"""SQLAlchemy models of the notifications module (mirror migration 0012; contract 12 §2.1).

Only `notifications` writes these tables. No table holds names of people, message bodies, report
contents or moderation internals: ids, codes, catalog names, counts and dates only. Push tokens
are confidential (never returned, never logged; unique by their SHA-256).
"""

import uuid
from datetime import datetime, time
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base
from cupid_api.modules.notifications.domain.catalog import (
    NotificationCategory,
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

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")


def _sql_in(values: Any) -> str:
    return ", ".join(f"'{v.value}'" for v in values)


KINDS_SQL = _sql_in(NotificationKind)
CATEGORIES_SQL = _sql_in(NotificationCategory)
PRIORITIES_SQL = _sql_in(NotificationPriority)
TARGETS_SQL = _sql_in(NotificationTargetKind)
PROVIDERS_SQL = _sql_in(PushProviderName)
PLATFORMS_SQL = _sql_in(DevicePlatform)
PERMISSIONS_SQL = _sql_in(PushPermission)
DEVICE_STATUS_SQL = _sql_in(DeviceStatus)
PUSH_MODES_SQL = _sql_in(PushMode)
EVENT_STATUS_SQL = "'pending', 'processed', 'discarded', 'failed'"
DELIVERY_STATUS_SQL = (
    "'pending', 'processing', 'sent', 'accepted', 'failed', 'cancelled', 'invalid_token'"
)
SOURCES_SQL = (
    "'connection_events', 'chat', 'reputation_ledger', 'ranking', 'security_events',"
    " 'moderation_actions', 'moderation_appeals', 'windows', 'maintenance', 'receipts'"
)


def _account_fk() -> sa.ForeignKey:
    return sa.ForeignKey("accounts.id", ondelete="CASCADE")


class NotificationEventModel(Base):
    """One job per (recipient, real fact): the module's own queue."""

    __tablename__ = "notification_events"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    recipient_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(sa.Text, nullable=False)
    refs: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )
    params: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )
    source: Mapped[str] = mapped_column(sa.Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="pending")
    outcome: Mapped[str | None] = mapped_column(sa.Text)
    attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({KINDS_SQL})", name="kind"),
        sa.CheckConstraint(f"status IN ({EVENT_STATUS_SQL})", name="status"),
        sa.CheckConstraint("char_length(dedupe_key) <= 200", name="dedupe_key"),
        sa.UniqueConstraint("dedupe_key", name="uq_notification_events_dedupe_key"),
        sa.Index(
            "ix_notification_events_pending",
            "next_attempt_at",
            "id",
            postgresql_where=sa.text("status = 'pending'"),
        ),
        sa.Index("ix_notification_events_recipient", "recipient_id"),
        sa.Index(
            "ix_notification_events_processed",
            "processed_at",
            postgresql_where=sa.text("status <> 'pending'"),
        ),
    )


class NotificationModel(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), nullable=False)
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    category: Mapped[str] = mapped_column(sa.Text, nullable=False)
    priority: Mapped[str] = mapped_column(sa.Text, nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )
    group_key: Mapped[str | None] = mapped_column(sa.Text)
    group_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    target_kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    target_ref: Mapped[str | None] = mapped_column(sa.Text)
    first_event_id: Mapped[int | None] = mapped_column(sa.BigInteger)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(_TZ)
    expires_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({KINDS_SQL})", name="kind"),
        sa.CheckConstraint(f"category IN ({CATEGORIES_SQL})", name="category"),
        sa.CheckConstraint(f"priority IN ({PRIORITIES_SQL})", name="priority"),
        sa.CheckConstraint(f"target_kind IN ({TARGETS_SQL})", name="target_kind"),
        sa.CheckConstraint("group_count >= 1", name="group_count"),
        sa.CheckConstraint(
            "target_ref IS NULL OR char_length(target_ref) <= 64", name="target_ref"
        ),
        sa.Index(
            "ix_notifications_account",
            "account_id",
            sa.text("created_at DESC"),
            sa.text("id DESC"),
        ),
        sa.Index(
            "ix_notifications_unread",
            "account_id",
            postgresql_where=sa.text("read_at IS NULL"),
        ),
        sa.Index(
            "uq_notifications_open_group",
            "account_id",
            "group_key",
            unique=True,
            postgresql_where=sa.text("read_at IS NULL AND group_key IS NOT NULL"),
        ),
        sa.Index("ix_notifications_created", "created_at"),
    )


class DeviceModel(Base):
    __tablename__ = "notification_devices"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), nullable=False)
    # No FK: validity is checked live through identity's facade (sessions are purged by identity).
    session_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    provider: Mapped[str] = mapped_column(sa.Text, nullable=False)
    platform: Mapped[str] = mapped_column(sa.Text, nullable=False)
    token: Mapped[str] = mapped_column(sa.Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(sa.Text, nullable=False)
    permission: Mapped[str] = mapped_column(sa.Text, nullable=False)
    push_enabled: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.true())
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="active")
    label: Mapped[str | None] = mapped_column(sa.Text)
    app_version: Mapped[str | None] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    invalidated_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(f"provider IN ({PROVIDERS_SQL})", name="provider"),
        sa.CheckConstraint(f"platform IN ({PLATFORMS_SQL})", name="platform"),
        sa.CheckConstraint(f"permission IN ({PERMISSIONS_SQL})", name="permission"),
        sa.CheckConstraint(f"status IN ({DEVICE_STATUS_SQL})", name="status"),
        sa.UniqueConstraint("token_hash", name="uq_notification_devices_token_hash"),
        sa.Index("ix_notification_devices_account", "account_id", "status"),
    )


class DeliveryModel(Base):
    """One push to one device."""

    __tablename__ = "notification_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    event_id: Mapped[int] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey("notification_events.id", ondelete="CASCADE"),
        nullable=False,
    )
    notification_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("notifications.id", ondelete="SET NULL")
    )
    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), nullable=False)
    device_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid,
        sa.ForeignKey("notification_devices.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    priority: Mapped[str] = mapped_column(sa.Text, nullable=False)
    group_key: Mapped[str | None] = mapped_column(sa.Text)
    params: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="pending")
    outcome: Mapped[str | None] = mapped_column(sa.Text)
    attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    not_before: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    ticket_id: Mapped[str | None] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    claimed_at: Mapped[datetime | None] = mapped_column(_TZ)
    sent_at: Mapped[datetime | None] = mapped_column(_TZ)
    finished_at: Mapped[datetime | None] = mapped_column(_TZ)
    receipt_checked_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({KINDS_SQL})", name="kind"),
        sa.CheckConstraint(f"priority IN ({PRIORITIES_SQL})", name="priority"),
        sa.CheckConstraint(f"status IN ({DELIVERY_STATUS_SQL})", name="status"),
        sa.UniqueConstraint("event_id", "device_id", name="uq_notification_deliveries_event"),
        sa.Index(
            "uq_notification_deliveries_open_group",
            "device_id",
            "group_key",
            unique=True,
            postgresql_where=sa.text(
                "status IN ('pending', 'processing') AND group_key IS NOT NULL"
            ),
        ),
        sa.Index(
            "ix_notification_deliveries_pending",
            "not_before",
            postgresql_where=sa.text("status = 'pending'"),
        ),
        sa.Index(
            "ix_notification_deliveries_sent",
            "sent_at",
            postgresql_where=sa.text("status = 'sent'"),
        ),
        # Phase 13 (A-08, migration 0013): `reclaim_stale` looks for stuck claims every tick.
        sa.Index(
            "ix_notification_deliveries_processing",
            "claimed_at",
            postgresql_where=sa.text("status = 'processing'"),
        ),
        sa.Index("ix_notification_deliveries_account", "account_id", "created_at"),
        sa.Index("ix_notification_deliveries_device", "device_id"),
        sa.Index("ix_notification_deliveries_notification", "notification_id"),
    )


class PreferenceModel(Base):
    __tablename__ = "notification_preferences"

    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), primary_key=True)
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    push_mode: Mapped[str] = mapped_column(sa.Text, nullable=False)
    choices: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )
    quiet_enabled: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )
    quiet_start: Mapped[time] = mapped_column(sa.Time, nullable=False)
    quiet_end: Mapped[time] = mapped_column(sa.Time, nullable=False)
    time_zone: Mapped[str] = mapped_column(sa.Text, nullable=False)
    paused_until: Mapped[datetime | None] = mapped_column(_TZ)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)

    __table_args__ = (
        sa.CheckConstraint(f"push_mode IN ({PUSH_MODES_SQL})", name="push_mode"),
        sa.CheckConstraint("version >= 1", name="version"),
    )


class CursorModel(Base):
    """Where each source was read up to. `floor_*` is the end of the source when the cursor was
    created: nothing older is ever notified, not even by the overlap window."""

    __tablename__ = "notification_cursors"

    source: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    position: Mapped[int | None] = mapped_column(sa.BigInteger)
    position_at: Mapped[datetime | None] = mapped_column(_TZ)
    floor_position: Mapped[int | None] = mapped_column(sa.BigInteger)
    floor_at: Mapped[datetime | None] = mapped_column(_TZ)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (sa.CheckConstraint(f"source IN ({SOURCES_SQL})", name="source"),)
