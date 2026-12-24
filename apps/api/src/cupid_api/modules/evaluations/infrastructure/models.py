"""SQLAlchemy models of the evaluations module (mirror migration 0006_evaluations; contract §4).

A vote is immutable: only `status`/`invalid_*` (authorised invalidation, account deletion) and the
detachment columns ever change. Only `evaluations` writes these tables.
"""

import uuid
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")
_EMPTY = sa.text("'{}'::text[]")

DECISIONS_SQL = "'fit', 'no_fit'"
VOTE_STATUSES_SQL = "'valid', 'invalidated'"
SUPPORT_STATES_SQL = "'pending', 'collecting', 'supported', 'not_supported', 'inconclusive'"
CYCLE_STATUSES_SQL = "'open', 'superseded', 'expired'"
POLICY_KINDS_SQL = "'support', 'cycle', 'abuse'"
SIGNAL_KINDS_SQL = (
    "'fast_vote', 'burst', 'new_account', 'extreme_ratio', 'daily_cap_hit',"
    " 'conflict_attempt', 'op_reuse_attempt'"
)
AUDIT_ACTIONS_SQL = "'invalidate', 'reconcile_fix', 'policy_activated', 'new_cycle'"


class EvaluationModel(Base):
    __tablename__ = "evaluations"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    operation_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    # NULL only for an anonymised (deleted) Cupid: such a vote is always `invalidated`.
    cupid_account_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    # pair_id, member_low, member_high and assignment_id go NULL together when the pair (a
    # candidate was deleted) or the assignment disappears: the vote is DETACHED from the people.
    pair_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    member_low: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    member_high: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    cycle: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    decision: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    assignment_delivered_at: Mapped[datetime | None] = mapped_column(_TZ)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    cycle_policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    engine_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="valid")
    invalid_reason: Mapped[str | None] = mapped_column(sa.Text)
    invalidated_at: Mapped[datetime | None] = mapped_column(_TZ)
    invalidated_by: Mapped[str | None] = mapped_column(sa.Text)
    detached_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(f"decision IN ({DECISIONS_SQL})", name="decision"),
        sa.CheckConstraint(f"status IN ({VOTE_STATUSES_SQL})", name="status"),
        sa.CheckConstraint("cycle >= 1", name="cycle"),
        sa.CheckConstraint(
            "(status = 'valid') = (invalid_reason IS NULL)", name="reason_iff_invalid"
        ),
        sa.CheckConstraint(
            "(status = 'valid') = (invalidated_at IS NULL)", name="invalidated_at_iff_invalid"
        ),
        sa.CheckConstraint(
            "cupid_account_id IS NOT NULL OR status = 'invalidated'", name="anonymous_is_invalid"
        ),
        # A Cupid never evaluates a pair they belong to, not even by direct SQL.
        sa.CheckConstraint(
            "cupid_account_id NOT IN (member_low, member_high)", name="no_self_evaluation"
        ),
        # A vote that points at a pair must name its assignment and both members: the composite
        # foreign keys skip any row with a NULL column (MATCH SIMPLE), so without this a forged row
        # could attach a vote to a pair without an assignment and dodge `no_self_evaluation`.
        sa.CheckConstraint(
            "pair_id IS NULL OR (assignment_id IS NOT NULL AND member_low IS NOT NULL"
            " AND member_high IS NOT NULL)",
            name="pair_needs_assignment",
        ),
        sa.ForeignKeyConstraint(
            ["cupid_account_id"],
            ["accounts.id"],
            name="fk_evaluations_cupid_account_id_accounts",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id", "pair_id", "cupid_account_id", "cycle"],
            [
                "matchmaking_assignments.id",
                "matchmaking_assignments.pair_id",
                "matchmaking_assignments.cupid_account_id",
                "matchmaking_assignments.evaluation_cycle",
            ],
            name="fk_evaluations_assignment_id_matchmaking_assignments",
            ondelete="SET NULL (assignment_id, pair_id)",
        ),
        sa.ForeignKeyConstraint(
            ["pair_id", "member_low", "member_high"],
            [
                "matchmaking_pairs.id",
                "matchmaking_pairs.account_low",
                "matchmaking_pairs.account_high",
            ],
            name="fk_evaluations_pair_id_matchmaking_pairs",
            ondelete="SET NULL (pair_id, member_low, member_high)",
        ),
        sa.UniqueConstraint("cupid_account_id", "operation_id", name="uq_evaluations_operation"),
        sa.UniqueConstraint("assignment_id", name="uq_evaluations_assignment"),
        sa.UniqueConstraint(
            "pair_id", "cupid_account_id", "cycle", name="uq_evaluations_pair_cupid_cycle"
        ),
        sa.Index(
            "ix_evaluations_cupid_created",
            "cupid_account_id",
            sa.text("created_at DESC"),
            sa.text("id DESC"),
        ),
        sa.Index(
            "ix_evaluations_pair_cycle_valid",
            "pair_id",
            "cycle",
            postgresql_where=sa.text("status = 'valid'"),
        ),
        sa.Index(
            "ix_evaluations_undetached",
            "id",
            postgresql_where=sa.text("pair_id IS NULL AND detached_at IS NULL"),
        ),
        sa.Index(  # reputation capture cursor (migration 0010)
            "ix_evaluations_invalidated",
            "invalidated_at",
            postgresql_where=sa.text("invalidated_at IS NOT NULL"),
        ),
    )


class PairCycleModel(Base):
    """Aggregate of ONE pair in ONE evaluation cycle (one row per cycle; ADR 0017 §6)."""

    __tablename__ = "evaluation_pair_cycles"

    pair_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("matchmaking_pairs.id", ondelete="CASCADE"), primary_key=True
    )
    cycle: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="open")
    support_state: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="pending")
    fits: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    no_fits: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    valid_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    distinct_cupids: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    confidence: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, server_default="0")
    first_vote_at: Mapped[datetime | None] = mapped_column(_TZ)
    last_vote_at: Mapped[datetime | None] = mapped_column(_TZ)
    supported_at: Mapped[datetime | None] = mapped_column(_TZ)
    decided_at: Mapped[datetime | None] = mapped_column(_TZ)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    cycle_policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    opened_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    closed_at: Mapped[datetime | None] = mapped_column(_TZ)
    close_reason: Mapped[str | None] = mapped_column(sa.Text)
    baseline_low: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    baseline_high: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    material_change_at: Mapped[datetime | None] = mapped_column(_TZ)
    material_change_reasons: Mapped[list[str]] = mapped_column(
        ARRAY(sa.Text), nullable=False, server_default=_EMPTY
    )

    __table_args__ = (
        sa.CheckConstraint(f"status IN ({CYCLE_STATUSES_SQL})", name="status"),
        sa.CheckConstraint(f"support_state IN ({SUPPORT_STATES_SQL})", name="support_state"),
        sa.CheckConstraint("cycle >= 1", name="cycle"),
        sa.CheckConstraint("fits >= 0 AND no_fits >= 0 AND distinct_cupids >= 0", name="counters"),
        sa.CheckConstraint("valid_count = fits + no_fits", name="valid_count"),
        sa.CheckConstraint("confidence BETWEEN 0 AND 1000", name="confidence"),
        sa.Index(
            "ix_evaluation_pair_cycles_state_open",
            "support_state",
            postgresql_where=sa.text("status = 'open'"),
        ),
        sa.Index(
            "ix_evaluation_pair_cycles_material_change",
            "material_change_at",
            postgresql_where=sa.text("material_change_at IS NOT NULL AND status = 'open'"),
        ),
    )


class CupidDailyModel(Base):
    """A Cupid's evaluations per UTC day (activity screen and the daily cap)."""

    __tablename__ = "evaluation_cupid_daily"

    cupid_account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(sa.Date, primary_key=True)
    fits: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    no_fits: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    last_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (sa.CheckConstraint("fits >= 0 AND no_fits >= 0", name="counters"),)


class PolicyModel(Base):
    """Every activated policy version with its SHA-256 (auditable; same version = same content)."""

    __tablename__ = "evaluation_policies"

    version: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    policy: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    sha256: Mapped[str] = mapped_column(sa.Text, nullable=False)
    first_activated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    last_activated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (sa.CheckConstraint(f"kind IN ({POLICY_KINDS_SQL})", name="kind"),)


class SignalModel(Base):
    """Anti-abuse signals: recorded for an operator, NEVER used to block or invalidate."""

    __tablename__ = "evaluation_signals"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    cupid_account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    evaluation_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("evaluations.id", ondelete="SET NULL")
    )
    detail: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({SIGNAL_KINDS_SQL})", name="kind"),
        sa.Index("ix_evaluation_signals_cupid_created", "cupid_account_id", "created_at"),
    )


class AuditModel(Base):
    """Operator and system actions on evaluations (invalidations, reconcile fixes, new cycles)."""

    __tablename__ = "evaluation_audit"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    actor: Mapped[str] = mapped_column(sa.Text, nullable=False)
    action: Mapped[str] = mapped_column(sa.Text, nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )

    __table_args__ = (
        sa.CheckConstraint(f"action IN ({AUDIT_ACTIONS_SQL})", name="action"),
        sa.Index("ix_evaluation_audit_at", "at"),
    )
