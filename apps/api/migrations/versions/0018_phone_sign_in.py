"""phone sign-in and linking of sign-in methods (Phase 14B, ADR 0033)

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-31

- `accounts.phone` (E.164, verified) + `phone_verified_at`, unique among non-deleted accounts; a
  deleted account keeps no number (the personal-data CHECK now includes it).
- `phone_challenges`: one-time SMS codes; the number is stored only as a keyed HMAC.
- `email_challenges.target_email` + purpose `add_email` (adding an address to an account).
- `evasion_guards.identifier_kind` also accepts `phone` (B-01 guard against suspension evasion).

No existing row changes meaning: every new column starts NULL. Downgrade refuses to drop data
silently only in the sense that it removes the columns/tables (numbers are lost by design).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Kept literally (a migration must not change when the application code changes).
_E164 = r"^\+[1-9][0-9]{6,14}$"
_TZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    # ---- accounts.phone
    op.add_column("accounts", sa.Column("phone", sa.Text(), nullable=True))
    op.add_column("accounts", sa.Column("phone_verified_at", _TZ, nullable=True))
    op.create_check_constraint(
        op.f("ck_accounts_phone_e164"), "accounts", f"phone IS NULL OR phone ~ '{_E164}'"
    )
    op.create_check_constraint(
        op.f("ck_accounts_phone_verified_consistent"),
        "accounts",
        "(phone IS NULL) = (phone_verified_at IS NULL)",
    )
    op.create_index(
        "uq_accounts_phone_active",
        "accounts",
        ["phone"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND phone IS NOT NULL"),
    )
    op.drop_constraint(op.f("ck_accounts_deleted_has_no_personal_data"), "accounts", type_="check")
    op.create_check_constraint(
        op.f("ck_accounts_deleted_has_no_personal_data"),
        "accounts",
        "status <> 'deleted' OR (email IS NULL AND birth_date IS NULL AND phone IS NULL"
        " AND deleted_at IS NOT NULL)",
    )

    # ---- phone_challenges
    op.create_table(
        "phone_challenges",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("phone_hash", sa.LargeBinary(), nullable=False),
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", _TZ, nullable=False, server_default=sa.text("now()")),
        sa.Column("expires_at", _TZ, nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consumed_at", _TZ, nullable=True),
        sa.CheckConstraint(
            "purpose IN ('sign_in', 'link')", name=op.f("ck_phone_challenges_purpose")
        ),
        sa.CheckConstraint(
            "(purpose = 'link') = (account_id IS NOT NULL)",
            name=op.f("ck_phone_challenges_account_matches_purpose"),
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_phone_challenges_attempts_nonnegative")),
        sa.CheckConstraint(
            "octet_length(phone_hash) = 32", name=op.f("ck_phone_challenges_phone_hash_sha256")
        ),
        sa.CheckConstraint(
            "octet_length(code_hash) = 32", name=op.f("ck_phone_challenges_code_hash_sha256")
        ),
    )
    op.create_index(
        "uq_phone_challenges_sign_in_active",
        "phone_challenges",
        ["phone_hash"],
        unique=True,
        postgresql_where=sa.text("consumed_at IS NULL AND purpose = 'sign_in'"),
    )
    op.create_index(
        "uq_phone_challenges_link_active",
        "phone_challenges",
        ["account_id"],
        unique=True,
        postgresql_where=sa.text("consumed_at IS NULL AND purpose = 'link'"),
    )
    op.create_index(
        "ix_phone_challenges_phone_hash_created",
        "phone_challenges",
        ["phone_hash", "created_at"],
    )
    op.create_index("ix_phone_challenges_created_at", "phone_challenges", ["created_at"])

    # ---- email_challenges: add an address to an existing account
    op.add_column("email_challenges", sa.Column("target_email", sa.Text(), nullable=True))
    op.drop_constraint(op.f("ck_email_challenges_purpose"), "email_challenges", type_="check")
    op.create_check_constraint(
        op.f("ck_email_challenges_purpose"),
        "email_challenges",
        "purpose IN ('verify_email', 'reset_password', 'add_email')",
    )
    op.create_check_constraint(
        op.f("ck_email_challenges_target_email_purpose"),
        "email_challenges",
        "(purpose = 'add_email') = (target_email IS NOT NULL)",
    )

    # ---- evasion guard (B-01) also covers phone numbers
    op.drop_constraint(op.f("ck_evasion_guards_identifier_kind"), "evasion_guards", type_="check")
    op.create_check_constraint(
        op.f("ck_evasion_guards_identifier_kind"),
        "evasion_guards",
        "identifier_kind IN ('email', 'oidc', 'phone')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM evasion_guards WHERE identifier_kind = 'phone'")
    op.drop_constraint(op.f("ck_evasion_guards_identifier_kind"), "evasion_guards", type_="check")
    op.create_check_constraint(
        op.f("ck_evasion_guards_identifier_kind"),
        "evasion_guards",
        "identifier_kind IN ('email', 'oidc')",
    )

    op.execute("DELETE FROM email_challenges WHERE purpose = 'add_email'")
    op.drop_constraint(
        op.f("ck_email_challenges_target_email_purpose"), "email_challenges", type_="check"
    )
    op.drop_constraint(op.f("ck_email_challenges_purpose"), "email_challenges", type_="check")
    op.create_check_constraint(
        op.f("ck_email_challenges_purpose"),
        "email_challenges",
        "purpose IN ('verify_email', 'reset_password')",
    )
    op.drop_column("email_challenges", "target_email")

    op.drop_table("phone_challenges")

    op.drop_constraint(op.f("ck_accounts_deleted_has_no_personal_data"), "accounts", type_="check")
    op.create_check_constraint(
        op.f("ck_accounts_deleted_has_no_personal_data"),
        "accounts",
        "status <> 'deleted' OR (email IS NULL AND birth_date IS NULL AND deleted_at IS NOT NULL)",
    )
    op.drop_index("uq_accounts_phone_active", table_name="accounts")
    op.drop_constraint(op.f("ck_accounts_phone_verified_consistent"), "accounts", type_="check")
    op.drop_constraint(op.f("ck_accounts_phone_e164"), "accounts", type_="check")
    op.drop_column("accounts", "phone_verified_at")
    op.drop_column("accounts", "phone")
