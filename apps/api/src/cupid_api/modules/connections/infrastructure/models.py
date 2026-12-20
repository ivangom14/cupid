"""SQLAlchemy models of the connections module (mirror migration 0007_connections; contract 07 §4;
`uq_matches_id_members` added by 0009_chat).

Only `connections` writes these tables. They never hold profile copies: people are referenced by
account id and projected live. Lock order of the module: opportunity row -> participant rows ->
match row -> `matchmaking_pairs` row (through `matchmaking.application.connection_hooks`).
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")

OPPORTUNITY_STATUSES_SQL = "'open', 'matched', 'closed'"
CLOSE_REASONS_SQL = "'expired', 'declined', 'invalidated'"
PARTICIPANT_STATES_SQL = "'pending', 'interested', 'declined'"
MATCH_STATUSES_SQL = "'active', 'ended', 'restricted', 'unavailable'"
MATCH_END_REASONS_SQL = (
    "'ended_by_participant', 'consent_withdrawn', 'account_deleted', 'safety', 'operator'"
)
OPERATION_KINDS_SQL = "'decide', 'undo', 'withdraw', 'recover', 'end_match'"
EVENT_KINDS_SQL = (
    "'recommendation_created', 'decision_recorded', 'recommendation_expired',"
    " 'recommendation_invalidated', 'match_created', 'match_ended', 'match_unavailable',"
    " 'contribution_recorded'"
)
DECISIONS_SQL = "'fit', 'no_fit'"


class OpportunityModel(Base):
    """The SHARED recommendation of one pair in one supported evaluation cycle (ADR 0019 §1)."""

    __tablename__ = "connection_opportunities"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    # NULL once the matchmaking pair is gone (a member was deleted); the row then only survives
    # when it became a match (historical fact; ADR 0020 §9).
    pair_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("matchmaking_pairs.id", ondelete="SET NULL")
    )
    account_low: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    account_high: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    cycle: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="open")
    close_reason: Mapped[str | None] = mapped_column(sa.Text)
    invalid_reason: Mapped[str | None] = mapped_column(sa.Text)  # internal detail, never exposed
    rules_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    attribution_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    support_policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    support_valid_count: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    support_fits: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    supported_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    available_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(_TZ)
    matched_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint("account_low < account_high", name="canonical_order"),
        sa.CheckConstraint("cycle >= 1", name="cycle"),
        sa.CheckConstraint(f"status IN ({OPPORTUNITY_STATUSES_SQL})", name="status"),
        sa.CheckConstraint(
            f"close_reason IS NULL OR close_reason IN ({CLOSE_REASONS_SQL})", name="close_reason"
        ),
        sa.CheckConstraint(
            "(status = 'closed') = (close_reason IS NOT NULL AND closed_at IS NOT NULL)",
            name="closed_has_reason",
        ),
        sa.CheckConstraint("(status = 'matched') = (matched_at IS NOT NULL)", name="matched_at"),
        sa.CheckConstraint(
            "support_valid_count >= 1 AND support_fits >= 0"
            " AND support_fits <= support_valid_count",
            name="support_snapshot",
        ),
        sa.CheckConstraint("expires_at > available_at", name="expiry"),
        # Idempotent generation: one opportunity per pair and supported cycle.
        sa.UniqueConstraint("pair_id", "cycle", name="uq_connection_opportunities_pair_cycle"),
        # At most ONE live opportunity for the same two people.
        sa.Index(
            "uq_connection_opportunities_open_members",
            "account_low",
            "account_high",
            unique=True,
            postgresql_where=sa.text("status = 'open'"),
        ),
        sa.Index("ix_connection_opportunities_members", "account_low", "account_high"),
        sa.Index("ix_connection_opportunities_account_high", "account_high"),
        sa.Index(
            "ix_connection_opportunities_expires_open",
            "expires_at",
            postgresql_where=sa.text("status = 'open'"),
        ),
    )


class ParticipantModel(Base):
    """One person's INDIVIDUAL decision on a shared opportunity. `id` is the public handle of the
    recommendation for that person (never the opportunity id, never the other person's)."""

    __tablename__ = "connection_participants"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("connection_opportunities.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    other_account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    state: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="pending")
    delivered_at: Mapped[datetime | None] = mapped_column(_TZ)
    viewed_at: Mapped[datetime | None] = mapped_column(_TZ)
    decided_at: Mapped[datetime | None] = mapped_column(_TZ)
    # How many undo/withdraw/recover were applied (ADR 0020 §4) and how many were recoveries.
    reversals: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, server_default="0")
    recoveries: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"state IN ({PARTICIPANT_STATES_SQL})", name="state"),
        sa.CheckConstraint("account_id <> other_account_id", name="not_self"),
        sa.CheckConstraint("(state = 'pending') = (decided_at IS NULL)", name="decided_at"),
        sa.CheckConstraint("reversals >= 0 AND recoveries >= 0", name="counters"),
        sa.UniqueConstraint(
            "opportunity_id", "account_id", name="uq_connection_participants_opportunity_account"
        ),
        sa.Index(
            "ix_connection_participants_account", "account_id", "state", sa.text("created_at DESC")
        ),
        sa.Index("ix_connection_participants_other", "other_account_id"),
    )


class MatchModel(Base):
    """A connection created ONLY by mutual acceptance (ADR 0020 §3). One per pair of people,
    forever (`UNIQUE (account_low, account_high)`, ended ones included)."""

    __tablename__ = "matches"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    account_low: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    account_high: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    pair_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("matchmaking_pairs.id", ondelete="SET NULL")
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("connection_opportunities.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="active")
    end_reason: Mapped[str | None] = mapped_column(sa.Text)
    # Audit / Phase 8 only: NEVER returned by any route.
    ended_by: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    ended_at: Mapped[datetime | None] = mapped_column(_TZ)
    low_celebrated_at: Mapped[datetime | None] = mapped_column(_TZ)
    high_celebrated_at: Mapped[datetime | None] = mapped_column(_TZ)
    rules_version: Mapped[str] = mapped_column(sa.Text, nullable=False)

    __table_args__ = (
        sa.CheckConstraint("account_low < account_high", name="canonical_order"),
        sa.CheckConstraint(f"status IN ({MATCH_STATUSES_SQL})", name="status"),
        sa.CheckConstraint(
            f"end_reason IS NULL OR end_reason IN ({MATCH_END_REASONS_SQL})", name="end_reason"
        ),
        sa.CheckConstraint(
            "(status = 'active') = (ended_at IS NULL AND end_reason IS NULL)",
            name="active_not_ended",
        ),
        sa.UniqueConstraint("account_low", "account_high", name="uq_matches_members"),
        # Target of the composite FK of `chat_conversations` (Phase 9): its members ARE the match's.
        sa.UniqueConstraint("id", "account_low", "account_high", name="uq_matches_id_members"),
        sa.UniqueConstraint("opportunity_id", name="uq_matches_opportunity"),
        sa.Index("ix_matches_account_high", "account_high"),
        sa.Index(
            "ix_matches_low_active",
            "account_low",
            sa.text("created_at DESC"),
            postgresql_where=sa.text("status = 'active'"),
        ),
        sa.Index(
            "ix_matches_high_active",
            "account_high",
            sa.text("created_at DESC"),
            postgresql_where=sa.text("status = 'active'"),
        ),
    )


class EvidenceModel(Base):
    """Attribution `attr-1` (ADR 0019 §7): the VALID votes of the supported cycle, referenced (not
    copied) when the opportunity was created. One row per Cupid and opportunity."""

    __tablename__ = "connection_evidence"

    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid,
        sa.ForeignKey("connection_opportunities.id", ondelete="CASCADE"),
        primary_key=True,
    )
    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("evaluations.id", ondelete="CASCADE"), primary_key=True
    )
    cupid_account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    decision: Mapped[str] = mapped_column(sa.Text, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"decision IN ({DECISIONS_SQL})", name="decision"),
        sa.UniqueConstraint(
            "opportunity_id", "cupid_account_id", name="uq_connection_evidence_opportunity_cupid"
        ),
        sa.Index("ix_connection_evidence_cupid", "cupid_account_id", "decision"),
    )


class OperationModel(Base):
    """Idempotency of every state-changing call (ADR 0020 §2). Purged after 30 days."""

    __tablename__ = "connection_operations"

    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    operation_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True)
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    request_key: Mapped[str] = mapped_column(sa.Text, nullable=False)  # e.g. 'interested'
    result_state: Mapped[str] = mapped_column(sa.Text, nullable=False)
    match_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({OPERATION_KINDS_SQL})", name="kind"),
        sa.Index("ix_connection_operations_created", "created_at"),
    )


class EventModel(Base):
    """Minimal transactional outbox (ADR 0020 §8): ids and kind only, no personal data."""

    __tablename__ = "connection_events"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    match_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    occurred_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({EVENT_KINDS_SQL})", name="kind"),
        sa.CheckConstraint(
            "opportunity_id IS NOT NULL OR match_id IS NOT NULL", name="has_subject"
        ),
        sa.Index("ix_connection_events_occurred", "occurred_at"),
    )
