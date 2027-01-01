"""Closed vocabularies of the moderation module (Phase 8, ADR 0022). Stable ids, never UI text."""

from enum import IntEnum, StrEnum

MODERATION_POLICY_VERSION = "mod-2"


class ReportCategory(StrEnum):
    FAKE_PROFILE = "fake_profile"  # perfil falso o suplantación
    UNDERAGE = "underage"  # sospecha de menor de edad (procedimiento restringido)
    HARASSMENT = "harassment"
    THREATS = "threats"
    HATE = "hate"
    INAPPROPRIATE_PHOTOS = "inappropriate_photos"
    SEXUAL_CONTENT = "sexual_content"
    UNAUTHORIZED_PHOTOS = "unauthorized_photos"
    SCAM = "scam"
    SPAM = "spam"
    ABUSIVE_BEHAVIOUR = "abusive_behaviour"
    SAFETY_RISK = "safety_risk"
    OTHER = "other"
    # mod-2 (Phase 15, ADR 0035)
    IMPERSONATION = "impersonation"  # suplantación de identidad
    EXTORTION = "extortion"  # extorsión / chantaje (incl. sextorsión)
    NON_CONSENSUAL_INTIMATE = "non_consensual_intimate"  # contenido sexual no consentido
    CHILD_SEXUAL_EXPLOITATION = "child_sexual_exploitation"  # explotación sexual infantil


class ReportStatus(StrEnum):
    """What the reporter may see (generic: never the outcome for the other person)."""

    RECEIVED = "received"
    IN_REVIEW = "in_review"
    CLOSED = "closed"


class Priority(IntEnum):
    """Lower = reviewed first. Guides the queue; never a determination of guilt."""

    CRITICAL = 0  # riesgo inmediato, amenazas, menores, explotación
    HIGH = 1  # suplantación, estafa, contenido sexual no permitido, acoso
    NORMAL = 2  # odio, fotos inapropiadas/sin autorización, comportamiento abusivo
    LOW = 3  # spam, otro


class CaseStatus(StrEnum):
    OPEN = "open"  # recibido, pendiente de revisión
    IN_REVIEW = "in_review"
    AWAITING_INFO = "awaiting_info"
    ESCALATED = "escalated"
    RESOLVED_NO_VIOLATION = "resolved_no_violation"
    RESOLVED_ACTIONED = "resolved_actioned"
    CLOSED = "closed"


OPEN_CASE_STATUSES = frozenset(
    {CaseStatus.OPEN, CaseStatus.IN_REVIEW, CaseStatus.AWAITING_INFO, CaseStatus.ESCALATED}
)


class CaseSubject(StrEnum):
    ACCOUNT = "account"
    PHOTO = "photo"
    PROFILE_FIELD = "profile_field"


class ActionKind(StrEnum):
    NO_VIOLATION = "no_violation"  # recorded decision, no effect
    WARNING = "warning"
    CORRECTION_REQUEST = "correction_request"
    CONTENT_REMOVAL = "content_removal"  # a photo or a profile field
    RESTRICT_PUBLISH = "restrict_publish"
    RESTRICT_EVALUATE = "restrict_evaluate"
    RESTRICT_DISCOVER = "restrict_discover"
    RESTRICT_CONTACT = "restrict_contact"
    SUSPENSION_TEMPORARY = "suspension_temporary"
    SUSPENSION_INDEFINITE = "suspension_indefinite"
    PERMANENT_DISABLE = "permanent_disable"


class ActionStatus(StrEnum):
    ACTIVE = "active"  # restriction-type measure in force (or pending expiry bookkeeping)
    COMPLETED = "completed"  # one-shot measures (warning, removal, no_violation)
    EXPIRED = "expired"
    REVOKED = "revoked"


class AppealStatus(StrEnum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    UPHELD = "upheld"  # estimada: the measure is revoked
    REJECTED = "rejected"  # desestimada
    CLOSED = "closed"  # withdrawn / moot (measure already gone)


class AdminRole(StrEnum):
    MODERATOR = "moderator"
    SUPERVISOR = "supervisor"
    ADMIN = "admin"  # technical: grants are CLI-only; stats, audit, operations status


class EvidenceKind(StrEnum):
    PROFILE_SNAPSHOT = "profile_snapshot"  # minimal copy of the reported text fields + version
    PHOTO_REFERENCE = "photo_reference"  # reference + hold on the original (no copies)
    INTERACTION_REFERENCE = "interaction_reference"  # assignment/recommendation/match ids
    MESSAGE_SNAPSHOT = "message_snapshot"  # ONLY the reported chat message (Phase 9)


class CaseEventKind(StrEnum):
    CREATED = "created"
    REPORT_ATTACHED = "report_attached"
    ASSIGNED = "assigned"
    STATUS_CHANGED = "status_changed"
    PRIORITY_CHANGED = "priority_changed"
    NOTE_ADDED = "note_added"
    ACTION_APPLIED = "action_applied"
    ACTION_REVOKED = "action_revoked"
    APPEAL_SUBMITTED = "appeal_submitted"
    APPEAL_RESOLVED = "appeal_resolved"
    REOPENED = "reopened"
    SUBJECT_DELETED = "subject_deleted"


def sql_in(values: type[StrEnum]) -> str:
    return ", ".join(f"'{v.value}'" for v in values)
