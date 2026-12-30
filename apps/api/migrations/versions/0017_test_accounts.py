"""controlled test accounts: `accounts.is_test_account` (Phase 14, ADR 0032)

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-30

Adds the persistent flag of a *controlled test account* (`*full@example.com`) with a CHECK that
ties it to the pattern, and a partial index for the cohort filters. Backfill: every existing
account whose email matches the pattern is flagged. The backfill NEVER verifies an account nor
touches credentials, sessions or data: an unverified look-alike sign-up stays unverified (and,
since `example.com` receives no mail, it can never be verified). Downgrade drops the column.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Kept literally (a migration must not change when the application code changes).
_PATTERN = r"^[a-z0-9._-]*full@example\.com$"


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("is_test_account", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        sa.text("UPDATE accounts SET is_test_account = true WHERE email ~ :p").bindparams(
            p=_PATTERN
        )
    )
    op.create_check_constraint(
        op.f("ck_accounts_test_account_pattern"),
        "accounts",
        f"NOT is_test_account OR email IS NULL OR email ~ '{_PATTERN}'",
    )
    op.create_index(
        "ix_accounts_test_accounts",
        "accounts",
        ["id"],
        postgresql_where=sa.text("is_test_account"),
    )


def downgrade() -> None:
    op.drop_index("ix_accounts_test_accounts", table_name="accounts")
    op.drop_constraint(op.f("ck_accounts_test_account_pattern"), "accounts", type_="check")
    op.drop_column("accounts", "is_test_account")
