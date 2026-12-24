"""reputation: Cupid reputation, levels, badges, feedback, anomalies, queue, ledger and ranking

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23

Phase 10 (ADR 0025). Ten tables, all written only by `reputation`. No existing table or row is
touched. `reputation_ledger` is insert-only: a trigger raises on UPDATE (DELETE is reserved to the
retention purge). Downgrade DELETES every reputation datum (local databases only).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TIERS = "'building', 'good', 'high', 'very_high', 'excellent'"
_ANOMALIES = "'close_contact', 'reciprocal_credit', 'person_concentration'"
_LEDGER = (
    "'score_changed', 'level_changed', 'badge_granted', 'badge_revoked', 'ranking_joined',"
    " 'ranking_left', 'ranking_hold', 'ranking_released', 'frozen', 'unfrozen',"
    " 'anomaly_detected', 'anomaly_dismissed', 'reprocessed'"
)
_SOURCES = "'connection_events', 'chat_activity', 'evaluation_invalidations', 'sweep', 'purge'"
_REVOKE = "'fraud_confirmed', 'technical_error', 'fraud_recalculation'"

_GUARD_FUNCTION = """
CREATE OR REPLACE FUNCTION reputation_ledger_guard() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'reputation_ledger is insert-only';
END;
$$ LANGUAGE plpgsql
"""
_GUARD_TRIGGER = """
CREATE TRIGGER reputation_ledger_no_update
BEFORE UPDATE ON reputation_ledger
FOR EACH ROW EXECUTE FUNCTION reputation_ledger_guard()
"""


def _tz(name: str, *, nullable: bool = True, now: bool = False) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=nullable,
        server_default=sa.text("now()") if now else None,
    )


def _int(name: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.Integer(), server_default="0", nullable=False)


def _account_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["account_id"],
        ["accounts.id"],
        name=op.f(f"fk_{table}_account_id_accounts"),
        ondelete="CASCADE",
    )


def _bool(name: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.Boolean(), server_default=sa.false(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "cupid_reputation",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("handle", sa.Uuid(), nullable=False),
        sa.Column("level", sa.SmallInteger(), server_default="1", nullable=False),
        _tz("level_since"),
        _tz("below_since"),
        _tz("sustained_since"),
        sa.Column("score", sa.Numeric(9, 6), server_default="0", nullable=False),
        sa.Column("mean", sa.Numeric(9, 6), server_default="0", nullable=False),
        sa.Column("tier", sa.Text(), server_default="building", nullable=False),
        _int("band"),
        _tz("band_since"),
        _int("recommendations"),
        _int("resolved"),
        _int("connections"),
        _int("reciprocal"),
        _int("mutual_feedback"),
        _int("months"),
        _int("early_connections"),
        _tz("last_connection_at"),
        _bool("frozen"),
        _bool("on_hold"),
        _bool("ranking_opt_in"),
        _tz("opted_in_at"),
        sa.Column("policy_version", sa.Text(), nullable=False),
        sa.Column("catalog_version", sa.Text(), nullable=False),
        _tz("computed_at"),
        _tz("created_at", nullable=False, now=True),
        _tz("updated_at", nullable=False, now=True),
        sa.CheckConstraint("level BETWEEN 1 AND 6", name=op.f("ck_cupid_reputation_level")),
        sa.CheckConstraint(
            "score BETWEEN 0 AND 1 AND mean BETWEEN 0 AND 1",
            name=op.f("ck_cupid_reputation_score"),
        ),
        sa.CheckConstraint(f"tier IN ({_TIERS})", name=op.f("ck_cupid_reputation_tier")),
        sa.CheckConstraint(
            "band >= 0 AND recommendations >= 0 AND resolved >= 0 AND connections >= 0"
            " AND reciprocal >= 0 AND mutual_feedback >= 0 AND months >= 0"
            " AND early_connections >= 0 AND connections <= resolved",
            name=op.f("ck_cupid_reputation_counters"),
        ),
        _account_fk("cupid_reputation"),
        sa.PrimaryKeyConstraint("account_id", name=op.f("pk_cupid_reputation")),
        sa.UniqueConstraint("handle", name="uq_cupid_reputation_handle"),
    )
    op.create_table(
        "reputation_badges",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("badge_id", sa.Text(), nullable=False),
        _tz("granted_at", nullable=False),
        sa.Column("catalog_version", sa.Text(), nullable=False),
        sa.Column("policy_version", sa.Text(), nullable=False),
        _tz("revoked_at"),
        sa.Column("revoke_reason", sa.Text(), nullable=True),
        sa.Column("revoked_by", sa.Text(), nullable=True),
        sa.CheckConstraint(
            f"revoke_reason IS NULL OR revoke_reason IN ({_REVOKE})",
            name=op.f("ck_reputation_badges_revoke_reason"),
        ),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoke_reason IS NULL)",
            name=op.f("ck_reputation_badges_revoked_has_reason"),
        ),
        _account_fk("reputation_badges"),
        sa.PrimaryKeyConstraint("account_id", "badge_id", name=op.f("pk_reputation_badges")),
    )
    op.create_table(
        "reputation_feedback",
        sa.Column("match_id", sa.Uuid(), nullable=False),
        sa.Column("side", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        _tz("created_at", nullable=False),
        _tz("updated_at", nullable=False),
        sa.CheckConstraint("side IN ('low', 'high')", name=op.f("ck_reputation_feedback_side")),
        sa.CheckConstraint(
            "value IN ('positive', 'negative')", name=op.f("ck_reputation_feedback_value")
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_reputation_feedback_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("match_id", "side", name=op.f("pk_reputation_feedback")),
    )
    op.create_table(
        "reputation_anomalies",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("opportunity_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), server_default="open", nullable=False),
        _tz("detected_at", nullable=False),
        _tz("dismissed_at"),
        sa.Column("dismissed_by", sa.Text(), nullable=True),
        sa.CheckConstraint(f"kind IN ({_ANOMALIES})", name=op.f("ck_reputation_anomalies_kind")),
        sa.CheckConstraint(
            "status IN ('open', 'dismissed')", name=op.f("ck_reputation_anomalies_status")
        ),
        _account_fk("reputation_anomalies"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reputation_anomalies")),
        sa.UniqueConstraint(
            "account_id", "kind", "opportunity_id", name="uq_reputation_anomalies_subject"
        ),
    )
    op.create_table(
        "reputation_dirty",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        _tz("marked_at", nullable=False),
        _account_fk("reputation_dirty"),
        sa.PrimaryKeyConstraint("account_id", name=op.f("pk_reputation_dirty")),
    )
    op.create_index("ix_reputation_dirty_marked", "reputation_dirty", ["marked_at"])
    op.create_table(
        "reputation_cursors",
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("position", sa.BigInteger(), server_default="0", nullable=False),
        _tz("position_at"),
        _tz("updated_at", nullable=False, now=True),
        sa.CheckConstraint(f"source IN ({_SOURCES})", name=op.f("ck_reputation_cursors_source")),
        sa.PrimaryKeyConstraint("source", name=op.f("pk_reputation_cursors")),
    )
    op.create_table(
        "reputation_snapshots",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.Column("tier", sa.Text(), nullable=False),
        sa.Column("band", sa.Integer(), nullable=False),
        _account_fk("reputation_snapshots"),
        sa.PrimaryKeyConstraint("account_id", "day", name=op.f("pk_reputation_snapshots")),
    )
    op.create_table(
        "reputation_ledger",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "detail",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("policy_version", sa.Text(), nullable=False),
        _tz("occurred_at", nullable=False),
        sa.CheckConstraint(f"kind IN ({_LEDGER})", name=op.f("ck_reputation_ledger_kind")),
        _account_fk("reputation_ledger"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reputation_ledger")),
    )
    op.create_index(
        "ix_reputation_ledger_account", "reputation_ledger", ["account_id", "occurred_at"]
    )
    op.create_index("ix_reputation_ledger_occurred", "reputation_ledger", ["occurred_at"])
    op.execute(_GUARD_FUNCTION)
    op.execute(_GUARD_TRIGGER)
    op.create_table(
        "reputation_ranking_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        _tz("generated_at", nullable=False),
        sa.Column("policy_version", sa.Text(), nullable=False),
        sa.Column("eligible", sa.Integer(), nullable=False),
        sa.Column("available", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reputation_ranking_runs")),
    )
    op.create_index(
        "ix_reputation_ranking_runs_generated", "reputation_ranking_runs", ["generated_at"]
    )
    op.create_table(
        "reputation_ranking_entries",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("handle", sa.Uuid(), nullable=False),
        sa.Column("band", sa.Integer(), nullable=False),
        _tz("band_since", nullable=False),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.Column("tier", sa.Text(), nullable=False),
        sa.Column(
            "featured",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("previous_position", sa.Integer(), nullable=True),
        _bool("is_new"),
        sa.CheckConstraint("position >= 1", name=op.f("ck_reputation_ranking_entries_position")),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["reputation_ranking_runs.id"],
            name=op.f("fk_reputation_ranking_entries_run_id_reputation_ranking_runs"),
            ondelete="CASCADE",
        ),
        _account_fk("reputation_ranking_entries"),
        sa.PrimaryKeyConstraint("run_id", "account_id", name=op.f("pk_reputation_ranking_entries")),
    )
    op.create_index(
        "ix_reputation_ranking_entries_order",
        "reputation_ranking_entries",
        ["run_id", "position", "handle"],
    )
    op.create_index(
        "ix_reputation_ranking_entries_account", "reputation_ranking_entries", ["account_id"]
    )
    # Capture cursors of the worker (C-11): range scans instead of full scans every minute.
    op.create_index(
        "ix_chat_conversations_last_message",
        "chat_conversations",
        ["last_message_at"],
        postgresql_where=sa.text("last_message_at IS NOT NULL"),
    )
    op.create_index(
        "ix_evaluations_invalidated",
        "evaluations",
        ["invalidated_at"],
        postgresql_where=sa.text("invalidated_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_evaluations_invalidated", table_name="evaluations")
    op.drop_index("ix_chat_conversations_last_message", table_name="chat_conversations")
    for table in (
        "reputation_ranking_entries",
        "reputation_ranking_runs",
        "reputation_ledger",
        "reputation_snapshots",
        "reputation_cursors",
        "reputation_dirty",
        "reputation_anomalies",
        "reputation_feedback",
        "reputation_badges",
        "cupid_reputation",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION IF EXISTS reputation_ledger_guard()")
