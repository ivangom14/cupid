"""production readiness: mod-2, admin MFA, age lock, consent context, web deletion (Phase 15)

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-31

- Report categories `mod-2`: `impersonation`, `extortion`, `non_consensual_intimate`,
  `child_sexual_exploitation` (CHECK of reports and cases).
- `moderation_actions.justification` and `moderation_cases.resolution_justification`: internal
  justification (never shown to users, never copied into the audit log). NULL on old rows.
- Admin MFA (ADR 0034): `admin_mfa_factors` (TOTP secret encrypted with AES-GCM outside the DB key),
  `admin_mfa_recovery_codes` (SHA-256 only), `admin_mfa_sessions` (elevated sessions).
- `accounts.age_rejected_at`: an under-18 declaration locks further declarations.
- `consent_records.context`: where a consent change happened.
- Challenge purpose `delete_account` (email and phone) for the public web deletion page.
- `account_deletion_receipts`: status lookup of a deletion without personal data (token hash only).

No existing row changes meaning: new columns start NULL/default.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")

# Kept literally (a migration must not change when the application code changes).
_CATEGORIES_V1 = (
    "fake_profile", "underage", "harassment", "threats", "hate", "inappropriate_photos",
    "sexual_content", "unauthorized_photos", "scam", "spam", "abusive_behaviour", "safety_risk",
    "other",
)  # fmt: skip
_CATEGORIES_V2 = (
    *_CATEGORIES_V1,
    "impersonation",
    "extortion",
    "non_consensual_intimate",
    "child_sexual_exploitation",
)


def _in(values: Sequence[str]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _replace_check(table: str, name: str, condition: str) -> None:
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, condition)


def upgrade() -> None:
    # ---- moderation: categories mod-2, justifications
    for table in ("moderation_reports", "moderation_cases"):
        _replace_check(table, f"ck_{table}_category", f"category IN ({_in(_CATEGORIES_V2)})")
    op.add_column("moderation_actions", sa.Column("justification", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_moderation_actions_justification_length"),
        "moderation_actions",
        "justification IS NULL OR char_length(justification) BETWEEN 10 AND 1000",
    )
    op.add_column(
        "moderation_cases", sa.Column("resolution_justification", sa.Text(), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_moderation_cases_resolution_justification_length"),
        "moderation_cases",
        "resolution_justification IS NULL"
        " OR char_length(resolution_justification) BETWEEN 10 AND 1000",
    )

    # ---- admin MFA (ADR 0034)
    op.create_table(
        "admin_mfa_factors",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("secret_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("key_version", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", _TZ, server_default=_NOW, nullable=False),
        sa.Column("activated_at", _TZ, nullable=True),
        sa.Column("last_used_step", sa.BigInteger(), nullable=True),
        sa.Column("failed_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("locked_until", _TZ, nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'active')", name=op.f("ck_admin_mfa_factors_status")
        ),
        sa.CheckConstraint(
            "(status = 'active') = (activated_at IS NOT NULL)",
            name=op.f("ck_admin_mfa_factors_activated_consistent"),
        ),
        sa.CheckConstraint(
            "failed_attempts >= 0", name=op.f("ck_admin_mfa_factors_failed_attempts_nonnegative")
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_admin_mfa_factors_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("account_id", name=op.f("pk_admin_mfa_factors")),
    )
    op.create_table(
        "admin_mfa_recovery_codes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", _TZ, server_default=_NOW, nullable=False),
        sa.Column("used_at", _TZ, nullable=True),
        sa.CheckConstraint(
            "octet_length(code_hash) = 32",
            name=op.f("ck_admin_mfa_recovery_codes_code_hash_sha256"),
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_admin_mfa_recovery_codes_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_mfa_recovery_codes")),
        sa.UniqueConstraint("code_hash", name=op.f("uq_admin_mfa_recovery_codes_code_hash")),
    )
    op.create_index(
        "ix_admin_mfa_recovery_codes_account_id", "admin_mfa_recovery_codes", ["account_id"]
    )
    op.create_table(
        "admin_mfa_sessions",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("verified_at", _TZ, nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["auth_sessions.id"],
            name=op.f("fk_admin_mfa_sessions_session_id_auth_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_admin_mfa_sessions_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("session_id", name=op.f("pk_admin_mfa_sessions")),
    )
    op.create_index("ix_admin_mfa_sessions_account_id", "admin_mfa_sessions", ["account_id"])

    # ---- identity: age lock, consent context
    op.add_column("accounts", sa.Column("age_rejected_at", _TZ, nullable=True))
    op.add_column("consent_records", sa.Column("context", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_consent_records_context"),
        "consent_records",
        "context IS NULL OR context IN ('sign_up', 'account_settings', 'password_reset',"
        " 'support', 'system')",
    )

    # ---- identity: deletion challenges
    _replace_check(
        "email_challenges",
        "ck_email_challenges_purpose",
        "purpose IN ('verify_email', 'reset_password', 'add_email', 'delete_account')",
    )
    _replace_check(
        "phone_challenges",
        "ck_phone_challenges_purpose",
        "purpose IN ('sign_in', 'link', 'delete_account')",
    )
    _replace_check(
        "phone_challenges",
        "ck_phone_challenges_account_matches_purpose",
        "(purpose IN ('link', 'delete_account')) = (account_id IS NOT NULL)",
    )
    op.create_index(
        "uq_phone_challenges_delete_active",
        "phone_challenges",
        ["account_id"],
        unique=True,
        postgresql_where=sa.text("consumed_at IS NULL AND purpose = 'delete_account'"),
    )

    # ---- identity: deletion receipts
    op.create_table(
        "account_deletion_receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("created_at", _TZ, server_default=_NOW, nullable=False),
        sa.Column("expires_at", _TZ, nullable=False),
        sa.CheckConstraint(
            "channel IN ('app', 'web')", name=op.f("ck_account_deletion_receipts_channel")
        ),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32",
            name=op.f("ck_account_deletion_receipts_token_hash_sha256"),
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_account_deletion_receipts_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_account_deletion_receipts")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_account_deletion_receipts_token_hash")),
    )
    op.create_index(
        "ix_account_deletion_receipts_expires_at", "account_deletion_receipts", ["expires_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_account_deletion_receipts_expires_at", "account_deletion_receipts")
    op.drop_table("account_deletion_receipts")
    op.execute("DELETE FROM phone_challenges WHERE purpose = 'delete_account'")
    op.execute("DELETE FROM email_challenges WHERE purpose = 'delete_account'")
    op.drop_index("uq_phone_challenges_delete_active", "phone_challenges")
    _replace_check(
        "phone_challenges",
        "ck_phone_challenges_account_matches_purpose",
        "(purpose = 'link') = (account_id IS NOT NULL)",
    )
    _replace_check(
        "phone_challenges", "ck_phone_challenges_purpose", "purpose IN ('sign_in', 'link')"
    )
    _replace_check(
        "email_challenges",
        "ck_email_challenges_purpose",
        "purpose IN ('verify_email', 'reset_password', 'add_email')",
    )
    op.drop_constraint(op.f("ck_consent_records_context"), "consent_records", type_="check")
    op.drop_column("consent_records", "context")
    op.drop_column("accounts", "age_rejected_at")
    op.drop_index("ix_admin_mfa_sessions_account_id", "admin_mfa_sessions")
    op.drop_table("admin_mfa_sessions")
    op.drop_index("ix_admin_mfa_recovery_codes_account_id", "admin_mfa_recovery_codes")
    op.drop_table("admin_mfa_recovery_codes")
    op.drop_table("admin_mfa_factors")
    op.drop_constraint(
        op.f("ck_moderation_cases_resolution_justification_length"),
        "moderation_cases",
        type_="check",
    )
    op.drop_column("moderation_cases", "resolution_justification")
    op.drop_constraint(
        op.f("ck_moderation_actions_justification_length"), "moderation_actions", type_="check"
    )
    op.drop_column("moderation_actions", "justification")
    # Rows using a mod-2 category cannot go back to mod-1: refuse rather than rewrite them.
    for table in ("moderation_reports", "moderation_cases"):
        _replace_check(table, f"ck_{table}_category", f"category IN ({_in(_CATEGORIES_V1)})")
