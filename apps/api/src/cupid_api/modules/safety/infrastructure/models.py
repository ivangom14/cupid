"""SQLAlchemy models of the safety module (mirror migration 0008_trust_safety; ADR 0021).

Only `safety` writes these tables (moderation applies/lifts restrictions through
`safety.application.restrictions`). Accounts are referenced by id only; deleted accounts keep
their (tombstoned) `accounts` row, so blocks and restrictions survive for safety purposes.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base
from cupid_api.modules.safety.domain.vocabulary import (
    BlockSource,
    BlockStatus,
    RestrictionKind,
    RestrictionStatus,
    SafetyEventKind,
    sql_in,
)

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")


class UserBlockModel(Base):
    """A personal block: one row per (blocker, blocked) episode; `lifted` rows are history."""

    __tablename__ = "user_blocks"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    blocker_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    blocked_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="active")
    source: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    lifted_at: Mapped[datetime | None] = mapped_column(_TZ)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)

    __table_args__ = (
        sa.CheckConstraint("blocker_id <> blocked_id", name="not_self"),
        sa.CheckConstraint(f"status IN ({sql_in(BlockStatus)})", name="status"),
        sa.CheckConstraint(f"source IN ({sql_in(BlockSource)})", name="source"),
        sa.CheckConstraint("(status = 'active') = (lifted_at IS NULL)", name="lifted_has_date"),
        # At most ONE active block per direction (idempotency + concurrency guard).
        sa.Index(
            "uq_user_blocks_active",
            "blocker_id",
            "blocked_id",
            unique=True,
            postgresql_where=sa.text("status = 'active'"),
        ),
        # Reverse lookups ("is X blocked by anyone I deal with?") and cool-down checks.
        sa.Index("ix_user_blocks_blocked", "blocked_id", "blocker_id"),
        sa.Index("ix_user_blocks_blocker_created", "blocker_id", "created_at"),
    )


class AccountRestrictionModel(Base):
    """A restriction in force on an account. In force ⇔ status='active' AND starts_at <= now AND
    (ends_at IS NULL OR ends_at > now): expiry never depends on a periodic job."""

    __tablename__ = "account_restrictions"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="active")
    starts_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(_TZ)
    # Opaque reference to the measure that created it (moderation_actions.id); no FK: safety
    # never depends on the moderation module.
    origin_ref: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    preventive: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default="false")
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    revoked_at: Mapped[datetime | None] = mapped_column(_TZ)
    # Effects (listeners) applied for the current state; reconcile re-runs them after expiry.
    settled_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({sql_in(RestrictionKind)})", name="kind"),
        sa.CheckConstraint(f"status IN ({sql_in(RestrictionStatus)})", name="status"),
        sa.CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="window"),
        sa.CheckConstraint("status <> 'revoked' OR revoked_at IS NOT NULL", name="revoked_date"),
        sa.Index(
            "ix_account_restrictions_active",
            "account_id",
            postgresql_where=sa.text("status = 'active'"),
        ),
        sa.Index(
            "ix_account_restrictions_due",
            "ends_at",
            postgresql_where=sa.text("status = 'active' AND ends_at IS NOT NULL"),
        ),
        sa.Index("ix_account_restrictions_origin", "origin_ref"),
    )


class SafetyEventModel(Base):
    """Transactional outbox (ids only): consumers (chat, notifications) arrive in later phases."""

    __tablename__ = "safety_events"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=False), primary_key=True)
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    account_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    other_account_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    occurred_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({sql_in(SafetyEventKind)})", name="kind"),
        sa.Index("ix_safety_events_occurred", "occurred_at"),
        sa.Index("ix_safety_events_account", "account_id"),
    )
