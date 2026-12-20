"""chat: conversations and messages between the two people of a match

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-20

Phase 9 (ADR 0024). Adds `uq_matches_id_members` (target of the composite FK that makes a
conversation's members exactly the match's), the tables `chat_conversations` (one per match, same
id) and `chat_messages`, and widens the `moderation_evidence.kind` CHECK with `message_snapshot`.
Conversations of the ACTIVE matches that already exist are created here; the others are
materialised on first use (idempotent `INSERT ... ON CONFLICT DO NOTHING`).

Downgrade DELETES every conversation, message and `message_snapshot` evidence (local databases
only) and restores the Phase 8 CHECK. No Phase 1-8 row is touched otherwise.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EVIDENCE_OLD = "kind IN ('profile_snapshot', 'photo_reference', 'interaction_reference')"
_EVIDENCE_NEW = (
    "kind IN ('profile_snapshot', 'photo_reference', 'interaction_reference', 'message_snapshot')"
)


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_matches_id_members", "matches", ["id", "account_low", "account_high"]
    )
    op.create_table(
        "chat_conversations",
        sa.Column("match_id", sa.Uuid(), nullable=False),
        sa.Column("account_low", sa.Uuid(), nullable=False),
        sa.Column("account_high", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_seq", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("low_read_seq", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("high_read_seq", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("low_unread", sa.Integer(), server_default="0", nullable=False),
        sa.Column("high_unread", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint(
            "account_low < account_high", name=op.f("ck_chat_conversations_canonical_order")
        ),
        sa.CheckConstraint("last_seq >= 0", name=op.f("ck_chat_conversations_last_seq")),
        sa.CheckConstraint(
            "low_read_seq >= 0 AND low_read_seq <= last_seq",
            name=op.f("ck_chat_conversations_low_read_seq"),
        ),
        sa.CheckConstraint(
            "high_read_seq >= 0 AND high_read_seq <= last_seq",
            name=op.f("ck_chat_conversations_high_read_seq"),
        ),
        sa.CheckConstraint("low_unread >= 0", name=op.f("ck_chat_conversations_low_unread")),
        sa.CheckConstraint("high_unread >= 0", name=op.f("ck_chat_conversations_high_unread")),
        sa.ForeignKeyConstraint(
            ["account_low"],
            ["accounts.id"],
            name=op.f("fk_chat_conversations_account_low_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["account_high"],
            ["accounts.id"],
            name=op.f("fk_chat_conversations_account_high_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["match_id", "account_low", "account_high"],
            ["matches.id", "matches.account_low", "matches.account_high"],
            name="fk_chat_conversations_match_members",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("match_id", name=op.f("pk_chat_conversations")),
    )
    op.create_index(
        "ix_chat_conversations_low_activity",
        "chat_conversations",
        [
            "account_low",
            sa.literal_column("last_activity_at DESC"),
            sa.literal_column("match_id DESC"),
        ],
    )
    op.create_index(
        "ix_chat_conversations_high_activity",
        "chat_conversations",
        [
            "account_high",
            sa.literal_column("last_activity_at DESC"),
            sa.literal_column("match_id DESC"),
        ],
    )
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("sender_side", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("client_message_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("seq >= 1", name=op.f("ck_chat_messages_seq")),
        sa.CheckConstraint(
            "sender_side IN ('low', 'high')", name=op.f("ck_chat_messages_sender_side")
        ),
        sa.CheckConstraint(
            "char_length(body) BETWEEN 1 AND 2000", name=op.f("ck_chat_messages_body_length")
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["chat_conversations.match_id"],
            name=op.f("fk_chat_messages_conversation_id_chat_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
        sa.UniqueConstraint("conversation_id", "seq", name="uq_chat_messages_seq"),
        sa.UniqueConstraint(
            "conversation_id",
            "sender_side",
            "client_message_id",
            name="uq_chat_messages_client_message",
        ),
    )
    op.drop_constraint(op.f("ck_moderation_evidence_kind"), "moderation_evidence", type_="check")
    op.create_check_constraint(
        op.f("ck_moderation_evidence_kind"), "moderation_evidence", _EVIDENCE_NEW
    )
    # Conversations of the matches that are active today (the rest are created on first use).
    op.execute(
        "INSERT INTO chat_conversations (match_id, account_low, account_high, created_at,"
        " last_activity_at) SELECT id, account_low, account_high, created_at, created_at"
        " FROM matches WHERE status = 'active' ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.execute("DELETE FROM moderation_evidence WHERE kind = 'message_snapshot'")
    op.drop_constraint(op.f("ck_moderation_evidence_kind"), "moderation_evidence", type_="check")
    op.create_check_constraint(
        op.f("ck_moderation_evidence_kind"), "moderation_evidence", _EVIDENCE_OLD
    )
    op.drop_table("chat_messages")
    op.drop_index("ix_chat_conversations_high_activity", table_name="chat_conversations")
    op.drop_index("ix_chat_conversations_low_activity", table_name="chat_conversations")
    op.drop_table("chat_conversations")
    op.drop_constraint("uq_matches_id_members", "matches", type_="unique")
