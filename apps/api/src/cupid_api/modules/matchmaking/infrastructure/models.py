"""SQLAlchemy models of the matchmaking module (mirror migration 0005_matchmaking; contract §5).

`matchmaking_candidates` is an INTERNAL projection of seeking people (gender, birth date,
preferences, locality): never exposed by any API. Only matchmaking writes these tables.
"""

import uuid
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base
from cupid_api.modules.profiles.infrastructure.models import GENDERS_SQL, Geography

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")
_EMPTY = sa.text("'{}'::text[]")

PAIR_STATUSES_SQL = "'active', 'invalidated'"
ASSIGNMENT_STATUSES_SQL = (
    "'assigned', 'viewed', 'expired', 'invalidated', 'released', 'withdrawn', 'completed'"
)
OPEN_STATUSES_SQL = "'assigned', 'viewed'"
RECOMMENDATION_LOCKS_SQL = "'recommended', 'matched', 'declined'"
BUCKETS_SQL = "'affinity', 'moderate', 'explore', 'exposure'"


class CandidateModel(Base):
    __tablename__ = "matchmaking_candidates"

    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    gender: Mapped[str] = mapped_column(sa.Text, nullable=False)
    birth_date: Mapped[date] = mapped_column(sa.Date, nullable=False)
    any_gender: Mapped[bool] = mapped_column(sa.Boolean, nullable=False)
    accepted_genders: Mapped[list[str]] = mapped_column(
        ARRAY(sa.Text), nullable=False, server_default=_EMPTY
    )
    age_min: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    age_max: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    max_distance_km: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    locality_id: Mapped[str] = mapped_column(
        sa.Text, sa.ForeignKey("localities.id", ondelete="RESTRICT"), nullable=False
    )
    location: Mapped[Any] = mapped_column(Geography, nullable=False)
    interests: Mapped[list[str]] = mapped_column(
        ARRAY(sa.Text), nullable=False, server_default=_EMPTY
    )
    lifestyle: Mapped[list[str]] = mapped_column(
        ARRAY(sa.Text), nullable=False, server_default=_EMPTY
    )
    traits: Mapped[list[str]] = mapped_column(ARRAY(sa.Text), nullable=False, server_default=_EMPTY)
    profile_version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    preferences_version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    active_pair_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    last_found_count: Mapped[int | None] = mapped_column(sa.Integer)
    scan_cursor: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    joined_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    last_seeded_at: Mapped[datetime | None] = mapped_column(_TZ)
    refreshed_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"gender IN ({GENDERS_SQL})", name="gender"),
        sa.CheckConstraint(
            f"accepted_genders <@ ARRAY[{GENDERS_SQL}]::text[]", name="accepted_genders"
        ),
        sa.CheckConstraint(
            "NOT (any_gender AND cardinality(accepted_genders) > 0)", name="any_gender"
        ),
        sa.CheckConstraint("age_min >= 18 AND age_min <= age_max AND age_max <= 99", name="age"),
        sa.CheckConstraint("max_distance_km BETWEEN 1 AND 300", name="distance"),
        sa.CheckConstraint("active_pair_count >= 0", name="active_pair_count"),
        sa.Index("ix_matchmaking_candidates_location", "location", postgresql_using="gist"),
        sa.Index("ix_matchmaking_candidates_gender_birth", "gender", "birth_date"),
        sa.Index(
            "ix_matchmaking_candidates_accepted_genders",
            "accepted_genders",
            postgresql_using="gin",
        ),
        sa.Index(
            "ix_matchmaking_candidates_seed_order",
            "active_pair_count",
            sa.text("last_seeded_at NULLS FIRST"),
        ),
        sa.Index("ix_matchmaking_candidates_refreshed_at", "refreshed_at"),
    )


class PairModel(Base):
    __tablename__ = "matchmaking_pairs"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    account_low: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    account_high: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="active")
    invalid_reason: Mapped[str | None] = mapped_column(sa.Text)
    bucket: Mapped[str] = mapped_column(sa.Text, nullable=False)
    score: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    score_components: Mapped[dict[str, int]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )
    engine_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    revision: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    low_profile_version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    high_profile_version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    low_preferences_version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    high_preferences_version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    assigned_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    viewed_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    last_assigned_at: Mapped[datetime | None] = mapped_column(_TZ)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    invalidated_at: Mapped[datetime | None] = mapped_column(_TZ)
    last_validated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    # Phase 6 (ADR 0017/0018): written ONLY through `application/evaluation_hooks.py`.
    evaluation_cycle: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    evaluation_open: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.true()
    )
    evaluation_priority: Mapped[int] = mapped_column(
        sa.SmallInteger, nullable=False, server_default="0"
    )
    # Phase 7 (ADR 0019 §3): written ONLY through `application/connection_hooks.py`. Non-NULL ⇒
    # the pair is neither assigned to Cupids nor opens new evaluation cycles.
    recommendation_lock: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        sa.CheckConstraint("account_low < account_high", name="canonical_order"),
        sa.CheckConstraint("evaluation_cycle >= 1", name="evaluation_cycle"),
        sa.CheckConstraint("evaluation_priority BETWEEN 0 AND 3", name="evaluation_priority"),
        sa.CheckConstraint(
            f"recommendation_lock IS NULL OR recommendation_lock IN ({RECOMMENDATION_LOCKS_SQL})",
            name="recommendation_lock",
        ),
        # Target of the composite FK of `evaluations` (a vote can only name the real members).
        sa.UniqueConstraint(
            "id", "account_low", "account_high", name="uq_matchmaking_pairs_id_members"
        ),
        sa.CheckConstraint(f"status IN ({PAIR_STATUSES_SQL})", name="status"),
        sa.CheckConstraint(f"bucket IN ({BUCKETS_SQL})", name="bucket"),
        sa.CheckConstraint("score BETWEEN 0 AND 1000", name="score"),
        sa.CheckConstraint("revision >= 1", name="revision"),
        sa.CheckConstraint("assigned_count >= 0 AND viewed_count >= 0", name="counters"),
        sa.CheckConstraint(
            "status <> 'invalidated' OR invalid_reason IS NOT NULL", name="invalid_has_reason"
        ),
        sa.UniqueConstraint("account_low", "account_high", name="uq_matchmaking_pairs_members"),
        sa.Index("ix_matchmaking_pairs_account_high", "account_high"),
        sa.Index(
            "ix_matchmaking_pairs_selection",
            "assigned_count",
            sa.text("score DESC"),
            postgresql_where=sa.text("status = 'active' AND evaluation_open"),
        ),
        # Pairs that already have evaluations in progress (priority > 0), so they reach the
        # selection window even when many fresh pairs have fewer assignments.
        sa.Index(
            "ix_matchmaking_pairs_priority",
            sa.text("evaluation_priority DESC"),
            "assigned_count",
            sa.text("score DESC"),
            postgresql_where=sa.text(
                "status = 'active' AND evaluation_open AND evaluation_priority > 0"
            ),
        ),
    )


class AssignmentModel(Base):
    __tablename__ = "matchmaking_assignments"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    pair_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("matchmaking_pairs.id", ondelete="CASCADE"), nullable=False
    )
    cupid_account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="assigned")
    pair_revision: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    engine_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(_TZ)
    viewed_at: Mapped[datetime | None] = mapped_column(_TZ)
    closed_at: Mapped[datetime | None] = mapped_column(_TZ)
    close_reason: Mapped[str | None] = mapped_column(sa.Text)
    # Phase 6: the evaluation cycle of the pair this assignment belongs to (ADR 0018).
    evaluation_cycle: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")

    __table_args__ = (
        sa.CheckConstraint(f"status IN ({ASSIGNMENT_STATUSES_SQL})", name="status"),
        sa.CheckConstraint("pair_revision >= 1", name="pair_revision"),
        sa.CheckConstraint("evaluation_cycle >= 1", name="evaluation_cycle"),
        sa.UniqueConstraint(
            "pair_id",
            "cupid_account_id",
            "evaluation_cycle",
            name="uq_matchmaking_assignments_pair_cupid",
        ),
        # Target of the composite FK of `evaluations` (a vote belongs to THAT assignment).
        sa.UniqueConstraint(
            "id",
            "pair_id",
            "cupid_account_id",
            "evaluation_cycle",
            name="uq_matchmaking_assignments_id_pair",
        ),
        sa.Index(
            "ix_matchmaking_assignments_cupid_open",
            "cupid_account_id",
            "assigned_at",
            postgresql_where=sa.text(f"status IN ({OPEN_STATUSES_SQL})"),
        ),
        sa.Index(
            "ix_matchmaking_assignments_pair_open",
            "pair_id",
            postgresql_where=sa.text(f"status IN ({OPEN_STATUSES_SQL})"),
        ),
        sa.Index(
            "ix_matchmaking_assignments_expires_open",
            "expires_at",
            postgresql_where=sa.text(f"status IN ({OPEN_STATUSES_SQL})"),
        ),
    )


class ExposureModel(Base):
    __tablename__ = "matchmaking_exposure"

    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    period_start: Mapped[date] = mapped_column(sa.Date, primary_key=True)
    assigned: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    viewed: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    last_assigned_at: Mapped[datetime | None] = mapped_column(_TZ)
    last_viewed_at: Mapped[datetime | None] = mapped_column(_TZ)
    # Phase 6: evaluations of pairs this person belongs to (a statistic; never shown per person).
    evaluated: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    last_evaluated_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint("assigned >= 0 AND viewed >= 0", name="counters"),
        sa.CheckConstraint("evaluated >= 0", name="evaluated"),
    )


class DevSyntheticAccountModel(Base):
    """Marks synthetic (development) accounts; production excludes them from the index."""

    __tablename__ = "dev_synthetic_accounts"

    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    dataset: Mapped[str] = mapped_column(sa.Text, nullable=False)
    seed: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
