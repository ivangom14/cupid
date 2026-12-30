"""quip rejections: keep the last rejected output of a pair for analysis (S1, quip-2)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-30

Adds three nullable columns to `matchmaking_pair_quips`: the last provider output that failed
validation (at most 1000 characters), the rule that rejected it and when. Only written when
QUIP_STORE_REJECTED is on (default: development/test). Existing rows are untouched; downgrade
drops only the new columns.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "matchmaking_pair_quips"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("rejected_output", sa.Text(), nullable=True))
    op.add_column(_TABLE, sa.Column("rejected_rule", sa.Text(), nullable=True))
    op.add_column(_TABLE, sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        op.f("ck_matchmaking_pair_quips_rejected_length"),
        _TABLE,
        "rejected_output IS NULL OR char_length(rejected_output) <= 1000",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_matchmaking_pair_quips_rejected_length"), _TABLE, type_="check")
    op.drop_column(_TABLE, "rejected_at")
    op.drop_column(_TABLE, "rejected_rule")
    op.drop_column(_TABLE, "rejected_output")
