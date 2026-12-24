"""rewards: Cupid rewards, «Descubrir Cupidos» runs and its voluntary participation

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-24

Phase 11 (ADR 0026). Three tables written only by `reputation`, two columns on `cupid_reputation`
and two wider CHECKs. No existing row is modified: existing Cupids are only QUEUED, so their
rewards are granted by the next recalculation. Downgrade removes Phase 11 data only.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_LEDGER = (
    "'score_changed', 'level_changed', 'badge_granted', 'badge_revoked', 'ranking_joined',"
    " 'ranking_left', 'ranking_hold', 'ranking_released', 'frozen', 'unfrozen',"
    " 'anomaly_detected', 'anomaly_dismissed', 'reprocessed'"
)
_NEW_LEDGER = (
    "'reward_granted', 'reward_expired', 'reward_revoked', 'spotlight_joined', 'spotlight_left'"
)
_OLD_SOURCES = "'connection_events', 'chat_activity', 'evaluation_invalidations', 'sweep', 'purge'"
_NEW_SOURCES = "'spotlight', 'reward_expiry'"
_REVOKE = "'fraud_confirmed', 'technical_error', 'badge_revoked'"


def _tz(name: str, *, nullable: bool = True, now: bool = False) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=nullable,
        server_default=sa.text("now()") if now else None,
    )


def _account_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["account_id"],
        ["accounts.id"],
        name=op.f(f"fk_{table}_account_id_accounts"),
        ondelete="CASCADE",
    )


def _replace_check(table: str, column: str, values: str) -> None:
    name = op.f(f"ck_{table}_{column}")
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, f"{column} IN ({values})")


def upgrade() -> None:
    op.create_table(
        "reputation_rewards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("reward_id", sa.Text(), nullable=False),
        sa.Column("occurrence", sa.Text(), server_default="once", nullable=False),
        _tz("unlocked_at", nullable=False),
        _tz("starts_at"),
        _tz("ends_at"),
        _tz("expired_at"),
        _tz("seen_at"),
        _tz("revoked_at"),
        sa.Column("revoke_reason", sa.Text(), nullable=True),
        sa.Column("revoked_by", sa.Text(), nullable=True),
        sa.Column("catalog_version", sa.Text(), nullable=False),
        sa.Column("policy_version", sa.Text(), nullable=False),
        _tz("created_at", nullable=False, now=True),
        sa.CheckConstraint(
            f"revoke_reason IS NULL OR revoke_reason IN ({_REVOKE})",
            name=op.f("ck_reputation_rewards_revoke_reason"),
        ),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoke_reason IS NULL)",
            name=op.f("ck_reputation_rewards_revoked_has_reason"),
        ),
        sa.CheckConstraint(
            "ends_at IS NULL OR (starts_at IS NOT NULL AND ends_at > starts_at)",
            name=op.f("ck_reputation_rewards_window"),
        ),
        _account_fk("reputation_rewards"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reputation_rewards")),
        sa.UniqueConstraint(
            "account_id", "reward_id", "occurrence", name="uq_reputation_rewards_occurrence"
        ),
    )
    op.create_index(
        "ix_reputation_rewards_account",
        "reputation_rewards",
        ["account_id", sa.text("unlocked_at DESC"), "id"],
    )
    op.create_index(
        "ix_reputation_rewards_window",
        "reputation_rewards",
        ["reward_id", "ends_at"],
        postgresql_where=sa.text("revoked_at IS NULL AND ends_at IS NOT NULL"),
    )
    op.create_index(
        "ix_reputation_rewards_expiring",
        "reputation_rewards",
        ["ends_at"],
        postgresql_where=sa.text(
            "expired_at IS NULL AND revoked_at IS NULL AND ends_at IS NOT NULL"
        ),
    )
    op.add_column(
        "cupid_reputation",
        sa.Column("spotlight_opt_in", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("cupid_reputation", _tz("spotlight_opted_in_at"))
    op.create_table(
        "reputation_spotlight_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        _tz("generated_at", nullable=False),
        sa.Column("policy_version", sa.Text(), nullable=False),
        sa.Column("catalog_version", sa.Text(), nullable=False),
        sa.Column("candidates", sa.Integer(), nullable=False),
        sa.Column("featured", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reputation_spotlight_runs")),
    )
    op.create_index(
        "ix_reputation_spotlight_runs_generated", "reputation_spotlight_runs", ["generated_at"]
    )
    op.create_table(
        "reputation_spotlight_entries",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("section", sa.Text(), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=False),
        sa.Column("handle", sa.Uuid(), nullable=False),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint(
            "section IN ('featured', 'rising')",
            name=op.f("ck_reputation_spotlight_entries_section"),
        ),
        sa.CheckConstraint("slot >= 1", name=op.f("ck_reputation_spotlight_entries_slot")),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["reputation_spotlight_runs.id"],
            name=op.f("fk_reputation_spotlight_entries_run_id_reputation_spotlight_runs"),
            ondelete="CASCADE",
        ),
        _account_fk("reputation_spotlight_entries"),
        sa.PrimaryKeyConstraint(
            "run_id", "account_id", name=op.f("pk_reputation_spotlight_entries")
        ),
    )
    op.create_index(
        "ix_reputation_spotlight_entries_order",
        "reputation_spotlight_entries",
        ["run_id", "section", "slot"],
    )
    op.create_index(
        "ix_reputation_spotlight_entries_account",
        "reputation_spotlight_entries",
        ["account_id", "run_id"],
    )
    _replace_check("reputation_ledger", "kind", f"{_OLD_LEDGER}, {_NEW_LEDGER}")
    _replace_check("reputation_cursors", "source", f"{_OLD_SOURCES}, {_NEW_SOURCES}")
    op.execute(
        "INSERT INTO reputation_dirty (account_id, reason, marked_at)"
        " SELECT account_id, 'rewards_catalog', now() FROM cupid_reputation"
        " ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM reputation_ledger WHERE kind IN ({_NEW_LEDGER})")  # noqa: S608 (constants)
    op.execute(f"DELETE FROM reputation_cursors WHERE source IN ({_NEW_SOURCES})")  # noqa: S608 (constants)
    _replace_check("reputation_cursors", "source", _OLD_SOURCES)
    _replace_check("reputation_ledger", "kind", _OLD_LEDGER)
    op.drop_table("reputation_spotlight_entries")
    op.drop_table("reputation_spotlight_runs")
    op.drop_column("cupid_reputation", "spotlight_opted_in_at")
    op.drop_column("cupid_reputation", "spotlight_opt_in")
    op.drop_table("reputation_rewards")
