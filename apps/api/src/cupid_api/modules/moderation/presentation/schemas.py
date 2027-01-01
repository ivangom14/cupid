"""Request/response schemas of the moderation module (camelCase on the wire)."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.moderation.domain.justification import clean_justification
from cupid_api.modules.moderation.domain.vocabulary import (
    ActionKind,
    CaseStatus,
    EvidenceKind,
    ReportCategory,
)
from cupid_api.modules.safety.domain.vocabulary import TargetKind

Description = Annotated[str, StringConstraints(max_length=1000)]
Note = Annotated[str, StringConstraints(min_length=1, max_length=2000)]
Reason = Annotated[str, StringConstraints(max_length=500)]


def _justification(value: str) -> str:
    cleaned = clean_justification(value)
    if cleaned is None:
        raise ValueError("justification must have between 10 and 1000 characters")
    return cleaned


# Internal justification (ADR 0035): trimmed, control characters removed, 10..1000.
Justification = Annotated[str, StringConstraints(max_length=2000), AfterValidator(_justification)]


class ModerationProblem(ApiModel):
    type: str
    title: str
    status: int
    detail: str
    instance: str
    code: str | None = None
    request_id: str | None = None


# ---------------------------------------------------------------- user: reports
class ReportTargetIn(ApiModel):
    kind: TargetKind
    id: UUID
    side: Literal["a", "b"] | None = None
    via: TargetKind | None = None
    position: Annotated[int, Field(ge=0, le=5)] | None = None

    @model_validator(mode="after")
    def _shape(self) -> "ReportTargetIn":
        interaction = {TargetKind.ASSIGNMENT_MEMBER, TargetKind.RECOMMENDATION, TargetKind.MATCH}
        base = self.via if self.kind in (TargetKind.PHOTO, TargetKind.PROFILE) else self.kind
        if self.kind in (TargetKind.PHOTO, TargetKind.PROFILE):
            if self.via not in interaction:
                raise ValueError("via is required for photo and profile")
        elif self.via is not None:
            raise ValueError("via is only for photo and profile")
        if self.side is not None and base != TargetKind.ASSIGNMENT_MEMBER:
            raise ValueError("side only applies to assignment members")
        if base == TargetKind.ASSIGNMENT_MEMBER and self.side is None:
            raise ValueError("side is required for assignment members")
        if self.position is not None and self.kind != TargetKind.PHOTO:
            raise ValueError("position only applies to photos")
        if self.kind == TargetKind.PHOTO and self.position is None:
            raise ValueError("position is required for photos")
        return self


class ReportIn(ApiModel):
    target: ReportTargetIn
    category: ReportCategory
    description: Description | None = None
    operation_id: UUID


class ReportReceiptOut(ApiModel):
    id: UUID
    status: Literal["received", "in_review", "closed"]
    created_at: datetime


class ReportOut(ApiModel):
    id: UUID
    category: ReportCategory
    target_kind: TargetKind
    status: Literal["received", "in_review", "closed"]
    created_at: datetime


class ReportPage(ApiModel):
    items: list[ReportOut]
    next_cursor: str | None = None


class CategoryOut(ApiModel):
    id: ReportCategory
    targets: list[TargetKind]


# ---------------------------------------------------------------- user: measures
class AppealSummary(ApiModel):
    id: UUID
    status: Literal["pending", "in_review", "upheld", "rejected", "closed"]
    created_at: datetime
    resolved_at: datetime | None = None
    outcome: Literal["upheld", "rejected"] | None = None


class MeasureOut(ApiModel):
    id: UUID
    kind: ActionKind
    reason: ReportCategory
    starts_at: datetime
    ends_at: datetime | None = None
    status: Literal["active", "completed", "expired", "revoked"]
    appealable: bool
    appeal: AppealSummary | None = None
    notice: str


class FieldNoticeOut(ApiModel):
    field: str
    created_at: datetime


class PhotoNoticeOut(ApiModel):
    photo_id: UUID
    state: Literal["rejected", "restricted", "removed", "needs_review"]


class MeasuresOut(ApiModel):
    items: list[MeasureOut]
    removed_fields: list[FieldNoticeOut]
    hidden_photos: list[PhotoNoticeOut]


class AppealIn(ApiModel):
    statement: Description | None = None
    operation_id: UUID


class AppealOut(ApiModel):
    id: UUID
    status: Literal["pending", "in_review", "upheld", "rejected", "closed"]
    created_at: datetime


# ---------------------------------------------------------------- admin
class MfaStatusOut(ApiModel):
    enrolled: bool
    active: bool
    elevated: bool
    elevated_until: datetime | None = None


class MfaCodeIn(ApiModel):
    code: Annotated[str, StringConstraints(min_length=1, max_length=64)]


class AdminMeOut(ApiModel):
    account_id: UUID
    roles: list[str]
    permissions: list[str]
    reauth_window_minutes: int


class AdminOverviewOut(ApiModel):
    cases_by_status: dict[str, int]
    open_by_priority: dict[str, int]
    unassigned: int
    assigned_to_me: int
    pending_appeals: int
    photos_to_review: int
    overdue_by_priority: dict[str, int]  # open, unreviewed and past the first-review target
    sla_policy_version: str


class CaseSummaryOut(ApiModel):
    id: UUID
    status: CaseStatus
    priority: int
    category: ReportCategory
    subject_kind: Literal["account", "photo", "profile_field"]
    restricted: bool
    assignee: UUID | None = None
    report_count: int
    decision: str | None = None
    version: int
    synthetic: bool
    created_at: datetime
    updated_at: datetime
    age_hours: int
    due_at: datetime  # first-review target (provisional, `sla-1`)
    overdue: bool


class CasePage(ApiModel):
    items: list[CaseSummaryOut]
    next_cursor: str | None = None


class CaseReportOut(ApiModel):
    id: UUID
    reporter: str  # pseudonym «Denunciante n»
    category: ReportCategory
    description: str | None = None
    target_kind: TargetKind
    signals: list[str]
    created_at: datetime


class EvidenceSummaryOut(ApiModel):
    id: UUID
    kind: EvidenceKind
    sensitive: bool
    captured_at: datetime
    purged: bool
    withheld: bool  # never served to anyone (child sexual exploitation)


class CaseEventOut(ApiModel):
    id: int
    kind: str
    actor: UUID | None = None
    from_status: str | None = None
    to_status: str | None = None
    detail: dict[str, Any]
    occurred_at: datetime


class NoteOut(ApiModel):
    id: UUID
    author: UUID | None = None
    body: str
    created_at: datetime


class ActionOut(ApiModel):
    id: UUID
    kind: ActionKind
    reason_code: str
    status: Literal["active", "completed", "expired", "revoked"]
    preventive: bool
    applied_by: UUID | None = None
    starts_at: datetime
    ends_at: datetime | None = None
    target_photo_id: UUID | None = None
    target_field: str | None = None
    revoked_at: datetime | None = None
    revoke_reason: str | None = None
    created_at: datetime
    justification: str | None = None  # internal: admin API only


class AppealAdminOut(ApiModel):
    id: UUID
    action_id: UUID
    status: Literal["pending", "in_review", "upheld", "rejected", "closed"]
    statement: str | None = None
    reviewer: UUID | None = None
    resolution_note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None
    measure_kind: ActionKind | None = None
    case_id: UUID | None = None


class CaseSubjectOut(ApiModel):
    account_id: UUID | None = None
    account_status: str | None = None
    active_restrictions: list[str]
    profile: dict[str, Any] | None = None


class CaseDetailOut(ApiModel):
    case: CaseSummaryOut
    reports: list[CaseReportOut]
    subject: CaseSubjectOut
    evidence: list[EvidenceSummaryOut]
    events: list[CaseEventOut]
    notes: list[NoteOut]
    actions: list[ActionOut]
    appeals: list[AppealAdminOut]
    resolution_justification: str | None = None  # internal: admin API only
    content_withheld: bool = False
    subject_photo_id: UUID | None = None  # photo cases: the id only, to act without viewing


class AssignIn(ApiModel):
    assignee: Annotated[str, StringConstraints(min_length=2, max_length=40)]


class TransitionIn(ApiModel):
    to: CaseStatus
    expected_version: int = Field(ge=1)
    reason: Reason | None = None
    resolution_justification: Justification | None = None  # required when resolving


class NoteIn(ApiModel):
    body: Note


class ActionTargetIn(ApiModel):
    photo_id: UUID | None = None
    field: Annotated[str, StringConstraints(max_length=60)] | None = None


class ActionIn(ApiModel):
    kind: ActionKind
    reason_code: ReportCategory
    duration_hours: int | None = Field(default=None, ge=1, le=8760)
    target: ActionTargetIn | None = None
    preventive: bool = False
    justification: Justification
    expected_version: int = Field(ge=1)
    confirm: Literal[True]


class RevokeIn(ApiModel):
    reason: Annotated[str, StringConstraints(min_length=1, max_length=500)]


class EvidenceOut(ApiModel):
    id: UUID
    case_id: UUID
    kind: EvidenceKind
    sensitive: bool
    captured_at: datetime
    content: dict[str, Any]
    has_photo: bool


class AccountViewOut(ApiModel):
    account_id: UUID
    status: str
    restrictions: list[dict[str, Any]]
    measures: list[ActionOut]
    cases: list[CaseSummaryOut]
    reports_received_by_category: dict[str, int]
    reports_made: int
    blocks_made: int
    blocks_received: int


class PhotoReviewItem(ApiModel):
    photo_id: UUID
    created_at: datetime
    position: int | None = None
    withheld: bool = False


class PhotoReviewPage(ApiModel):
    items: list[PhotoReviewItem]
    next_cursor: str | None = None


class PhotoReviewIn(ApiModel):
    status: Literal["approved", "rejected", "needs_review"]


class PhotoReviewOut(ApiModel):
    photo_id: UUID
    status: Literal["approved", "rejected", "needs_review"]


class AppealAdminPage(ApiModel):
    items: list[AppealAdminOut]
    next_cursor: str | None = None


class ResolveAppealIn(ApiModel):
    outcome: Literal["upheld", "rejected"]
    note: Annotated[str, StringConstraints(max_length=1000)] | None = None


class AuditEntryOut(ApiModel):
    id: int
    occurred_at: datetime
    actor: UUID | None = None
    actor_kind: str
    action: str
    resource_kind: str
    resource_id: str | None = None
    case_id: UUID | None = None
    reason: str | None = None
    result: str


class AuditPage(ApiModel):
    items: list[AuditEntryOut]
    next_cursor: str | None = None


class StatsOut(ApiModel):
    window_days: int
    include_synthetic: bool
    reports_received: int
    reports_by_category: dict[str, int]
    cases_open: int
    cases_resolved: int
    confirmed_infractions: int
    seconds_to_first_review_avg: float | None = None
    seconds_to_resolution_avg: float | None = None
    measures_applied: dict[str, int]
    measures_applications_total: int
    measures_revoked: int
    appeals: int
    appeals_upheld: int
    accounts_with_repeat_measures: int
    photos_removed: int
    active_restrictions: int
