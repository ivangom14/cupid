"""SQLAlchemy model of `profile_photos` (mirrors migration 0004_photos)."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")


class ProfilePhotoModel(Base):
    __tablename__ = "profile_photos"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    client_upload_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="pending_upload")
    position: Mapped[int | None] = mapped_column(sa.SmallInteger)
    replaces_photo_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("profile_photos.id", ondelete="SET NULL")
    )
    storage_key: Mapped[str] = mapped_column(sa.Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="image/webp")
    width: Mapped[int | None] = mapped_column(sa.Integer)
    height: Mapped[int | None] = mapped_column(sa.Integer)
    byte_size: Mapped[int | None] = mapped_column(sa.Integer)
    crop_x: Mapped[float | None] = mapped_column(sa.Double)
    crop_y: Mapped[float | None] = mapped_column(sa.Double)
    crop_width: Mapped[float | None] = mapped_column(sa.Double)
    crop_height: Mapped[float | None] = mapped_column(sa.Double)
    moderation_status: Mapped[str] = mapped_column(
        sa.Text, nullable=False, server_default="not_reviewed"
    )
    # Phase 8 (ADR 0023): when moderation last changed `moderation_status`, and a legal/evidence
    # hold that keeps the ORIGINAL file (never a copy) until this instant even after deletion.
    moderated_at: Mapped[datetime | None] = mapped_column(_TZ)
    moderation_hold_until: Mapped[datetime | None] = mapped_column(_TZ)
    failure_code: Mapped[str | None] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    ready_at: Mapped[datetime | None] = mapped_column(_TZ)
    deleted_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('pending_upload', 'processing', 'ready', 'failed', 'deleted')",
            name="status",
        ),
        sa.CheckConstraint(
            "moderation_status IN ('not_reviewed', 'approved', 'rejected', 'restricted',"
            " 'removed', 'needs_review')",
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
        sa.Index("ix_profile_photos_account_status", "account_id", "status"),
        # Phase 8: moderators' review queue of new photos (ADR 0023).
        sa.Index(
            "ix_profile_photos_review_queue",
            "created_at",
            postgresql_where=sa.text("status = 'ready' AND moderation_status = 'not_reviewed'"),
        ),
        sa.Index(
            "ix_profile_photos_deleted_at",
            "deleted_at",
            postgresql_where=sa.text("status = 'deleted'"),
        ),
        # FK index (migration 0005): without it every deleted photo scans the table for
        # `ON DELETE SET NULL`, making account deletion O(photos²) (found by the Phase 5 bench).
        sa.Index(
            "ix_profile_photos_replaces_photo_id",
            "replaces_photo_id",
            postgresql_where=sa.text("replaces_photo_id IS NOT NULL"),
        ),
    )
