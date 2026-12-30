"""ORM model of `matchmaking_pair_quips` (mirrors migration 0015_pair_quips).

One row per canonical pair. It stores the sentence, the SHA-256 of the context it came from and
the generation bookkeeping; NEVER the context that was sent to the provider. Since 0016 it may
also keep the last REJECTED output and the rule that rejected it (analysis; QUIP_STORE_REJECTED).
"""

import uuid
from datetime import date, datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base
from cupid_api.modules.matchmaking.infrastructure.models import PairModel

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")
QUIP_STATUSES_SQL = "'generating', 'ready', 'failed'"


class PairQuipModel(Base):
    __tablename__ = "matchmaking_pair_quips"

    pair_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey(PairModel.id, ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(sa.Text, nullable=False)
    text: Mapped[str | None] = mapped_column(sa.Text)
    context_fingerprint: Mapped[str] = mapped_column(sa.CHAR(64), nullable=False)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    provider: Mapped[str] = mapped_column(sa.Text, nullable=False)
    model: Mapped[str | None] = mapped_column(sa.Text)
    generations: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    claim_token: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(_TZ)
    next_attempt_at: Mapped[datetime | None] = mapped_column(_TZ)
    last_error: Mapped[str | None] = mapped_column(sa.Text)
    rejected_output: Mapped[str | None] = mapped_column(sa.Text)
    rejected_rule: Mapped[str | None] = mapped_column(sa.Text)
    rejected_at: Mapped[datetime | None] = mapped_column(_TZ)
    # Provider calls of this row on `called_on` (UTC): their sum is the daily cap.
    called_on: Mapped[date] = mapped_column(sa.Date, nullable=False)
    day_calls: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    generated_at: Mapped[datetime | None] = mapped_column(_TZ)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"status IN ({QUIP_STATUSES_SQL})", name="status"),
        sa.CheckConstraint("text IS NULL OR char_length(text) <= 280", name="text_length"),
        sa.CheckConstraint("status <> 'ready' OR text IS NOT NULL", name="ready_has_text"),
        sa.CheckConstraint(
            "rejected_output IS NULL OR char_length(rejected_output) <= 1000",
            name="rejected_length",
        ),
        sa.CheckConstraint("generations >= 1 AND attempts >= 1 AND day_calls >= 1", name="counts"),
        sa.Index("ix_matchmaking_pair_quips_generated_at", "generated_at"),
        sa.Index("ix_matchmaking_pair_quips_called_on", "called_on"),
    )
