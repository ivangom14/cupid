"""SQLAlchemy models of the identity module (mirrors migration 0002_identity).

Hashes are `bytea`; every timestamp is `timestamptz` in UTC and comes from the injectable clock.
`consent_records` and `security_events` are append-only logs (identity PK for ordering).
"""

import uuid
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base
from cupid_api.modules.identity.domain.phone import E164_SQL_PATTERN
from cupid_api.modules.identity.domain.test_accounts import SQL_PATTERN as TEST_ACCOUNT_SQL_PATTERN

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)


def _account_fk() -> Mapped[uuid.UUID]:
    return mapped_column(sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)


class AccountModel(Base):
    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str | None] = mapped_column(sa.Text)
    email_verified_at: Mapped[datetime | None] = mapped_column(_TZ)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="active")
    age_status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="undeclared")
    birth_date: Mapped[date | None] = mapped_column(sa.Date)
    # Phase 15: an under-18 declaration locks further declarations (the account can be deleted).
    age_rejected_at: Mapped[datetime | None] = mapped_column(_TZ)
    age_declared_at: Mapped[datetime | None] = mapped_column(_TZ)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    disabled_at: Mapped[datetime | None] = mapped_column(_TZ)
    deleted_at: Mapped[datetime | None] = mapped_column(_TZ)
    # Phase 14 (ADR 0032): controlled test account (own cohort, no email, excluded from stats).
    # Set only by the test-accounts CLI / migration backfill; the CHECK ties it to the pattern.
    is_test_account: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )
    # Phase 14B (ADR 0033): verified mobile number in E.164 (only stored once proven by SMS code).
    phone: Mapped[str | None] = mapped_column(sa.Text)
    phone_verified_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint("status IN ('active', 'disabled', 'deleted')", name="status"),
        sa.CheckConstraint(
            f"NOT is_test_account OR email IS NULL OR email ~ '{TEST_ACCOUNT_SQL_PATTERN}'",
            name="test_account_pattern",
        ),
        sa.CheckConstraint(
            "age_status IN ('undeclared', 'declared', 'verified')", name="age_status"
        ),
        sa.CheckConstraint("email IS NULL OR email = lower(email)", name="email_lowercase"),
        sa.CheckConstraint("email IS NULL OR char_length(email) <= 254", name="email_length"),
        sa.CheckConstraint(
            "status <> 'deleted' OR (email IS NULL AND birth_date IS NULL AND phone IS NULL"
            " AND deleted_at IS NOT NULL)",
            name="deleted_has_no_personal_data",
        ),
        sa.CheckConstraint(f"phone IS NULL OR phone ~ '{E164_SQL_PATTERN}'", name="phone_e164"),
        sa.CheckConstraint(
            "(phone IS NULL) = (phone_verified_at IS NULL)", name="phone_verified_consistent"
        ),
        sa.Index(
            "uq_accounts_phone_active",
            "phone",
            unique=True,
            postgresql_where=sa.text("deleted_at IS NULL AND phone IS NOT NULL"),
        ),
        sa.Index("ix_accounts_test_accounts", "id", postgresql_where=sa.text("is_test_account")),
        sa.Index(
            "uq_accounts_email_active",
            "email",
            unique=True,
            postgresql_where=sa.text("deleted_at IS NULL"),
        ),
    )


class PasswordCredentialModel(Base):
    __tablename__ = "password_credentials"

    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    password_hash: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)


class AuthIdentityModel(Base):
    __tablename__ = "auth_identities"

    id: Mapped[uuid.UUID] = _uuid_pk()
    account_id: Mapped[uuid.UUID] = _account_fk()
    provider: Mapped[str] = mapped_column(sa.Text, nullable=False)
    subject: Mapped[str] = mapped_column(sa.Text, nullable=False)
    email_hint: Mapped[str | None] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint("provider IN ('apple', 'google')", name="provider"),
        sa.UniqueConstraint("provider", "subject", name="uq_auth_identities_provider_subject"),
        sa.UniqueConstraint("account_id", "provider", name="uq_auth_identities_account_provider"),
    )


class AuthSessionModel(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    account_id: Mapped[uuid.UUID] = _account_fk()
    client_type: Mapped[str] = mapped_column(sa.Text, nullable=False)
    device_label: Mapped[str | None] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    last_seen_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    absolute_expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(_TZ)
    revoked_reason: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        sa.CheckConstraint("client_type IN ('native', 'web')", name="client_type"),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoked_reason IS NULL)", name="revoked_consistent"
        ),
        sa.Index("ix_auth_sessions_account_id", "account_id"),
    )


class AuthRefreshTokenModel(Base):
    __tablename__ = "auth_refresh_tokens"

    id: Mapped[uuid.UUID] = _uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("auth_sessions.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.UniqueConstraint("token_hash", name="uq_auth_refresh_tokens_token_hash"),
        sa.CheckConstraint("octet_length(token_hash) = 32", name="token_hash_sha256"),
        sa.Index("ix_auth_refresh_tokens_session_id", "session_id"),
    )


class EmailChallengeModel(Base):
    __tablename__ = "email_challenges"

    id: Mapped[uuid.UUID] = _uuid_pk()
    account_id: Mapped[uuid.UUID] = _account_fk()
    purpose: Mapped[str] = mapped_column(sa.Text, nullable=False)
    code_hash: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    consumed_at: Mapped[datetime | None] = mapped_column(_TZ)
    # Phase 14B: address being added to an account (`add_email`); NULL for the other purposes.
    target_email: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        sa.CheckConstraint(
            "purpose IN ('verify_email', 'reset_password', 'add_email', 'delete_account')",
            name="purpose",
        ),
        sa.CheckConstraint(
            "(purpose = 'add_email') = (target_email IS NOT NULL)", name="target_email_purpose"
        ),
        sa.CheckConstraint("attempts >= 0", name="attempts_nonnegative"),
        # At most one live challenge per account and purpose.
        sa.Index(
            "uq_email_challenges_active",
            "account_id",
            "purpose",
            unique=True,
            postgresql_where=sa.text("consumed_at IS NULL"),
        ),
    )


class PhoneChallengeModel(Base):
    """Phase 14B: one-time SMS code. The number is kept only as a keyed HMAC (`phone_hash`).

    `sign_in`: anyone (account_id NULL) proving a number to sign in or sign up.
    `link`: an authenticated account adding/replacing its number (account_id set).
    """

    __tablename__ = "phone_challenges"

    id: Mapped[uuid.UUID] = _uuid_pk()
    purpose: Mapped[str] = mapped_column(sa.Text, nullable=False)
    phone_hash: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE")
    )
    code_hash: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    consumed_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint("purpose IN ('sign_in', 'link', 'delete_account')", name="purpose"),
        sa.CheckConstraint(
            "(purpose IN ('link', 'delete_account')) = (account_id IS NOT NULL)",
            name="account_matches_purpose",
        ),
        sa.CheckConstraint("attempts >= 0", name="attempts_nonnegative"),
        sa.CheckConstraint("octet_length(phone_hash) = 32", name="phone_hash_sha256"),
        sa.CheckConstraint("octet_length(code_hash) = 32", name="code_hash_sha256"),
        # At most one live code per number for sign-in, and one per account for linking.
        sa.Index(
            "uq_phone_challenges_sign_in_active",
            "phone_hash",
            unique=True,
            postgresql_where=sa.text("consumed_at IS NULL AND purpose = 'sign_in'"),
        ),
        sa.Index(
            "uq_phone_challenges_link_active",
            "account_id",
            unique=True,
            postgresql_where=sa.text("consumed_at IS NULL AND purpose = 'link'"),
        ),
        # Phase 15: one live deletion code per account (public web deletion page).
        sa.Index(
            "uq_phone_challenges_delete_active",
            "account_id",
            unique=True,
            postgresql_where=sa.text("consumed_at IS NULL AND purpose = 'delete_account'"),
        ),
        sa.Index("ix_phone_challenges_phone_hash_created", "phone_hash", "created_at"),
        sa.Index("ix_phone_challenges_created_at", "created_at"),
    )


class OidcNonceModel(Base):
    __tablename__ = "oidc_nonces"

    id: Mapped[uuid.UUID] = _uuid_pk()
    nonce_hash: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.UniqueConstraint("nonce_hash", name="uq_oidc_nonces_nonce_hash"),
        sa.CheckConstraint("octet_length(nonce_hash) = 32", name="nonce_hash_sha256"),
    )


class ConsentRecordModel(Base):
    """Append-only consent history (kept after account deletion: proof without personal data)."""

    __tablename__ = "consent_records"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    account_id: Mapped[uuid.UUID] = _account_fk()
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    # Phase 15: where the change happened (NULL on rows recorded before it existed).
    context: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        sa.CheckConstraint(
            "context IS NULL OR context IN ('sign_up', 'account_settings', 'password_reset',"
            " 'support', 'system')",
            name="context",
        ),
        sa.CheckConstraint(
            "kind IN ('terms_of_use', 'privacy_notice', 'adult_declaration',"
            " 'sensitive_profile_data', 'marketing_emails')",
            name="kind",
        ),
        sa.CheckConstraint("status IN ('accepted', 'withdrawn')", name="status"),
        sa.Index("ix_consent_records_account_id_kind", "account_id", "kind"),
    )


class SecurityEventModel(Base):
    """Security audit trail without personal data (no email, IP or user agent). 180 days."""

    __tablename__ = "security_events"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )

    __table_args__ = (
        sa.Index("ix_security_events_account_id", "account_id"),
        sa.Index("ix_security_events_created_at", "created_at"),
    )


class AccountDeletionReceiptModel(Base):
    """Phase 15: status lookup of a completed deletion (app or public web page).

    Holds no personal data: the (tombstoned) account id, the SHA-256 of a random receipt token
    handed to the person once, the channel and dates. Purged at `expires_at` (30 days).
    """

    __tablename__ = "account_deletion_receipts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    account_id: Mapped[uuid.UUID] = _account_fk()
    token_hash: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False, unique=True)
    channel: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)

    __table_args__ = (
        sa.CheckConstraint("channel IN ('app', 'web')", name="channel"),
        sa.CheckConstraint("octet_length(token_hash) = 32", name="token_hash_sha256"),
        sa.Index("ix_account_deletion_receipts_expires_at", "expires_at"),
    )
