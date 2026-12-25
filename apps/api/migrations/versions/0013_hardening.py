"""hardening: suspension-evasion guards (B-01) and a partial index for stale push claims (A-08)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-25

Phase 13 (ADR 0028). Adds `evasion_guards` and `evasion_key_versions` (safety module) and one
partial index on `notification_deliveries`. No existing row is changed; downgrade drops only what
this adds.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "evasion_guards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("restriction_id", sa.Uuid(), nullable=False),
        sa.Column("identifier_kind", sa.Text(), nullable=False),
        sa.Column("digest", sa.LargeBinary(), nullable=True),
        sa.Column("key_version", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="active", nullable=False),
        sa.Column("created_at", _TZ, server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", _TZ, nullable=True),
        sa.Column("released_at", _TZ, nullable=True),
        sa.CheckConstraint(
            "identifier_kind IN ('email', 'oidc')", name=op.f("ck_evasion_guards_identifier_kind")
        ),
        sa.CheckConstraint(
            "status IN ('active', 'released')", name=op.f("ck_evasion_guards_status")
        ),
        sa.CheckConstraint(
            "(status = 'active' AND digest IS NOT NULL AND octet_length(digest) = 32"
            " AND released_at IS NULL)"
            " OR (status = 'released' AND digest IS NULL AND released_at IS NOT NULL)",
            name=op.f("ck_evasion_guards_state"),
        ),
        sa.ForeignKeyConstraint(
            ["restriction_id"],
            ["account_restrictions.id"],
            name=op.f("fk_evasion_guards_restriction_id_account_restrictions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evasion_guards")),
        sa.UniqueConstraint(
            "restriction_id", "identifier_kind", "key_version", "digest", name="uq_evasion_guards"
        ),
    )
    op.create_index(
        "ix_evasion_guards_lookup",
        "evasion_guards",
        ["key_version", "digest"],
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index("ix_evasion_guards_restriction", "evasion_guards", ["restriction_id"])
    op.create_index(
        "ix_evasion_guards_expires",
        "evasion_guards",
        ["expires_at"],
        postgresql_where=sa.text("expires_at IS NOT NULL"),
    )
    op.create_table(
        "evasion_key_versions",
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("check_value", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", _TZ, server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("version", name=op.f("pk_evasion_key_versions")),
    )
    # A-08: `reclaim_stale` scans claims stuck in `processing` on every tick.
    op.create_index(
        "ix_notification_deliveries_processing",
        "notification_deliveries",
        ["claimed_at"],
        postgresql_where=sa.text("status = 'processing'"),
    )


def downgrade() -> None:
    op.drop_index("ix_notification_deliveries_processing", table_name="notification_deliveries")
    op.drop_table("evasion_key_versions")
    op.drop_table("evasion_guards")
