"""notifications: the notification center, push deliveries, devices, preferences and cursors

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-24

Phase 12 (ADR 0027). Six tables written only by `notifications`; no existing table is touched.
The cursors start at the END of every source, so nothing that happened before is notified.
Downgrade removes Phase 12 data only.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS = (
    "'recommendation.new', 'match.new', 'chat.message', 'cupid.impact', 'reputation.level_up',"
    " 'reputation.badge', 'reputation.ranking_top', 'reward.unlocked', 'reward.expiring',"
    " 'reward.revoked', 'account.new_login', 'account.password_changed',"
    " 'account.sessions_revoked', 'account.session_protected', 'moderation.notice',"
    " 'moderation.appeal_resolved'"
)
_CATEGORIES = (
    "'recommendations', 'matches', 'messages', 'cupid', 'achievements', 'rewards', 'account'"
)
_PRIORITIES = "'critical', 'high', 'normal', 'low'"
_TARGETS = (
    "'none', 'for_you', 'connection', 'conversation', 'cupid_activity', 'reputation', 'badges',"
    " 'ranking', 'rewards', 'reward', 'account_sessions', 'account_security', 'safety_measures'"
)
_DELIVERY = "'pending', 'processing', 'sent', 'accepted', 'failed', 'cancelled', 'invalid_token'"
_SOURCES = (
    "'connection_events', 'chat', 'reputation_ledger', 'ranking', 'security_events',"
    " 'moderation_actions', 'moderation_appeals', 'windows', 'maintenance', 'receipts'"
)
_EMPTY = sa.text("'{}'::jsonb")


def _tz(name: str, *, nullable: bool = True, now: bool = False) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=nullable,
        server_default=sa.text("now()") if now else None,
    )


def _fk(table: str, column: str, target: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_{table}_{column}_{target}"),
        ondelete=ondelete,
    )


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{table}_{name}"))


def upgrade() -> None:
    t = "notification_events"
    op.create_table(
        t,
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("dedupe_key", sa.Text(), nullable=False),
        sa.Column("refs", JSONB(), server_default=_EMPTY, nullable=False),
        sa.Column("params", JSONB(), server_default=_EMPTY, nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        _tz("occurred_at", nullable=False),
        _tz("created_at", nullable=False, now=True),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        _tz("next_attempt_at", nullable=False),
        _tz("processed_at"),
        _check(t, "kind", f"kind IN ({_KINDS})"),
        _check(t, "status", "status IN ('pending', 'processed', 'discarded', 'failed')"),
        _check(t, "dedupe_key", "char_length(dedupe_key) <= 200"),
        _fk(t, "recipient_id", "accounts", "CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{t}")),
        sa.UniqueConstraint("dedupe_key", name="uq_notification_events_dedupe_key"),
    )
    op.create_index(
        "ix_notification_events_pending",
        t,
        ["next_attempt_at", "id"],
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index("ix_notification_events_recipient", t, ["recipient_id"])
    op.create_index(
        "ix_notification_events_processed",
        t,
        ["processed_at"],
        postgresql_where=sa.text("status <> 'pending'"),
    )

    t = "notifications"
    op.create_table(
        t,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("priority", sa.Text(), nullable=False),
        sa.Column("params", JSONB(), server_default=_EMPTY, nullable=False),
        sa.Column("group_key", sa.Text(), nullable=True),
        sa.Column("group_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("target_kind", sa.Text(), nullable=False),
        sa.Column("target_ref", sa.Text(), nullable=True),
        sa.Column("first_event_id", sa.BigInteger(), nullable=True),
        _tz("created_at", nullable=False),
        _tz("updated_at", nullable=False),
        _tz("read_at"),
        _tz("expires_at"),
        _check(t, "kind", f"kind IN ({_KINDS})"),
        _check(t, "category", f"category IN ({_CATEGORIES})"),
        _check(t, "priority", f"priority IN ({_PRIORITIES})"),
        _check(t, "target_kind", f"target_kind IN ({_TARGETS})"),
        _check(t, "group_count", "group_count >= 1"),
        _check(t, "target_ref", "target_ref IS NULL OR char_length(target_ref) <= 64"),
        _fk(t, "account_id", "accounts", "CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{t}")),
    )
    op.create_index(
        "ix_notifications_account",
        t,
        ["account_id", sa.text("created_at DESC"), sa.text("id DESC")],
    )
    op.create_index(
        "ix_notifications_unread", t, ["account_id"], postgresql_where=sa.text("read_at IS NULL")
    )
    op.create_index(
        "uq_notifications_open_group",
        t,
        ["account_id", "group_key"],
        unique=True,
        postgresql_where=sa.text("read_at IS NULL AND group_key IS NOT NULL"),
    )
    op.create_index("ix_notifications_created", t, ["created_at"])

    t = "notification_devices"
    op.create_table(
        t,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("permission", sa.Text(), nullable=False),
        sa.Column("push_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("status", sa.Text(), server_default="active", nullable=False),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("app_version", sa.Text(), nullable=True),
        _tz("created_at", nullable=False),
        _tz("updated_at", nullable=False),
        _tz("last_seen_at", nullable=False),
        _tz("invalidated_at"),
        _check(t, "provider", "provider IN ('expo')"),
        _check(t, "platform", "platform IN ('ios', 'android')"),
        _check(
            t, "permission", "permission IN ('granted', 'provisional', 'denied', 'undetermined')"
        ),
        _check(t, "status", "status IN ('active', 'signed_out', 'invalid', 'replaced', 'stale')"),
        _fk(t, "account_id", "accounts", "CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{t}")),
        sa.UniqueConstraint("token_hash", name="uq_notification_devices_token_hash"),
    )
    op.create_index("ix_notification_devices_account", t, ["account_id", "status"])

    t = "notification_deliveries"
    op.create_table(
        t,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.BigInteger(), nullable=False),
        sa.Column("notification_id", sa.Uuid(), nullable=True),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("priority", sa.Text(), nullable=False),
        sa.Column("group_key", sa.Text(), nullable=True),
        sa.Column("params", JSONB(), server_default=_EMPTY, nullable=False),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        _tz("not_before", nullable=False),
        _tz("expires_at", nullable=False),
        sa.Column("ticket_id", sa.Text(), nullable=True),
        _tz("created_at", nullable=False),
        _tz("claimed_at"),
        _tz("sent_at"),
        _tz("finished_at"),
        _tz("receipt_checked_at"),
        _check(t, "kind", f"kind IN ({_KINDS})"),
        _check(t, "priority", f"priority IN ({_PRIORITIES})"),
        _check(t, "status", f"status IN ({_DELIVERY})"),
        _fk(t, "event_id", "notification_events", "CASCADE"),
        _fk(t, "notification_id", "notifications", "SET NULL"),
        _fk(t, "account_id", "accounts", "CASCADE"),
        _fk(t, "device_id", "notification_devices", "CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{t}")),
        sa.UniqueConstraint("event_id", "device_id", name="uq_notification_deliveries_event"),
    )
    op.create_index(
        "uq_notification_deliveries_open_group",
        t,
        ["device_id", "group_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'processing') AND group_key IS NOT NULL"),
    )
    op.create_index(
        "ix_notification_deliveries_pending",
        t,
        ["not_before"],
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_notification_deliveries_sent",
        t,
        ["sent_at"],
        postgresql_where=sa.text("status = 'sent'"),
    )
    op.create_index("ix_notification_deliveries_account", t, ["account_id", "created_at"])
    op.create_index("ix_notification_deliveries_device", t, ["device_id"])
    op.create_index("ix_notification_deliveries_notification", t, ["notification_id"])

    t = "notification_preferences"
    op.create_table(
        t,
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("push_mode", sa.Text(), nullable=False),
        sa.Column("choices", JSONB(), server_default=_EMPTY, nullable=False),
        sa.Column("quiet_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("quiet_start", sa.Time(), nullable=False),
        sa.Column("quiet_end", sa.Time(), nullable=False),
        sa.Column("time_zone", sa.Text(), nullable=False),
        _tz("paused_until"),
        _tz("updated_at", nullable=False),
        _check(t, "push_mode", "push_mode IN ('detailed', 'generic', 'off')"),
        _check(t, "version", "version >= 1"),
        _fk(t, "account_id", "accounts", "CASCADE"),
        sa.PrimaryKeyConstraint("account_id", name=op.f(f"pk_{t}")),
    )

    t = "notification_cursors"
    op.create_table(
        t,
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=True),
        _tz("position_at"),
        sa.Column("floor_position", sa.BigInteger(), nullable=True),
        _tz("floor_at"),
        _tz("updated_at", nullable=False, now=True),
        _check(t, "source", f"source IN ({_SOURCES})"),
        sa.PrimaryKeyConstraint("source", name=op.f(f"pk_{t}")),
    )
    _seed_cursors()


def _seed_cursors() -> None:
    """Every source starts at its current end: the past is never notified."""
    by_id = {
        "connection_events": "connection_events",
        "security_events": "security_events",
        "reputation_ledger": "reputation_ledger",
        "ranking": "reputation_ranking_runs",
    }
    for source, table in by_id.items():
        op.execute(
            "INSERT INTO notification_cursors (source, position, position_at, floor_position,"  # noqa: S608 - fixed names
            f" floor_at) SELECT '{source}', coalesce(max(id), 0), now(), coalesce(max(id), 0),"
            f" now() FROM {table}"
        )
    for source in ("chat", "moderation_actions", "moderation_appeals"):
        op.execute(
            "INSERT INTO notification_cursors (source, position_at, floor_at)"  # noqa: S608 - fixed names
            f" VALUES ('{source}', now(), now())"
        )


def downgrade() -> None:
    for table in (
        "notification_cursors",
        "notification_preferences",
        "notification_deliveries",
        "notification_devices",
        "notifications",
        "notification_events",
    ):
        op.drop_table(table)
