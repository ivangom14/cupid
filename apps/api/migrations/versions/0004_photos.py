"""photos: profile_photos (state machine, deferrable positions, framing metadata)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TZ = sa.DateTime(timezone=True)
NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "profile_photos",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("client_upload_id", sa.Uuid, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="pending_upload"),
        sa.Column("position", sa.SmallInteger),
        sa.Column(
            "replaces_photo_id",
            sa.Uuid,
            sa.ForeignKey("profile_photos.id", ondelete="SET NULL"),
        ),
        sa.Column("storage_key", sa.Text, nullable=False),
        sa.Column("mime_type", sa.Text, nullable=False, server_default="image/webp"),
        sa.Column("width", sa.Integer),
        sa.Column("height", sa.Integer),
        sa.Column("byte_size", sa.Integer),
        sa.Column("crop_x", sa.Double),
        sa.Column("crop_y", sa.Double),
        sa.Column("crop_width", sa.Double),
        sa.Column("crop_height", sa.Double),
        sa.Column("moderation_status", sa.Text, nullable=False, server_default="not_reviewed"),
        sa.Column("failure_code", sa.Text),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("updated_at", TZ, nullable=False, server_default=NOW),
        sa.Column("ready_at", TZ),
        sa.Column("deleted_at", TZ),
        sa.CheckConstraint(
            "status IN ('pending_upload', 'processing', 'ready', 'failed', 'deleted')",
            name="status",
        ),
        sa.CheckConstraint(
            "moderation_status IN ('not_reviewed', 'approved', 'rejected')",
            name="moderation_status",
        ),
        sa.CheckConstraint("position BETWEEN 0 AND 5", name="position_range"),
        sa.CheckConstraint("status <> 'ready' OR position IS NOT NULL", name="ready_has_position"),
        sa.CheckConstraint("status = 'ready' OR position IS NULL", name="position_only_ready"),
        sa.CheckConstraint(
            "status <> 'ready' OR (width IS NOT NULL AND height IS NOT NULL"
            " AND byte_size IS NOT NULL AND ready_at IS NOT NULL)",
            name="ready_has_image",
        ),
        sa.CheckConstraint(
            "status <> 'deleted' OR deleted_at IS NOT NULL", name="deleted_has_date"
        ),
        sa.CheckConstraint(
            "(crop_x IS NULL AND crop_y IS NULL AND crop_width IS NULL AND crop_height IS NULL)"
            " OR (crop_x IS NOT NULL AND crop_y IS NOT NULL AND crop_width IS NOT NULL"
            " AND crop_height IS NOT NULL)",
            name="crop_all_or_none",
        ),
        sa.CheckConstraint("storage_key ~ '^[0-9a-f]{32}$'", name="storage_key_format"),
        sa.UniqueConstraint("storage_key", name="uq_profile_photos_storage_key"),
        sa.UniqueConstraint(
            "account_id", "client_upload_id", name="uq_profile_photos_client_upload"
        ),
        sa.UniqueConstraint(
            "account_id",
            "position",
            name="uq_profile_photos_position",
            deferrable=True,
            initially="IMMEDIATE",
        ),
    )
    op.create_index("ix_profile_photos_account_status", "profile_photos", ["account_id", "status"])
    op.create_index(
        "ix_profile_photos_deleted_at",
        "profile_photos",
        ["deleted_at"],
        postgresql_where=sa.text("status = 'deleted'"),
    )


def downgrade() -> None:
    op.drop_index("ix_profile_photos_deleted_at", table_name="profile_photos")
    op.drop_index("ix_profile_photos_account_status", table_name="profile_photos")
    op.drop_table("profile_photos")
