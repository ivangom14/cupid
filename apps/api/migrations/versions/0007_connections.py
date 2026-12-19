"""connections: shared recommendations (opportunities), individual decisions, matches, evidence

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-19

Phase 7 (ADR 0019/0020). Only ADDS tables and one nullable column
(`matchmaking_pairs.recommendation_lock`); every Phase 1-6 row is kept untouched.

Downgrade drops the Phase 7 tables: it DELETES every recommendation, decision, match and
attribution (local databases only: never downgrade a database that holds real connections).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "connection_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("opportunity_id", sa.Uuid(), nullable=True),
        sa.Column("match_id", sa.Uuid(), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('recommendation_created', 'decision_recorded', 'recommendation_expired', 'recommendation_invalidated', 'match_created', 'match_ended', 'match_unavailable', 'contribution_recorded')",  # noqa: E501
            name=op.f("ck_connection_events_kind"),
        ),
        sa.CheckConstraint(
            "opportunity_id IS NOT NULL OR match_id IS NOT NULL",
            name=op.f("ck_connection_events_has_subject"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connection_events")),
    )
    op.create_index(
        "ix_connection_events_occurred", "connection_events", ["occurred_at"], unique=False
    )
    op.create_table(
        "connection_operations",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("request_key", sa.Text(), nullable=False),
        sa.Column("result_state", sa.Text(), nullable=False),
        sa.Column("match_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('decide', 'undo', 'withdraw', 'recover', 'end_match')",
            name=op.f("ck_connection_operations_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_connection_operations_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "account_id", "operation_id", name=op.f("pk_connection_operations")
        ),
    )
    op.create_index(
        "ix_connection_operations_created", "connection_operations", ["created_at"], unique=False
    )
    op.create_table(
        "connection_opportunities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("pair_id", sa.Uuid(), nullable=True),
        sa.Column("account_low", sa.Uuid(), nullable=False),
        sa.Column("account_high", sa.Uuid(), nullable=False),
        sa.Column("cycle", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), server_default="open", nullable=False),
        sa.Column("close_reason", sa.Text(), nullable=True),
        sa.Column("invalid_reason", sa.Text(), nullable=True),
        sa.Column("rules_version", sa.Text(), nullable=False),
        sa.Column("attribution_version", sa.Text(), nullable=False),
        sa.Column("support_policy_version", sa.Text(), nullable=False),
        sa.Column("support_valid_count", sa.Integer(), nullable=False),
        sa.Column("support_fits", sa.Integer(), nullable=False),
        sa.Column("supported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("matched_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(status = 'closed') = (close_reason IS NOT NULL AND closed_at IS NOT NULL)",
            name=op.f("ck_connection_opportunities_closed_has_reason"),
        ),
        sa.CheckConstraint(
            "(status = 'matched') = (matched_at IS NOT NULL)",
            name=op.f("ck_connection_opportunities_matched_at"),
        ),
        sa.CheckConstraint(
            "close_reason IS NULL OR close_reason IN ('expired', 'declined', 'invalidated')",
            name=op.f("ck_connection_opportunities_close_reason"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'matched', 'closed')",
            name=op.f("ck_connection_opportunities_status"),
        ),
        sa.CheckConstraint(
            "account_low < account_high", name=op.f("ck_connection_opportunities_canonical_order")
        ),
        sa.CheckConstraint("cycle >= 1", name=op.f("ck_connection_opportunities_cycle")),
        sa.CheckConstraint(
            "expires_at > available_at", name=op.f("ck_connection_opportunities_expiry")
        ),
        sa.CheckConstraint(
            "support_valid_count >= 1 AND support_fits >= 0 AND support_fits <= support_valid_count",  # noqa: E501
            name=op.f("ck_connection_opportunities_support_snapshot"),
        ),
        sa.ForeignKeyConstraint(
            ["account_high"],
            ["accounts.id"],
            name=op.f("fk_connection_opportunities_account_high_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["account_low"],
            ["accounts.id"],
            name=op.f("fk_connection_opportunities_account_low_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["pair_id"],
            ["matchmaking_pairs.id"],
            name=op.f("fk_connection_opportunities_pair_id_matchmaking_pairs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connection_opportunities")),
        sa.UniqueConstraint("pair_id", "cycle", name="uq_connection_opportunities_pair_cycle"),
    )
    op.create_index(
        "ix_connection_opportunities_account_high",
        "connection_opportunities",
        ["account_high"],
        unique=False,
    )
    op.create_index(
        "ix_connection_opportunities_expires_open",
        "connection_opportunities",
        ["expires_at"],
        unique=False,
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_index(
        "ix_connection_opportunities_members",
        "connection_opportunities",
        ["account_low", "account_high"],
        unique=False,
    )
    op.create_index(
        "uq_connection_opportunities_open_members",
        "connection_opportunities",
        ["account_low", "account_high"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_table(
        "connection_participants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("opportunity_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("other_account_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.Text(), server_default="pending", nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reversals", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("recoveries", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(state = 'pending') = (decided_at IS NULL)",
            name=op.f("ck_connection_participants_decided_at"),
        ),
        sa.CheckConstraint(
            "state IN ('pending', 'interested', 'declined')",
            name=op.f("ck_connection_participants_state"),
        ),
        sa.CheckConstraint(
            "account_id <> other_account_id", name=op.f("ck_connection_participants_not_self")
        ),
        sa.CheckConstraint(
            "reversals >= 0 AND recoveries >= 0", name=op.f("ck_connection_participants_counters")
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_connection_participants_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["opportunity_id"],
            ["connection_opportunities.id"],
            name=op.f("fk_connection_participants_opportunity_id_connection_opportunities"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["other_account_id"],
            ["accounts.id"],
            name=op.f("fk_connection_participants_other_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connection_participants")),
        sa.UniqueConstraint(
            "opportunity_id", "account_id", name="uq_connection_participants_opportunity_account"
        ),
    )
    op.create_index(
        "ix_connection_participants_account",
        "connection_participants",
        ["account_id", "state", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_connection_participants_other",
        "connection_participants",
        ["other_account_id"],
        unique=False,
    )
    op.create_table(
        "matches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_low", sa.Uuid(), nullable=False),
        sa.Column("account_high", sa.Uuid(), nullable=False),
        sa.Column("pair_id", sa.Uuid(), nullable=True),
        sa.Column("opportunity_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.Text(), server_default="active", nullable=False),
        sa.Column("end_reason", sa.Text(), nullable=True),
        sa.Column("ended_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("low_celebrated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("high_celebrated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rules_version", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "(status = 'active') = (ended_at IS NULL AND end_reason IS NULL)",
            name=op.f("ck_matches_active_not_ended"),
        ),
        sa.CheckConstraint(
            "end_reason IS NULL OR end_reason IN ('ended_by_participant', 'consent_withdrawn', 'account_deleted', 'safety', 'operator')",  # noqa: E501
            name=op.f("ck_matches_end_reason"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'ended', 'restricted', 'unavailable')",
            name=op.f("ck_matches_status"),
        ),
        sa.CheckConstraint("account_low < account_high", name=op.f("ck_matches_canonical_order")),
        sa.ForeignKeyConstraint(
            ["account_high"],
            ["accounts.id"],
            name=op.f("fk_matches_account_high_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["account_low"],
            ["accounts.id"],
            name=op.f("fk_matches_account_low_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ended_by"],
            ["accounts.id"],
            name=op.f("fk_matches_ended_by_accounts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["opportunity_id"],
            ["connection_opportunities.id"],
            name=op.f("fk_matches_opportunity_id_connection_opportunities"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["pair_id"],
            ["matchmaking_pairs.id"],
            name=op.f("fk_matches_pair_id_matchmaking_pairs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_matches")),
        sa.UniqueConstraint("account_low", "account_high", name="uq_matches_members"),
        sa.UniqueConstraint("opportunity_id", name="uq_matches_opportunity"),
    )
    op.create_index("ix_matches_account_high", "matches", ["account_high"], unique=False)
    op.create_index(
        "ix_matches_high_active",
        "matches",
        ["account_high", sa.literal_column("created_at DESC")],
        unique=False,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "ix_matches_low_active",
        "matches",
        ["account_low", sa.literal_column("created_at DESC")],
        unique=False,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "connection_evidence",
        sa.Column("opportunity_id", sa.Uuid(), nullable=False),
        sa.Column("evaluation_id", sa.Uuid(), nullable=False),
        sa.Column("cupid_account_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "decision IN ('fit', 'no_fit')", name=op.f("ck_connection_evidence_decision")
        ),
        sa.ForeignKeyConstraint(
            ["cupid_account_id"],
            ["accounts.id"],
            name=op.f("fk_connection_evidence_cupid_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_id"],
            ["evaluations.id"],
            name=op.f("fk_connection_evidence_evaluation_id_evaluations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["opportunity_id"],
            ["connection_opportunities.id"],
            name=op.f("fk_connection_evidence_opportunity_id_connection_opportunities"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "opportunity_id", "evaluation_id", name=op.f("pk_connection_evidence")
        ),
        sa.UniqueConstraint(
            "opportunity_id", "cupid_account_id", name="uq_connection_evidence_opportunity_cupid"
        ),
    )
    op.create_index(
        "ix_connection_evidence_cupid",
        "connection_evidence",
        ["cupid_account_id", "decision"],
        unique=False,
    )
    op.add_column("matchmaking_pairs", sa.Column("recommendation_lock", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_matchmaking_pairs_recommendation_lock"),
        "matchmaking_pairs",
        "recommendation_lock IS NULL OR recommendation_lock IN ('recommended', 'matched', 'declined')",  # noqa: E501
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_matchmaking_pairs_recommendation_lock"), "matchmaking_pairs", type_="check"
    )
    op.drop_column("matchmaking_pairs", "recommendation_lock")
    op.drop_index("ix_connection_evidence_cupid", table_name="connection_evidence")
    op.drop_table("connection_evidence")
    op.drop_index(
        "ix_matches_low_active", table_name="matches", postgresql_where=sa.text("status = 'active'")
    )
    op.drop_index(
        "ix_matches_high_active",
        table_name="matches",
        postgresql_where=sa.text("status = 'active'"),
    )
    op.drop_index("ix_matches_account_high", table_name="matches")
    op.drop_table("matches")
    op.drop_index("ix_connection_participants_other", table_name="connection_participants")
    op.drop_index("ix_connection_participants_account", table_name="connection_participants")
    op.drop_table("connection_participants")
    op.drop_index(
        "uq_connection_opportunities_open_members",
        table_name="connection_opportunities",
        postgresql_where=sa.text("status = 'open'"),
    )
    op.drop_index("ix_connection_opportunities_members", table_name="connection_opportunities")
    op.drop_index(
        "ix_connection_opportunities_expires_open",
        table_name="connection_opportunities",
        postgresql_where=sa.text("status = 'open'"),
    )
    op.drop_index("ix_connection_opportunities_account_high", table_name="connection_opportunities")
    op.drop_table("connection_opportunities")
    op.drop_index("ix_connection_operations_created", table_name="connection_operations")
    op.drop_table("connection_operations")
    op.drop_index("ix_connection_events_occurred", table_name="connection_events")
    op.drop_table("connection_events")
