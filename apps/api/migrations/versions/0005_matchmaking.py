"""matchmaking: candidate index, pairs, assignments, exposure, synthetic-account marks

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.types import UserDefinedType

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


class Geography(UserDefinedType):  # type: ignore[type-arg]
    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "geography(Point,4326)"


TZ = sa.DateTime(timezone=True)
NOW = sa.text("now()")
EMPTY = sa.text("'{}'::text[]")
GENDERS = "'woman', 'man', 'nonbinary', 'another'"
OPEN = "'assigned', 'viewed'"


def upgrade() -> None:
    # Phase 4 debt found by the Phase 5 benchmark: the self-referencing FK
    # `profile_photos.replaces_photo_id` (ON DELETE SET NULL) had no index, so deleting an
    # account scanned the whole table once per deleted photo.
    op.create_index(
        "ix_profile_photos_replaces_photo_id",
        "profile_photos",
        ["replaces_photo_id"],
        postgresql_where=sa.text("replaces_photo_id IS NOT NULL"),
    )
    op.create_table(
        "matchmaking_candidates",
        sa.Column(
            "account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("gender", sa.Text, nullable=False),
        sa.Column("birth_date", sa.Date, nullable=False),
        sa.Column("any_gender", sa.Boolean, nullable=False),
        sa.Column("accepted_genders", ARRAY(sa.Text), nullable=False, server_default=EMPTY),
        sa.Column("age_min", sa.SmallInteger, nullable=False),
        sa.Column("age_max", sa.SmallInteger, nullable=False),
        sa.Column("max_distance_km", sa.SmallInteger, nullable=False),
        sa.Column(
            "locality_id",
            sa.Text,
            sa.ForeignKey("localities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("location", Geography(), nullable=False),
        sa.Column("interests", ARRAY(sa.Text), nullable=False, server_default=EMPTY),
        sa.Column("lifestyle", ARRAY(sa.Text), nullable=False, server_default=EMPTY),
        sa.Column("traits", ARRAY(sa.Text), nullable=False, server_default=EMPTY),
        sa.Column("profile_version", sa.Integer, nullable=False),
        sa.Column("preferences_version", sa.Integer, nullable=False),
        sa.Column("active_pair_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_found_count", sa.Integer),
        sa.Column("scan_cursor", sa.Uuid),
        sa.Column("joined_at", TZ, nullable=False, server_default=NOW),
        sa.Column("last_seeded_at", TZ),
        sa.Column("refreshed_at", TZ, nullable=False, server_default=NOW),
        sa.CheckConstraint(f"gender IN ({GENDERS})", name="gender"),
        sa.CheckConstraint(
            f"accepted_genders <@ ARRAY[{GENDERS}]::text[]", name="accepted_genders"
        ),
        sa.CheckConstraint(
            "NOT (any_gender AND cardinality(accepted_genders) > 0)", name="any_gender"
        ),
        sa.CheckConstraint("age_min >= 18 AND age_min <= age_max AND age_max <= 99", name="age"),
        sa.CheckConstraint("max_distance_km BETWEEN 1 AND 300", name="distance"),
        sa.CheckConstraint("active_pair_count >= 0", name="active_pair_count"),
    )
    op.create_index(
        "ix_matchmaking_candidates_location",
        "matchmaking_candidates",
        ["location"],
        postgresql_using="gist",
    )
    op.create_index(
        "ix_matchmaking_candidates_gender_birth",
        "matchmaking_candidates",
        ["gender", "birth_date"],
    )
    op.create_index(
        "ix_matchmaking_candidates_accepted_genders",
        "matchmaking_candidates",
        ["accepted_genders"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_matchmaking_candidates_seed_order",
        "matchmaking_candidates",
        ["active_pair_count", sa.text("last_seeded_at NULLS FIRST")],
    )
    op.create_index(
        "ix_matchmaking_candidates_refreshed_at", "matchmaking_candidates", ["refreshed_at"]
    )

    op.create_table(
        "matchmaking_pairs",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "account_low", sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "account_high",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.Text, nullable=False, server_default="active"),
        sa.Column("invalid_reason", sa.Text),
        sa.Column("bucket", sa.Text, nullable=False),
        sa.Column("score", sa.SmallInteger, nullable=False),
        sa.Column("score_components", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("engine_version", sa.Text, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False, server_default="1"),
        sa.Column("low_profile_version", sa.Integer, nullable=False),
        sa.Column("high_profile_version", sa.Integer, nullable=False),
        sa.Column("low_preferences_version", sa.Integer, nullable=False),
        sa.Column("high_preferences_version", sa.Integer, nullable=False),
        sa.Column("assigned_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("viewed_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_assigned_at", TZ),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("updated_at", TZ, nullable=False, server_default=NOW),
        sa.Column("invalidated_at", TZ),
        sa.Column("last_validated_at", TZ, nullable=False, server_default=NOW),
        sa.CheckConstraint("account_low < account_high", name="canonical_order"),
        sa.CheckConstraint("status IN ('active', 'invalidated')", name="status"),
        sa.CheckConstraint(
            "bucket IN ('affinity', 'moderate', 'explore', 'exposure')", name="bucket"
        ),
        sa.CheckConstraint("score BETWEEN 0 AND 1000", name="score"),
        sa.CheckConstraint("revision >= 1", name="revision"),
        sa.CheckConstraint("assigned_count >= 0 AND viewed_count >= 0", name="counters"),
        sa.CheckConstraint(
            "status <> 'invalidated' OR invalid_reason IS NOT NULL", name="invalid_has_reason"
        ),
        sa.UniqueConstraint("account_low", "account_high", name="uq_matchmaking_pairs_members"),
    )
    op.create_index("ix_matchmaking_pairs_account_high", "matchmaking_pairs", ["account_high"])
    op.create_index(
        "ix_matchmaking_pairs_selection",
        "matchmaking_pairs",
        ["assigned_count", sa.text("score DESC")],
        postgresql_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "matchmaking_assignments",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "pair_id",
            sa.Uuid,
            sa.ForeignKey("matchmaking_pairs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "cupid_account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.Text, nullable=False, server_default="assigned"),
        sa.Column("pair_revision", sa.Integer, nullable=False),
        sa.Column("engine_version", sa.Text, nullable=False),
        sa.Column("assigned_at", TZ, nullable=False, server_default=NOW),
        sa.Column("expires_at", TZ, nullable=False),
        sa.Column("delivered_at", TZ),
        sa.Column("viewed_at", TZ),
        sa.Column("closed_at", TZ),
        sa.Column("close_reason", sa.Text),
        sa.CheckConstraint(
            "status IN ('assigned', 'viewed', 'expired', 'invalidated', 'released',"
            " 'withdrawn', 'completed')",
            name="status",
        ),
        sa.CheckConstraint("pair_revision >= 1", name="pair_revision"),
        sa.UniqueConstraint(
            "pair_id", "cupid_account_id", name="uq_matchmaking_assignments_pair_cupid"
        ),
    )
    op.create_index(
        "ix_matchmaking_assignments_cupid_open",
        "matchmaking_assignments",
        ["cupid_account_id", "assigned_at"],
        postgresql_where=sa.text(f"status IN ({OPEN})"),
    )
    op.create_index(
        "ix_matchmaking_assignments_pair_open",
        "matchmaking_assignments",
        ["pair_id"],
        postgresql_where=sa.text(f"status IN ({OPEN})"),
    )
    op.create_index(
        "ix_matchmaking_assignments_expires_open",
        "matchmaking_assignments",
        ["expires_at"],
        postgresql_where=sa.text(f"status IN ({OPEN})"),
    )

    op.create_table(
        "matchmaking_exposure",
        sa.Column(
            "account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("period_start", sa.Date, primary_key=True),
        sa.Column("assigned", sa.Integer, nullable=False, server_default="0"),
        sa.Column("viewed", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_assigned_at", TZ),
        sa.Column("last_viewed_at", TZ),
        sa.CheckConstraint("assigned >= 0 AND viewed >= 0", name="counters"),
    )

    op.create_table(
        "dev_synthetic_accounts",
        sa.Column(
            "account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("dataset", sa.Text, nullable=False),
        sa.Column("seed", sa.Integer, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
    )


def downgrade() -> None:
    op.drop_table("dev_synthetic_accounts")
    op.drop_table("matchmaking_exposure")
    op.drop_table("matchmaking_assignments")
    op.drop_table("matchmaking_pairs")
    op.drop_table("matchmaking_candidates")
    op.drop_index(
        "ix_profile_photos_replaces_photo_id", table_name="profile_photos", if_exists=True
    )
