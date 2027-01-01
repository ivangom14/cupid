"""SQLAlchemy models of the moderation module (mirror migration 0008_trust_safety; ADR 0022).

Only `moderation` writes these tables. Reporter identities never leave the module towards the
reported person; moderators see pseudonymous reporters. The audit log is append-only (trigger
`moderation_audit_log_append_only`) and hash-chained; this protects against the application and
its operators, NOT against a database superuser (ADR 0022 §9).
"""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from cupid_api.core.db import Base
from cupid_api.modules.moderation.domain.vocabulary import (
    ActionKind,
    ActionStatus,
    AdminRole,
    AppealStatus,
    CaseEventKind,
    CaseStatus,
    CaseSubject,
    EvidenceKind,
    ReportCategory,
    ReportStatus,
    sql_in,
)
from cupid_api.modules.safety.domain.vocabulary import TargetKind
from cupid_api.modules.safety.domain.vocabulary import sql_in as safety_sql_in

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")
_ACCOUNT_FK = "accounts.id"


class AdminGrantModel(Base):
    """Administrative role of an account. Granted/revoked ONLY by the local CLI (no API)."""

    __tablename__ = "admin_grants"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(sa.Text, nullable=False)
    granted_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    granted_via: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="cli")
    note: Mapped[str | None] = mapped_column(sa.Text)
    revoked_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(f"role IN ({sql_in(AdminRole)})", name="role"),
        sa.CheckConstraint("granted_via IN ('cli')", name="granted_via"),
        sa.CheckConstraint("note IS NULL OR char_length(note) <= 200", name="note_length"),
        sa.Index(
            "uq_admin_grants_active",
            "account_id",
            "role",
            unique=True,
            postgresql_where=sa.text("revoked_at IS NULL"),
        ),
    )


class CaseModel(Base):
    """A moderation case: groups related reports about ONE subject and category family."""

    __tablename__ = "moderation_cases"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    subject_account_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="SET NULL")
    )
    subject_kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    subject_ref: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)  # photo id (no FK: history)
    subject_detail: Mapped[str | None] = mapped_column(sa.Text)  # profile field name
    category: Mapped[str] = mapped_column(sa.Text, nullable=False)
    family: Mapped[str] = mapped_column(sa.Text, nullable=False)  # grouping key (ADR 0022 §4)
    priority: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="open")
    restricted: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default="false")
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="SET NULL")
    )
    report_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    decision: Mapped[str | None] = mapped_column(sa.Text)
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    synthetic: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    first_reviewed_at: Mapped[datetime | None] = mapped_column(_TZ)
    resolved_at: Mapped[datetime | None] = mapped_column(_TZ)
    closed_at: Mapped[datetime | None] = mapped_column(_TZ)
    retention_until: Mapped[datetime | None] = mapped_column(_TZ)
    # Phase 15: internal justification of the resolution (moderators only).
    resolution_justification: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        sa.CheckConstraint(
            "resolution_justification IS NULL"
            " OR char_length(resolution_justification) BETWEEN 10 AND 1000",
            name="resolution_justification_length",
        ),
        sa.CheckConstraint(f"status IN ({sql_in(CaseStatus)})", name="status"),
        sa.CheckConstraint(f"subject_kind IN ({sql_in(CaseSubject)})", name="subject_kind"),
        sa.CheckConstraint(f"category IN ({sql_in(ReportCategory)})", name="category"),
        sa.CheckConstraint("priority BETWEEN 0 AND 3", name="priority"),
        sa.CheckConstraint(
            f"decision IS NULL OR decision IN ({sql_in(ActionKind)})", name="decision"
        ),
        # One OPEN case per (subject, family): concurrent reports attach instead of duplicating.
        sa.Index(
            "uq_moderation_cases_open_subject",
            "subject_account_id",
            "subject_kind",
            sa.text("coalesce(subject_ref, '00000000-0000-0000-0000-000000000000'::uuid)"),
            "family",
            unique=True,
            postgresql_where=sa.text(
                "status IN ('open', 'in_review', 'awaiting_info', 'escalated')"
            ),
        ),
        sa.Index("ix_moderation_cases_queue", "status", "priority", "created_at"),
        # Queue without a status filter and the open queue, in keyset order (D-06).
        sa.Index("ix_moderation_cases_order", "priority", "created_at", "id"),
        sa.Index(
            "ix_moderation_cases_open_order",
            "priority",
            "created_at",
            "id",
            postgresql_where=sa.text(
                "status IN ('open', 'in_review', 'awaiting_info', 'escalated')"
            ),
        ),
        sa.Index("ix_moderation_cases_assignee", "assignee_id", "status"),
        sa.Index("ix_moderation_cases_subject", "subject_account_id"),
    )


class ReportModel(Base):
    """One report by one person. Never exposed to the reported person."""

    __tablename__ = "moderation_reports"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    # NULL once the reporter deletes the account (the report content stays for the case).
    reporter_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="SET NULL")
    )
    reported_account_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="SET NULL")
    )
    operation_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    target_kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    target_ref: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)  # assignment/rec/match id
    target_detail: Mapped[str | None] = mapped_column(sa.Text)  # side 'a'|'b', photo position
    resource_ref: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)  # resolved photo id, if any
    category: Mapped[str] = mapped_column(sa.Text, nullable=False)
    description: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="received")
    priority: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("moderation_cases.id", ondelete="SET NULL")
    )
    # Abuse signals (duplicate, burst, retaliation…): signals, never conclusions.
    abuse_signals: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")
    )
    synthetic: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"target_kind IN ({safety_sql_in(TargetKind)})", name="target_kind"),
        sa.CheckConstraint(f"category IN ({sql_in(ReportCategory)})", name="category"),
        sa.CheckConstraint(f"status IN ({sql_in(ReportStatus)})", name="status"),
        sa.CheckConstraint("priority BETWEEN 0 AND 3", name="priority"),
        sa.CheckConstraint(
            "description IS NULL OR char_length(description) <= 1000", name="description_length"
        ),
        sa.CheckConstraint(
            "reporter_id IS NULL OR reporter_id IS DISTINCT FROM reported_account_id",
            name="not_self",
        ),
        sa.UniqueConstraint("reporter_id", "operation_id", name="uq_moderation_reports_operation"),
        sa.Index("ix_moderation_reports_reporter_created", "reporter_id", "created_at"),
        sa.Index("ix_moderation_reports_reported_created", "reported_account_id", "created_at"),
        sa.Index("ix_moderation_reports_case", "case_id"),
    )


class CaseEventModel(Base):
    """Case history (append-only by the application; never edited when a case is reopened)."""

    __tablename__ = "moderation_case_events"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=False), primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("moderation_cases.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)  # moderator (NULL = system)
    from_status: Mapped[str | None] = mapped_column(sa.Text)
    to_status: Mapped[str | None] = mapped_column(sa.Text)
    detail: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )  # ids and codes only, never personal text
    occurred_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({sql_in(CaseEventKind)})", name="kind"),
        sa.Index("ix_moderation_case_events_case", "case_id", "id"),
    )


class CaseNoteModel(Base):
    """Internal moderator notes (never shown to users)."""

    __tablename__ = "moderation_case_notes"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("moderation_cases.id", ondelete="CASCADE"), nullable=False
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="SET NULL")
    )
    body: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint("char_length(body) BETWEEN 1 AND 2000", name="body_length"),
        sa.Index("ix_moderation_case_notes_case", "case_id", "created_at"),
    )


class EvidenceModel(Base):
    """Minimal, access-restricted evidence (ADR 0022 §6). Photos are referenced + held, never
    copied; text is the reported fields only, with the profile version."""

    __tablename__ = "moderation_evidence"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("moderation_cases.id", ondelete="CASCADE"), nullable=False
    )
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("moderation_reports.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    photo_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)  # no FK: photos may be erased
    content: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )
    sensitive: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default="false")
    captured_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    retention_until: Mapped[datetime | None] = mapped_column(_TZ)
    purged_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({sql_in(EvidenceKind)})", name="kind"),
        sa.Index("ix_moderation_evidence_case", "case_id"),
        sa.Index(
            "ix_moderation_evidence_retention",
            "retention_until",
            postgresql_where=sa.text("purged_at IS NULL"),
        ),
    )


class ActionModel(Base):
    """A moderation measure. Restriction-type measures own a row in `account_restrictions`."""

    __tablename__ = "moderation_actions"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("moderation_cases.id", ondelete="SET NULL")
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    reason_code: Mapped[str] = mapped_column(sa.Text, nullable=False)  # a ReportCategory id
    target_ref: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)  # photo id
    target_detail: Mapped[str | None] = mapped_column(sa.Text)  # profile field
    status: Mapped[str] = mapped_column(sa.Text, nullable=False)
    preventive: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default="false")
    applied_by: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    starts_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(_TZ)
    restriction_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    policy_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(_TZ)
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    revoke_reason: Mapped[str | None] = mapped_column(sa.Text)
    # Phase 15: internal justification (moderators only; never in the audit log nor to users).
    justification: Mapped[str | None] = mapped_column(sa.Text)
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    synthetic: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"kind IN ({sql_in(ActionKind)})", name="kind"),
        sa.CheckConstraint(f"status IN ({sql_in(ActionStatus)})", name="status"),
        sa.CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="window"),
        sa.CheckConstraint("status <> 'revoked' OR revoked_at IS NOT NULL", name="revoked_date"),
        sa.CheckConstraint(
            "revoke_reason IS NULL OR char_length(revoke_reason) <= 500", name="revoke_reason"
        ),
        sa.CheckConstraint(
            "justification IS NULL OR char_length(justification) BETWEEN 10 AND 1000",
            name="justification_length",
        ),
        sa.Index("ix_moderation_actions_account", "account_id", "created_at"),
        sa.Index("ix_moderation_actions_case", "case_id"),
        sa.Index(
            "ix_moderation_actions_active",
            "status",
            "ends_at",
            postgresql_where=sa.text("status = 'active'"),
        ),
    )


class AppealModel(Base):
    """A request to review one measure (one appeal per measure, ever)."""

    __tablename__ = "moderation_appeals"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    action_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("moderation_actions.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="SET NULL")
    )
    operation_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="pending")
    statement: Mapped[str | None] = mapped_column(sa.Text)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    resolution_code: Mapped[str | None] = mapped_column(sa.Text)
    resolution_note: Mapped[str | None] = mapped_column(sa.Text)  # internal
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    reviewed_at: Mapped[datetime | None] = mapped_column(_TZ)
    resolved_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint(f"status IN ({sql_in(AppealStatus)})", name="status"),
        sa.CheckConstraint(
            "statement IS NULL OR char_length(statement) <= 1000", name="statement_length"
        ),
        sa.CheckConstraint(
            "resolution_note IS NULL OR char_length(resolution_note) <= 1000",
            name="resolution_note_length",
        ),
        sa.UniqueConstraint("action_id", name="uq_moderation_appeals_action"),
        sa.Index("ix_moderation_appeals_queue", "status", "created_at"),
        sa.Index("ix_moderation_appeals_account", "account_id"),
    )


class AuditLogModel(Base):
    """Administrative audit trail: append-only (DB trigger) and SHA-256 hash-chained."""

    __tablename__ = "moderation_audit_log"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=False), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    operation_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)  # NULL = system / CLI
    actor_kind: Mapped[str] = mapped_column(sa.Text, nullable=False)  # moderator|cli|system
    action: Mapped[str] = mapped_column(sa.Text, nullable=False)
    resource_kind: Mapped[str] = mapped_column(sa.Text, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(sa.Text)
    case_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    reason: Mapped[str | None] = mapped_column(sa.Text)  # a code or a short operator reason
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # states/codes only
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    result: Mapped[str] = mapped_column(sa.Text, nullable=False)  # ok|denied|failed
    correlation_id: Mapped[str | None] = mapped_column(sa.Text)  # request id
    prev_hash: Mapped[str | None] = mapped_column(sa.Text)
    entry_hash: Mapped[str] = mapped_column(sa.Text, nullable=False)

    __table_args__ = (
        sa.CheckConstraint("actor_kind IN ('moderator', 'cli', 'system')", name="actor_kind"),
        sa.CheckConstraint("result IN ('ok', 'denied', 'failed')", name="result"),
        sa.CheckConstraint("reason IS NULL OR char_length(reason) <= 500", name="reason_length"),
        sa.Index("ix_moderation_audit_log_occurred", "occurred_at"),
        sa.Index("ix_moderation_audit_log_actor", "actor_id", "id"),
        sa.Index("ix_moderation_audit_log_resource", "resource_kind", "resource_id"),
        sa.Index("ix_moderation_audit_log_case", "case_id"),
    )


class ProfileModerationNoticeModel(Base):
    """A profile field removed by moderation (owner sees a notice until they rewrite it).
    Written by `profiles.application.moderation` (profiles owns the semantics)."""

    __tablename__ = "profile_moderation_notices"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="CASCADE"), nullable=False
    )
    field: Mapped[str] = mapped_column(sa.Text, nullable=False)
    action_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    cleared_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.Index(
            "ix_profile_moderation_notices_open",
            "account_id",
            postgresql_where=sa.text("cleared_at IS NULL"),
        ),
    )


class AdminMfaFactorModel(Base):
    """Phase 15 (ADR 0034): TOTP factor of an administrative account. Enrolled ONLY by the CLI.

    The secret is stored encrypted (AES-256-GCM, key `ADMIN_MFA_ENCRYPTION_KEY[key_version]`,
    outside the database). `last_used_step` rejects replays of an accepted code.
    """

    __tablename__ = "admin_mfa_factors"

    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="CASCADE"), primary_key=True
    )
    secret_ciphertext: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False)
    key_version: Mapped[str] = mapped_column(sa.Text, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    activated_at: Mapped[datetime | None] = mapped_column(_TZ)
    last_used_step: Mapped[int | None] = mapped_column(sa.BigInteger)
    failed_attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint("status IN ('pending', 'active')", name="status"),
        sa.CheckConstraint(
            "(status = 'active') = (activated_at IS NOT NULL)", name="activated_consistent"
        ),
        sa.CheckConstraint("failed_attempts >= 0", name="failed_attempts_nonnegative"),
    )


class AdminMfaRecoveryCodeModel(Base):
    """One-time recovery code (only its SHA-256; the code has 80 random bits)."""

    __tablename__ = "admin_mfa_recovery_codes"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="CASCADE"), nullable=False
    )
    code_hash: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    used_at: Mapped[datetime | None] = mapped_column(_TZ)

    __table_args__ = (
        sa.CheckConstraint("octet_length(code_hash) = 32", name="code_hash_sha256"),
        sa.Index("ix_admin_mfa_recovery_codes_account_id", "account_id"),
    )


class AdminMfaSessionModel(Base):
    """A sign-in session elevated by a second factor (deleted with the session)."""

    __tablename__ = "admin_mfa_sessions"

    session_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("auth_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey(_ACCOUNT_FK, ondelete="CASCADE"), nullable=False
    )
    verified_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)

    __table_args__ = (sa.Index("ix_admin_mfa_sessions_account_id", "account_id"),)
