"""Application → schema mapping for the moderation routes."""

from datetime import datetime
from typing import Any

from cupid_api.modules.moderation.application.accounts import AccountView
from cupid_api.modules.moderation.application.actions import effective_status
from cupid_api.modules.moderation.application.appeals import MeasureView
from cupid_api.modules.moderation.application.cases import CaseDetail
from cupid_api.modules.moderation.domain.service_levels import service_level
from cupid_api.modules.moderation.infrastructure.models import (
    ActionModel,
    AppealModel,
    AuditLogModel,
    CaseModel,
    EvidenceModel,
)
from cupid_api.modules.moderation.presentation import schemas as s


def case_summary(row: CaseModel, now: datetime) -> s.CaseSummaryOut:
    level = service_level(row.priority, row.status, row.created_at, row.first_reviewed_at, now)
    return s.CaseSummaryOut.model_validate(
        {
            "id": row.id,
            "status": row.status,
            "priority": row.priority,
            "category": row.category,
            "subjectKind": row.subject_kind,
            "restricted": row.restricted,
            "assignee": row.assignee_id,
            "reportCount": row.report_count,
            "decision": row.decision,
            "version": row.version,
            "synthetic": row.synthetic,
            "createdAt": row.created_at,
            "updatedAt": row.updated_at,
            "ageHours": level.age_hours,
            "dueAt": level.due_at,
            "overdue": level.overdue,
        }
    )


def action_out(row: ActionModel, now: datetime, *, internal: bool = True) -> s.ActionOut:
    return s.ActionOut.model_validate(
        {
            "id": row.id,
            "kind": row.kind,
            "reasonCode": row.reason_code,
            "status": effective_status(row, now),
            "preventive": row.preventive,
            "appliedBy": row.applied_by,
            "startsAt": row.starts_at,
            "endsAt": row.ends_at,
            "targetPhotoId": row.target_ref,
            "targetField": row.target_detail,
            "revokedAt": row.revoked_at,
            "revokeReason": row.revoke_reason,
            "createdAt": row.created_at,
            "justification": row.justification if internal else None,
        }
    )


def appeal_admin(row: AppealModel, action: ActionModel | None = None) -> s.AppealAdminOut:
    return s.AppealAdminOut.model_validate(
        {
            "id": row.id,
            "actionId": row.action_id,
            "status": row.status,
            "statement": row.statement,
            "reviewer": row.reviewer_id,
            "resolutionNote": row.resolution_note,
            "createdAt": row.created_at,
            "resolvedAt": row.resolved_at,
            "measureKind": action.kind if action else None,
            "caseId": action.case_id if action else None,
        }
    )


def case_detail(detail: CaseDetail, now: datetime) -> s.CaseDetailOut:
    case = detail.case
    return s.CaseDetailOut(
        case=case_summary(case, now),
        resolution_justification=case.resolution_justification,
        content_withheld=detail.content_withheld,
        subject_photo_id=case.subject_ref if case.subject_kind == "photo" else None,
        reports=[
            s.CaseReportOut.model_validate(
                {
                    "id": r.id,
                    "reporter": label,
                    "category": r.category,
                    "description": r.description,
                    "targetKind": r.target_kind,
                    "signals": r.abuse_signals,
                    "createdAt": r.created_at,
                }
            )
            for r, label in detail.reports
        ],
        subject=s.CaseSubjectOut(
            account_id=case.subject_account_id,
            account_status=detail.subject_status,
            active_restrictions=detail.active_restrictions,
            profile=detail.subject,
        ),
        evidence=[
            s.EvidenceSummaryOut(
                id=e.id,
                kind=e.kind,
                sensitive=e.sensitive,
                captured_at=e.captured_at,
                purged=e.purged_at is not None,
                withheld=e.id in detail.withheld_evidence,
            )
            for e in detail.evidence
        ],
        events=[
            s.CaseEventOut.model_validate(
                {
                    "id": ev.id,
                    "kind": ev.kind,
                    "actor": ev.actor_id,
                    "fromStatus": ev.from_status,
                    "toStatus": ev.to_status,
                    "detail": ev.detail,
                    "occurredAt": ev.occurred_at,
                }
            )
            for ev in detail.events
        ],
        notes=[
            s.NoteOut(id=n.id, author=n.author_id, body=n.body, created_at=n.created_at)
            for n in detail.notes
        ],
        actions=[action_out(a, now) for a in detail.actions],
        appeals=[
            appeal_admin(a, next((x for x in detail.actions if x.id == a.action_id), None))
            for a in detail.appeals
        ],
    )


def evidence_out(row: EvidenceModel) -> s.EvidenceOut:
    return s.EvidenceOut(
        id=row.id,
        case_id=row.case_id,
        kind=row.kind,
        sensitive=row.sensitive,
        captured_at=row.captured_at,
        content=row.content,
        has_photo=row.photo_id is not None,
    )


def account_view(view: AccountView, now: datetime) -> s.AccountViewOut:
    return s.AccountViewOut(
        account_id=view.account_id,
        status=view.status,
        restrictions=[
            {"kind": k, "startsAt": a.isoformat(), "endsAt": b.isoformat() if b else None}
            for k, a, b in view.restrictions
        ],
        measures=[
            action_out(a, now, internal=a.id not in view.hidden_justifications)
            for a, _ in view.actions
        ],
        cases=[case_summary(c, now) for c in view.cases],
        reports_received_by_category=view.reports_received,
        reports_made=view.reports_made,
        blocks_made=view.blocks_made,
        blocks_received=view.blocks_received,
    )


def audit_entry(row: AuditLogModel) -> s.AuditEntryOut:
    return s.AuditEntryOut(
        id=row.id,
        occurred_at=row.occurred_at,
        actor=row.actor_id,
        actor_kind=row.actor_kind,
        action=row.action,
        resource_kind=row.resource_kind,
        resource_id=row.resource_id,
        case_id=row.case_id,
        reason=row.reason,
        result=row.result,
    )


def measure_out(view: MeasureView) -> s.MeasureOut:
    row = view.action
    appeal: dict[str, Any] | None = None
    if view.appeal is not None:
        a = view.appeal
        done = a.status in ("upheld", "rejected")
        appeal = {
            "id": a.id,
            "status": a.status,
            "createdAt": a.created_at,
            "resolvedAt": a.resolved_at,
            "outcome": a.status if done else None,
        }
    return s.MeasureOut.model_validate(
        {
            "id": row.id,
            "kind": row.kind,
            "reason": row.reason_code,
            "startsAt": row.starts_at,
            "endsAt": row.ends_at,
            "status": view.status,
            "appealable": view.appealable,
            "appeal": appeal,
            "notice": view.notice,
        }
    )
