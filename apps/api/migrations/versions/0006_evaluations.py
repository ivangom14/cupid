"""evaluations: community votes, pair-cycle aggregates, activity, policies, signals, audit

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-12

Phase 5 data is kept: every existing pair becomes evaluation cycle 1 (open), every assignment
belongs to cycle 1. The composite foreign keys of `evaluations` use PostgreSQL >= 15's
`ON DELETE SET NULL (columns)` so a vote survives (detached) the deletion of a pair or assignment.

Downgrade restores the Phase 5 schema. It DELETES every vote and Phase 6 aggregate (local
databases only: do not downgrade a database that holds real evaluations) and, to restore the
`(pair, cupid)` uniqueness, assignments of cycles other than the pair's current one.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TZ = sa.DateTime(timezone=True)
NOW = sa.text("now()")
EMPTY = sa.text("'{}'::text[]")


def upgrade() -> None:
    # ---- matchmaking_pairs ----
    op.add_column(
        "matchmaking_pairs",
        sa.Column("evaluation_cycle", sa.Integer, nullable=False, server_default="1"),
    )
    op.add_column(
        "matchmaking_pairs",
        sa.Column("evaluation_open", sa.Boolean, nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "matchmaking_pairs",
        sa.Column("evaluation_priority", sa.SmallInteger, nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        op.f("ck_matchmaking_pairs_evaluation_cycle"), "matchmaking_pairs", "evaluation_cycle >= 1"
    )
    op.create_check_constraint(
        op.f("ck_matchmaking_pairs_evaluation_priority"),
        "matchmaking_pairs",
        "evaluation_priority BETWEEN 0 AND 3",
    )
    op.create_unique_constraint(
        "uq_matchmaking_pairs_id_members",
        "matchmaking_pairs",
        ["id", "account_low", "account_high"],
    )
    op.drop_index("ix_matchmaking_pairs_selection", table_name="matchmaking_pairs")
    op.create_index(
        "ix_matchmaking_pairs_selection",
        "matchmaking_pairs",
        ["assigned_count", sa.text("score DESC")],
        postgresql_where=sa.text("status = 'active' AND evaluation_open"),
    )
    op.create_index(
        "ix_matchmaking_pairs_priority",
        "matchmaking_pairs",
        [sa.text("evaluation_priority DESC"), "assigned_count", sa.text("score DESC")],
        postgresql_where=sa.text(
            "status = 'active' AND evaluation_open AND evaluation_priority > 0"
        ),
    )

    # ---- matchmaking_assignments ----
    op.add_column(
        "matchmaking_assignments",
        sa.Column("evaluation_cycle", sa.Integer, nullable=False, server_default="1"),
    )
    op.create_check_constraint(
        op.f("ck_matchmaking_assignments_evaluation_cycle"),
        "matchmaking_assignments",
        "evaluation_cycle >= 1",
    )
    op.drop_constraint(
        "uq_matchmaking_assignments_pair_cupid", "matchmaking_assignments", type_="unique"
    )
    op.create_unique_constraint(
        "uq_matchmaking_assignments_pair_cupid",
        "matchmaking_assignments",
        ["pair_id", "cupid_account_id", "evaluation_cycle"],
    )
    op.create_unique_constraint(
        "uq_matchmaking_assignments_id_pair",
        "matchmaking_assignments",
        ["id", "pair_id", "cupid_account_id", "evaluation_cycle"],
    )

    # ---- matchmaking_exposure ----
    op.add_column(
        "matchmaking_exposure",
        sa.Column("evaluated", sa.Integer, nullable=False, server_default="0"),
    )
    op.add_column("matchmaking_exposure", sa.Column("last_evaluated_at", TZ))
    op.create_check_constraint(
        op.f("ck_matchmaking_exposure_evaluated"), "matchmaking_exposure", "evaluated >= 0"
    )

    # ---- evaluations ----
    op.create_table(
        "evaluations",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("operation_id", sa.Uuid, nullable=False),
        sa.Column("cupid_account_id", sa.Uuid),
        sa.Column("pair_id", sa.Uuid),
        sa.Column("member_low", sa.Uuid),
        sa.Column("member_high", sa.Uuid),
        sa.Column("assignment_id", sa.Uuid),
        sa.Column("cycle", sa.Integer, nullable=False),
        sa.Column("decision", sa.Text, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("assignment_delivered_at", TZ),
        sa.Column("policy_version", sa.Text, nullable=False),
        sa.Column("cycle_policy_version", sa.Text, nullable=False),
        sa.Column("engine_version", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="valid"),
        sa.Column("invalid_reason", sa.Text),
        sa.Column("invalidated_at", TZ),
        sa.Column("invalidated_by", sa.Text),
        sa.Column("detached_at", TZ),
        sa.CheckConstraint("decision IN ('fit', 'no_fit')", name="decision"),
        sa.CheckConstraint("status IN ('valid', 'invalidated')", name="status"),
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
    )
    op.create_index(
        "ix_evaluations_cupid_created",
        "evaluations",
        ["cupid_account_id", sa.text("created_at DESC"), sa.text("id DESC")],
    )
    op.create_index(
        "ix_evaluations_pair_cycle_valid",
        "evaluations",
        ["pair_id", "cycle"],
        postgresql_where=sa.text("status = 'valid'"),
    )
    op.create_index(
        "ix_evaluations_undetached",
        "evaluations",
        ["id"],
        postgresql_where=sa.text("pair_id IS NULL AND detached_at IS NULL"),
    )

    # ---- evaluation_pair_cycles ----
    op.create_table(
        "evaluation_pair_cycles",
        sa.Column(
            "pair_id",
            sa.Uuid,
            sa.ForeignKey("matchmaking_pairs.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("cycle", sa.Integer, primary_key=True),
        sa.Column("status", sa.Text, nullable=False, server_default="open"),
        sa.Column("support_state", sa.Text, nullable=False, server_default="pending"),
        sa.Column("fits", sa.Integer, nullable=False, server_default="0"),
        sa.Column("no_fits", sa.Integer, nullable=False, server_default="0"),
        sa.Column("valid_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("distinct_cupids", sa.Integer, nullable=False, server_default="0"),
        sa.Column("confidence", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("first_vote_at", TZ),
        sa.Column("last_vote_at", TZ),
        sa.Column("supported_at", TZ),
        sa.Column("decided_at", TZ),
        sa.Column("policy_version", sa.Text, nullable=False),
        sa.Column("cycle_policy_version", sa.Text, nullable=False),
        sa.Column("opened_at", TZ, nullable=False, server_default=NOW),
        sa.Column("closed_at", TZ),
        sa.Column("close_reason", sa.Text),
        sa.Column("baseline_low", JSONB),
        sa.Column("baseline_high", JSONB),
        sa.Column("material_change_at", TZ),
        sa.Column("material_change_reasons", ARRAY(sa.Text), nullable=False, server_default=EMPTY),
        sa.CheckConstraint("status IN ('open', 'superseded', 'expired')", name="status"),
        sa.CheckConstraint(
            "support_state IN ('pending', 'collecting', 'supported', 'not_supported',"
            " 'inconclusive')",
            name="support_state",
        ),
        sa.CheckConstraint("cycle >= 1", name="cycle"),
        sa.CheckConstraint("fits >= 0 AND no_fits >= 0 AND distinct_cupids >= 0", name="counters"),
        sa.CheckConstraint("valid_count = fits + no_fits", name="valid_count"),
        sa.CheckConstraint("confidence BETWEEN 0 AND 1000", name="confidence"),
    )
    op.create_index(
        "ix_evaluation_pair_cycles_state_open",
        "evaluation_pair_cycles",
        ["support_state"],
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_index(
        "ix_evaluation_pair_cycles_material_change",
        "evaluation_pair_cycles",
        ["material_change_at"],
        postgresql_where=sa.text("material_change_at IS NOT NULL AND status = 'open'"),
    )

    # ---- evaluation_cupid_daily ----
    op.create_table(
        "evaluation_cupid_daily",
        sa.Column(
            "cupid_account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("fits", sa.Integer, nullable=False, server_default="0"),
        sa.Column("no_fits", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_at", TZ, nullable=False, server_default=NOW),
        sa.CheckConstraint("fits >= 0 AND no_fits >= 0", name="counters"),
    )

    # ---- evaluation_policies ----
    op.create_table(
        "evaluation_policies",
        sa.Column("version", sa.Text, primary_key=True),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("policy", JSONB, nullable=False),
        sa.Column("sha256", sa.Text, nullable=False),
        sa.Column("first_activated_at", TZ, nullable=False, server_default=NOW),
        sa.Column("last_activated_at", TZ, nullable=False, server_default=NOW),
        sa.CheckConstraint("kind IN ('support', 'cycle', 'abuse')", name="kind"),
    )

    # ---- evaluation_signals ----
    op.create_table(
        "evaluation_signals",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "cupid_account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("evaluation_id", sa.Uuid, sa.ForeignKey("evaluations.id", ondelete="SET NULL")),
        sa.Column("detail", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.CheckConstraint(
            "kind IN ('fast_vote', 'burst', 'new_account', 'extreme_ratio', 'daily_cap_hit',"
            " 'conflict_attempt', 'op_reuse_attempt')",
            name="kind",
        ),
    )
    op.create_index(
        "ix_evaluation_signals_cupid_created",
        "evaluation_signals",
        ["cupid_account_id", "created_at"],
    )

    # ---- evaluation_audit ----
    op.create_table(
        "evaluation_audit",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("at", TZ, nullable=False, server_default=NOW),
        sa.Column("actor", sa.Text, nullable=False),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("detail", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.CheckConstraint(
            "action IN ('invalidate', 'reconcile_fix', 'policy_activated', 'new_cycle')",
            name="action",
        ),
    )
    op.create_index("ix_evaluation_audit_at", "evaluation_audit", ["at"])


def downgrade() -> None:
    op.drop_table("evaluation_audit")
    op.drop_table("evaluation_signals")
    op.drop_table("evaluation_policies")
    op.drop_table("evaluation_cupid_daily")
    op.drop_table("evaluation_pair_cycles")
    op.drop_table("evaluations")

    op.drop_constraint(
        op.f("ck_matchmaking_exposure_evaluated"), "matchmaking_exposure", type_="check"
    )
    op.drop_column("matchmaking_exposure", "last_evaluated_at")
    op.drop_column("matchmaking_exposure", "evaluated")

    # Only the assignments of the pair's current cycle survive, so (pair, cupid) is unique again.
    op.execute(
        "DELETE FROM matchmaking_assignments a USING matchmaking_pairs p"
        " WHERE a.pair_id = p.id AND a.evaluation_cycle <> p.evaluation_cycle"
    )
    op.drop_constraint(
        "uq_matchmaking_assignments_id_pair", "matchmaking_assignments", type_="unique"
    )
    op.drop_constraint(
        "uq_matchmaking_assignments_pair_cupid", "matchmaking_assignments", type_="unique"
    )
    op.create_unique_constraint(
        "uq_matchmaking_assignments_pair_cupid",
        "matchmaking_assignments",
        ["pair_id", "cupid_account_id"],
    )
    op.drop_constraint(
        op.f("ck_matchmaking_assignments_evaluation_cycle"),
        "matchmaking_assignments",
        type_="check",
    )
    op.drop_column("matchmaking_assignments", "evaluation_cycle")

    op.drop_index("ix_matchmaking_pairs_priority", table_name="matchmaking_pairs")
    op.drop_index("ix_matchmaking_pairs_selection", table_name="matchmaking_pairs")
    op.create_index(
        "ix_matchmaking_pairs_selection",
        "matchmaking_pairs",
        ["assigned_count", sa.text("score DESC")],
        postgresql_where=sa.text("status = 'active'"),
    )
    op.drop_constraint("uq_matchmaking_pairs_id_members", "matchmaking_pairs", type_="unique")
    op.drop_constraint(
        op.f("ck_matchmaking_pairs_evaluation_priority"), "matchmaking_pairs", type_="check"
    )
    op.drop_constraint(
        op.f("ck_matchmaking_pairs_evaluation_cycle"), "matchmaking_pairs", type_="check"
    )
    op.drop_column("matchmaking_pairs", "evaluation_priority")
    op.drop_column("matchmaking_pairs", "evaluation_open")
    op.drop_column("matchmaking_pairs", "evaluation_cycle")
