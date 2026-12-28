"""pair quips: one generated Cupid line per canonical pair (S1)

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-27

Adds `matchmaking_pair_quips` (the sentence, the SHA-256 of its context and the generation
bookkeeping; never the context sent to the provider). No existing row is changed; downgrade drops
only the new table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "matchmaking_pair_quips",
        sa.Column("pair_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("context_fingerprint", sa.CHAR(64), nullable=False),
        sa.Column("policy_version", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("generations", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("claim_token", sa.Uuid(), nullable=True),
        sa.Column("lease_until", _TZ, nullable=True),
        sa.Column("next_attempt_at", _TZ, nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("called_on", sa.Date(), nullable=False),
        sa.Column("day_calls", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("generated_at", _TZ, nullable=True),
        sa.Column("created_at", _TZ, nullable=False, server_default=_NOW),
        sa.Column("updated_at", _TZ, nullable=False, server_default=_NOW),
        sa.PrimaryKeyConstraint("pair_id", name="pk_matchmaking_pair_quips"),
        sa.ForeignKeyConstraint(
            ["pair_id"],
            ["matchmaking_pairs.id"],
            name="fk_matchmaking_pair_quips_pair_id_matchmaking_pairs",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('generating', 'ready', 'failed')",
            name=op.f("ck_matchmaking_pair_quips_status"),
        ),
        sa.CheckConstraint(
            "text IS NULL OR char_length(text) <= 280",
            name=op.f("ck_matchmaking_pair_quips_text_length"),
        ),
        sa.CheckConstraint(
            "status <> 'ready' OR text IS NOT NULL",
            name=op.f("ck_matchmaking_pair_quips_ready_has_text"),
        ),
        sa.CheckConstraint(
            "generations >= 1 AND attempts >= 1 AND day_calls >= 1",
            name=op.f("ck_matchmaking_pair_quips_counts"),
        ),
    )
    op.create_index(
        "ix_matchmaking_pair_quips_generated_at", "matchmaking_pair_quips", ["generated_at"]
    )
    op.create_index("ix_matchmaking_pair_quips_called_on", "matchmaking_pair_quips", ["called_on"])


def downgrade() -> None:
    op.drop_table("matchmaking_pair_quips")
