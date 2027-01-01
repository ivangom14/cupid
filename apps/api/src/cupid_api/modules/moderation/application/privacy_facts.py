"""Moderation data about the requester's OWN actions and measures (Phase 15).

Reports they made (category, date, generic status), measures applied to them (reason code only),
their appeals, removed-field notices and their staff roles. Never: reports about them, other
reporters, cases, notes, evidence, free-text justifications or the audit log.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.privacy_facts import capped
from cupid_api.modules.moderation.application.actions import effective_status
from cupid_api.modules.moderation.domain.vocabulary import ActionKind
from cupid_api.modules.moderation.infrastructure.models import (
    ActionModel,
    AdminGrantModel,
    AppealModel,
    ProfileModerationNoticeModel,
    ReportModel,
)


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    reports, cut_reports = await capped(
        session,
        sa.select(ReportModel.category, ReportModel.created_at, ReportModel.status)
        .where(ReportModel.reporter_id == account_id)
        .order_by(ReportModel.created_at),
    )
    # A recorded «no violation» decision has no effect and is never told to the person.
    measures, cut_measures = await capped(
        session,
        sa.select(ActionModel)
        .where(
            ActionModel.account_id == account_id,
            ActionModel.kind != ActionKind.NO_VIOLATION.value,
        )
        .order_by(ActionModel.created_at, ActionModel.id),
    )
    appeals, cut_appeals = await capped(
        session,
        sa.select(AppealModel.status, AppealModel.created_at, AppealModel.resolved_at)
        .where(AppealModel.account_id == account_id)
        .order_by(AppealModel.created_at),
    )
    notices, cut_notices = await capped(
        session,
        sa.select(ProfileModerationNoticeModel)
        .where(ProfileModerationNoticeModel.account_id == account_id)
        .order_by(ProfileModerationNoticeModel.created_at),
    )
    roles, cut_roles = await capped(
        session,
        sa.select(AdminGrantModel)
        .where(AdminGrantModel.account_id == account_id)
        .order_by(AdminGrantModel.granted_at),
    )
    return {
        "reportsMade": [
            {"category": r.category, "createdAt": r.created_at, "status": r.status} for r in reports
        ],
        "measures": [
            {
                "kind": a.kind,
                "reasonCode": a.reason_code,
                "status": effective_status(a, now),
                "preventive": a.preventive,
                "startsAt": a.starts_at,
                "endsAt": a.ends_at,
                "createdAt": a.created_at,
                "revokedAt": a.revoked_at,
            }
            for a in measures
        ],
        "appeals": [
            {"status": p.status, "createdAt": p.created_at, "resolvedAt": p.resolved_at}
            for p in appeals
        ],
        "profileNotices": [
            {"field": n.field, "createdAt": n.created_at, "clearedAt": n.cleared_at}
            for n in notices
        ],
        "staffRoles": [
            {"role": g.role, "grantedAt": g.granted_at, "revokedAt": g.revoked_at} for g in roles
        ],
        "truncated": cut_reports or cut_measures or cut_appeals or cut_notices or cut_roles,
    }
