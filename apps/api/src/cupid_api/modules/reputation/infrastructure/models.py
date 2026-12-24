"""SQLAlchemy models of the reputation module (mirror migrations 0010_reputation and
0011_rewards; contract 10 §2.1 and contract 11 §2.1).

Only `reputation` writes these tables. The score and the mean are internal and never leave the
API. No table holds names, message content or the ids of other people: feedback is stored by side,
the ledger only codes.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base
from cupid_api.modules.reputation.domain.rewards import RewardRevokeReason
from cupid_api.modules.reputation.domain.spotlight import SpotlightSection
from cupid_api.modules.reputation.domain.vocabulary import (
    AnomalyKind,
    Feedback,
    LedgerKind,
    RevokeReason,
    Tier,
    sql_in,
)

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")
_SCORE = sa.Numeric(9, 6)

SOURCES_SQL = (
    "'connection_events', 'chat_activity', 'evaluation_invalidations', 'sweep', 'purge',"
    " 'spotlight', 'reward_expiry'"
)
TIERS_SQL = sql_in(Tier)
FEEDBACK_SQL = sql_in(Feedback)
ANOMALIES_SQL = sql_in(AnomalyKind)
LEDGER_SQL = sql_in(LedgerKind)
REVOKE_SQL = sql_in(RevokeReason)
REWARD_REVOKE_SQL = sql_in(RewardRevokeReason)
SECTIONS_SQL = sql_in(SpotlightSection)


def _account_fk() -> sa.ForeignKey:
    return sa.ForeignKey("accounts.id", ondelete="CASCADE")


def _counter() -> Mapped[int]:
    return mapped_column(sa.Integer, nullable=False, server_default="0")


class CupidReputationModel(Base):
    __tablename__ = "cupid_reputation"

    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), primary_key=True)
    handle: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False, default=uuid.uuid4)
    level: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, server_default="1")
    level_since: Mapped[datetime | None] = mapped_column(_TZ)
    below_since: Mapped[datetime | None] = mapped_column(_TZ)
    sustained_since: Mapped[datetime | None] = mapped_column(_TZ)
    score: Mapped[Decimal] = mapped_column(_SCORE, nullable=False, server_default="0")
    mean: Mapped[Decimal] = mapped_column(_SCORE, nullable=False, server_default="0")
    tier: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="building")
    band: Mapped[int] = _counter()
    band_since: Mapped[datetime | None] = mapped_column(_TZ)
    recommendations: Mapped[int] = _counter()
    resolved: Mapped[int] = _counter()
    connections: Mapped[int] = _counter()
    reciprocal: Mapped[int] = _counter()
    mutual_feedback: Mapped[int] = _counter()
    months: Mapped[int] = _counter()
    early_connections: Mapped[int] = _counter()
    last_connection_at: Mapped[datetime | None] = mapped_column(_TZ)
    frozen: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.false())
    on_hold: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.false())
    ranking_opt_in: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )
    opted_in_at: Mapped[datetime | None] = mapped_column(_TZ)
    spotlight_opt_in: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )
    spotlight_opted_in_at: Mapped[datetime | None] = mapped_column(_TZ)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    catalog_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    computed_at: Mapped[datetime | None] = mapped_column(_TZ)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint("level BETWEEN 1 AND 6", name="level"),
        sa.CheckConstraint("score BETWEEN 0 AND 1 AND mean BETWEEN 0 AND 1", name="score"),
        sa.CheckConstraint(f"tier IN ({TIERS_SQL})", name="tier"),
        sa.CheckConstraint(
            "band >= 0 AND recommendations >= 0 AND resolved >= 0 AND connections >= 0"
            " AND reciprocal >= 0 AND mutual_feedback >= 0 AND months >= 0"
            " AND early_connections >= 0 AND connections <= resolved",
            name="counters",
        ),
        sa.UniqueConstraint("handle", name="uq_cupid_reputation_handle"),
    )


class BadgeModel(Base):
    __tablename__ = "reputation_badges"

    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), primary_key=True)
    badge_id: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    granted_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    catalog_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(_TZ)
    revoke_reason: Mapped[str | None] = mapped_column(sa.Text)
    revoked_by: Mapped[str | None] = mapped_column(sa.Text)  # operator text, never PII

    __table_args__ = (
        sa.CheckConstraint(
            f"revoke_reason IS NULL OR revoke_reason IN ({REVOKE_SQL})", name="revoke_reason"
        ),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoke_reason IS NULL)", name="revoked_has_reason"
        ),
    )


class FeedbackModel(Base):
    __tablename__ = "reputation_feedback"

    match_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True
    )
    side: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    value: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)

    __table_args__ = (
        sa.CheckConstraint("side IN ('low', 'high')", name="side"),
        sa.CheckConstraint(f"value IN ({FEEDBACK_SQL})", name="value"),
    )


class AnomalyModel(Base):
    __tablename__ = "reputation_anomalies"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), nullable=False)
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    opportunity_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="open")
    detected_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    dismissed_at: Mapped[datetime | None] = mapped_column(_TZ)
    dismissed_by: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({ANOMALIES_SQL})", name="kind"),
        sa.CheckConstraint("status IN ('open', 'dismissed')", name="status"),
        sa.UniqueConstraint(
            "account_id", "kind", "opportunity_id", name="uq_reputation_anomalies_subject"
        ),
    )


class DirtyModel(Base):
    __tablename__ = "reputation_dirty"

    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), primary_key=True)
    reason: Mapped[str] = mapped_column(sa.Text, nullable=False)
    marked_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)

    __table_args__ = (sa.Index("ix_reputation_dirty_marked", "marked_at"),)


class CursorModel(Base):
    __tablename__ = "reputation_cursors"

    source: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    position: Mapped[int] = mapped_column(sa.BigInteger, nullable=False, server_default="0")
    position_at: Mapped[datetime | None] = mapped_column(_TZ)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (sa.CheckConstraint(f"source IN ({SOURCES_SQL})", name="source"),)


class SnapshotModel(Base):
    __tablename__ = "reputation_snapshots"

    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), primary_key=True)
    day: Mapped[date] = mapped_column(sa.Date, primary_key=True)
    level: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    tier: Mapped[str] = mapped_column(sa.Text, nullable=False)
    band: Mapped[int] = mapped_column(sa.Integer, nullable=False)


class LedgerModel(Base):
    """Insert-only (a trigger forbids UPDATE); DELETE only by the retention purge."""

    __tablename__ = "reputation_ledger"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), nullable=False)
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )
    actor: Mapped[str] = mapped_column(sa.Text, nullable=False)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({LEDGER_SQL})", name="kind"),
        sa.Index("ix_reputation_ledger_account", "account_id", "occurred_at"),
        sa.Index("ix_reputation_ledger_occurred", "occurred_at"),
    )


class RankingRunModel(Base):
    __tablename__ = "reputation_ranking_runs"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    generated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    eligible: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    available: Mapped[bool] = mapped_column(sa.Boolean, nullable=False)

    __table_args__ = (sa.Index("ix_reputation_ranking_runs_generated", "generated_at"),)


class RankingEntryModel(Base):
    __tablename__ = "reputation_ranking_entries"

    run_id: Mapped[int] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey("reputation_ranking_runs.id", ondelete="CASCADE"),
        primary_key=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), primary_key=True)
    position: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    handle: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    band: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    band_since: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    level: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    tier: Mapped[str] = mapped_column(sa.Text, nullable=False)
    featured: Mapped[list[str]] = mapped_column(
        ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'::text[]")
    )
    previous_position: Mapped[int | None] = mapped_column(sa.Integer)
    is_new: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.false())

    __table_args__ = (
        sa.CheckConstraint("position >= 1", name="position"),
        sa.Index("ix_reputation_ranking_entries_order", "run_id", "position", "handle"),
        sa.Index("ix_reputation_ranking_entries_account", "account_id"),
    )


class RewardModel(Base):
    """One grant of a reward (Phase 11). The state is computed on read, never stored."""

    __tablename__ = "reputation_rewards"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), nullable=False)
    reward_id: Mapped[str] = mapped_column(sa.Text, nullable=False)
    occurrence: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="once")
    unlocked_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    starts_at: Mapped[datetime | None] = mapped_column(_TZ)
    ends_at: Mapped[datetime | None] = mapped_column(_TZ)
    expired_at: Mapped[datetime | None] = mapped_column(_TZ)  # set by the loop (ledger)
    seen_at: Mapped[datetime | None] = mapped_column(_TZ)
    revoked_at: Mapped[datetime | None] = mapped_column(_TZ)
    revoke_reason: Mapped[str | None] = mapped_column(sa.Text)
    revoked_by: Mapped[str | None] = mapped_column(sa.Text)  # operator text, never PII
    catalog_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.UniqueConstraint(
            "account_id", "reward_id", "occurrence", name="uq_reputation_rewards_occurrence"
        ),
        sa.CheckConstraint(
            f"revoke_reason IS NULL OR revoke_reason IN ({REWARD_REVOKE_SQL})",
            name="revoke_reason",
        ),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoke_reason IS NULL)", name="revoked_has_reason"
        ),
        sa.CheckConstraint(
            "ends_at IS NULL OR (starts_at IS NOT NULL AND ends_at > starts_at)", name="window"
        ),
        sa.Index("ix_reputation_rewards_account", "account_id", sa.text("unlocked_at DESC"), "id"),
        sa.Index(
            "ix_reputation_rewards_window",
            "reward_id",
            "ends_at",
            postgresql_where=sa.text("revoked_at IS NULL AND ends_at IS NOT NULL"),
        ),
        sa.Index(
            "ix_reputation_rewards_expiring",
            "ends_at",
            postgresql_where=sa.text(
                "expired_at IS NULL AND revoked_at IS NULL AND ends_at IS NOT NULL"
            ),
        ),
    )


class SpotlightRunModel(Base):
    __tablename__ = "reputation_spotlight_runs"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    generated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    catalog_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    candidates: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    featured: Mapped[int] = mapped_column(sa.Integer, nullable=False)

    __table_args__ = (sa.Index("ix_reputation_spotlight_runs_generated", "generated_at"),)


class SpotlightEntryModel(Base):
    """The exposure history: who appeared, when and where (never who saw whom)."""

    __tablename__ = "reputation_spotlight_entries"

    run_id: Mapped[int] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey("reputation_spotlight_runs.id", ondelete="CASCADE"),
        primary_key=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, _account_fk(), primary_key=True)
    section: Mapped[str] = mapped_column(sa.Text, nullable=False)
    slot: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    handle: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    level: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)

    __table_args__ = (
        sa.CheckConstraint(f"section IN ({SECTIONS_SQL})", name="section"),
        sa.CheckConstraint("slot >= 1", name="slot"),
        sa.Index("ix_reputation_spotlight_entries_order", "run_id", "section", "slot"),
        sa.Index("ix_reputation_spotlight_entries_account", "account_id", "run_id"),
    )
