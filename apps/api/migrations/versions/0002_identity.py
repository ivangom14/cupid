"""identity: accounts, credentials, sessions, challenges, consents, security events

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TZ = sa.DateTime(timezone=True)
NOW = sa.text("now()")


def _account_fk() -> sa.Column[object]:
    return sa.Column(
        "account_id",
        sa.Uuid,
        sa.ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("email", sa.Text),
        sa.Column("email_verified_at", TZ),
        sa.Column("status", sa.Text, nullable=False, server_default="active"),
        sa.Column("age_status", sa.Text, nullable=False, server_default="undeclared"),
        sa.Column("birth_date", sa.Date),
        sa.Column("age_declared_at", TZ),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("updated_at", TZ, nullable=False, server_default=NOW),
        sa.Column("disabled_at", TZ),
        sa.Column("deleted_at", TZ),
        sa.CheckConstraint("status IN ('active', 'disabled', 'deleted')", name="status"),
        sa.CheckConstraint(
            "age_status IN ('undeclared', 'declared', 'verified')", name="age_status"
        ),
        sa.CheckConstraint("email IS NULL OR email = lower(email)", name="email_lowercase"),
        sa.CheckConstraint("email IS NULL OR char_length(email) <= 254", name="email_length"),
        sa.CheckConstraint(
            "status <> 'deleted' OR (email IS NULL AND birth_date IS NULL"
            " AND deleted_at IS NOT NULL)",
            name="deleted_has_no_personal_data",
        ),
    )
    op.create_index(
        "uq_accounts_email_active",
        "accounts",
        ["email"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "password_credentials",
        sa.Column(
            "account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("updated_at", TZ, nullable=False, server_default=NOW),
    )

    op.create_table(
        "auth_identities",
        sa.Column("id", sa.Uuid, primary_key=True),
        _account_fk(),
        sa.Column("provider", sa.Text, nullable=False),
        sa.Column("subject", sa.Text, nullable=False),
        sa.Column("email_hint", sa.Text),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.CheckConstraint("provider IN ('apple', 'google')", name="provider"),
        sa.UniqueConstraint("provider", "subject", name="uq_auth_identities_provider_subject"),
        sa.UniqueConstraint("account_id", "provider", name="uq_auth_identities_account_provider"),
    )

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Uuid, primary_key=True),
        _account_fk(),
        sa.Column("client_type", sa.Text, nullable=False),
        sa.Column("device_label", sa.Text),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("last_seen_at", TZ, nullable=False, server_default=NOW),
        sa.Column("absolute_expires_at", TZ, nullable=False),
        sa.Column("revoked_at", TZ),
        sa.Column("revoked_reason", sa.Text),
        sa.CheckConstraint("client_type IN ('native', 'web')", name="client_type"),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoked_reason IS NULL)", name="revoked_consistent"
        ),
    )
    op.create_index("ix_auth_sessions_account_id", "auth_sessions", ["account_id"])

    op.create_table(
        "auth_refresh_tokens",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "session_id",
            sa.Uuid,
            sa.ForeignKey("auth_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.LargeBinary, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("expires_at", TZ, nullable=False),
        sa.Column("used_at", TZ),
        sa.UniqueConstraint("token_hash", name="uq_auth_refresh_tokens_token_hash"),
        sa.CheckConstraint("octet_length(token_hash) = 32", name="token_hash_sha256"),
    )
    op.create_index("ix_auth_refresh_tokens_session_id", "auth_refresh_tokens", ["session_id"])

    op.create_table(
        "email_challenges",
        sa.Column("id", sa.Uuid, primary_key=True),
        _account_fk(),
        sa.Column("purpose", sa.Text, nullable=False),
        sa.Column("code_hash", sa.LargeBinary, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("expires_at", TZ, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("consumed_at", TZ),
        sa.CheckConstraint("purpose IN ('verify_email', 'reset_password')", name="purpose"),
        sa.CheckConstraint("attempts >= 0", name="attempts_nonnegative"),
    )
    op.create_index(
        "uq_email_challenges_active",
        "email_challenges",
        ["account_id", "purpose"],
        unique=True,
        postgresql_where=sa.text("consumed_at IS NULL"),
    )

    op.create_table(
        "oidc_nonces",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("nonce_hash", sa.LargeBinary, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("expires_at", TZ, nullable=False),
        sa.Column("consumed_at", TZ),
        sa.UniqueConstraint("nonce_hash", name="uq_oidc_nonces_nonce_hash"),
        sa.CheckConstraint("octet_length(nonce_hash) = 32", name="nonce_hash_sha256"),
    )

    op.create_table(
        "consent_records",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        _account_fk(),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("version", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("recorded_at", TZ, nullable=False, server_default=NOW),
        sa.CheckConstraint(
            "kind IN ('terms_of_use', 'privacy_notice', 'adult_declaration',"
            " 'sensitive_profile_data', 'marketing_emails')",
            name="kind",
        ),
        sa.CheckConstraint("status IN ('accepted', 'withdrawn')", name="status"),
    )
    op.create_index("ix_consent_records_account_id_kind", "consent_records", ["account_id", "kind"])

    op.create_table(
        "security_events",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("account_id", sa.Uuid, sa.ForeignKey("accounts.id", ondelete="SET NULL")),
        sa.Column("event_type", sa.Text, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("details", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_index("ix_security_events_account_id", "security_events", ["account_id"])
    op.create_index("ix_security_events_created_at", "security_events", ["created_at"])


def downgrade() -> None:
    for table in (
        "security_events",
        "consent_records",
        "oidc_nonces",
        "email_challenges",
        "auth_refresh_tokens",
        "auth_sessions",
        "auth_identities",
        "password_credentials",
        "accounts",
    ):
        op.drop_table(table)
