"""SQLAlchemy models of the chat module (mirror migration 0009_chat; contract 09 §2).

One conversation per match (`match_id` is both PK and the composite FK to `matches`), so its two
members are exactly the match's. Messages never store the sender's account id: `sender_side` is
structurally one of the two members. Only `chat` writes these tables.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")


class ConversationModel(Base):
    __tablename__ = "chat_conversations"

    match_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True)
    account_low: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    account_high: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    last_seq: Mapped[int] = mapped_column(sa.BigInteger, nullable=False, server_default="0")
    last_message_at: Mapped[datetime | None] = mapped_column(_TZ)
    last_activity_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    low_read_seq: Mapped[int] = mapped_column(sa.BigInteger, nullable=False, server_default="0")
    high_read_seq: Mapped[int] = mapped_column(sa.BigInteger, nullable=False, server_default="0")
    low_unread: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    high_unread: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")

    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["match_id", "account_low", "account_high"],
            ["matches.id", "matches.account_low", "matches.account_high"],
            ondelete="CASCADE",
            name="fk_chat_conversations_match_members",
        ),
        sa.CheckConstraint("account_low < account_high", name="canonical_order"),
        sa.CheckConstraint("last_seq >= 0", name="last_seq"),
        sa.CheckConstraint("low_read_seq >= 0 AND low_read_seq <= last_seq", name="low_read_seq"),
        sa.CheckConstraint(
            "high_read_seq >= 0 AND high_read_seq <= last_seq", name="high_read_seq"
        ),
        sa.CheckConstraint("low_unread >= 0", name="low_unread"),
        sa.CheckConstraint("high_unread >= 0", name="high_unread"),
        sa.Index(
            "ix_chat_conversations_low_activity",
            "account_low",
            sa.text("last_activity_at DESC"),
            sa.text("match_id DESC"),
        ),
        sa.Index(
            "ix_chat_conversations_high_activity",
            "account_high",
            sa.text("last_activity_at DESC"),
            sa.text("match_id DESC"),
        ),
        sa.Index(  # reputation capture cursor (migration 0010)
            "ix_chat_conversations_last_message",
            "last_message_at",
            postgresql_where=sa.text("last_message_at IS NOT NULL"),
        ),
    )


class MessageModel(Base):
    __tablename__ = "chat_messages"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid,
        sa.ForeignKey("chat_conversations.match_id", ondelete="CASCADE"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(sa.BigInteger, nullable=False)
    sender_side: Mapped[str] = mapped_column(sa.Text, nullable=False)
    body: Mapped[str] = mapped_column(sa.Text, nullable=False)
    client_message_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint("seq >= 1", name="seq"),
        sa.CheckConstraint("sender_side IN ('low', 'high')", name="sender_side"),
        sa.CheckConstraint("char_length(body) BETWEEN 1 AND 2000", name="body_length"),
        sa.UniqueConstraint("conversation_id", "seq", name="uq_chat_messages_seq"),
        sa.UniqueConstraint(
            "conversation_id",
            "sender_side",
            "client_message_id",
            name="uq_chat_messages_client_message",
        ),
    )
