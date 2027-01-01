"""Measures (ADR 0022 §7): applying and revoking. Restriction-type measures own a row in
`account_restrictions` (created through `safety.application.restrictions`, which runs the effect
listeners in the same transaction). Nothing here is automatic: every measure has a moderator."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import account_facts
from cupid_api.modules.moderation.application import audit
from cupid_api.modules.moderation.application.actor import AdminActor
from cupid_api.modules.moderation.application.cases import _event, load_case
from cupid_api.modules.moderation.application.context import ModerationContext
from cupid_api.modules.moderation.domain import actions as rules
from cupid_api.modules.moderation.domain import permissions as perm
from cupid_api.modules.moderation.domain.errors import (
    action_not_found,
    invalid_action,
    invalid_justification,
    invalid_transition,
    not_revocable,
    subject_unavailable,
    version_conflict,
)
from cupid_api.modules.moderation.domain.justification import clean_justification
from cupid_api.modules.moderation.domain.vocabulary import (
    MODERATION_POLICY_VERSION,
    OPEN_CASE_STATUSES,
    ActionKind,
    ActionStatus,
    CaseEventKind,
    ReportCategory,
)
from cupid_api.modules.moderation.infrastructure.models import ActionModel
from cupid_api.modules.photos.application import moderation as photo_moderation
from cupid_api.modules.profiles.application import moderation as profile_moderation
from cupid_api.modules.safety.application import locks
from cupid_api.modules.safety.application.restrictions import apply_restriction, revoke_restriction


@dataclass(frozen=True)
class ActionRequest:
    kind: ActionKind
    reason_code: str
    duration_hours: int | None = None
    photo_id: uuid.UUID | None = None
    field: str | None = None
    preventive: bool = False
    justification: str | None = None  # internal, mandatory (ADR 0035)


async def apply_action(
    session: AsyncSession,
    ctx: ModerationContext,
    actor: AdminActor,
    case_id: uuid.UUID,
    req: ActionRequest,
    expected_version: int,
    now: datetime,
) -> ActionModel:
    try:
        ReportCategory(req.reason_code)
    except ValueError:
        raise invalid_action("Unknown reason.") from None
    justification = clean_justification(req.justification)
    if justification is None:
        raise invalid_justification()
    problem = rules.check_duration(req.kind, req.duration_hours, preventive=req.preventive)
    if problem is not None:
        raise invalid_action(problem)
    need = rules.requirement(req.kind, req.duration_hours, preventive=req.preventive)
    actor.require_for_action(need.permission)
    if need.high_impact:
        actor.require_recent_login(now, ctx.settings.admin_reauth_window_minutes)

    # Safety's advisory lock FIRST (ADR 0021 §5), then the case row.
    head = await load_case(session, actor, case_id)
    subject = head.subject_account_id
    if subject is None:
        raise subject_unavailable()
    await locks.lock_accounts(session, [subject], shared=False)
    case = await load_case(session, actor, case_id, lock=True)
    if case.version != expected_version:
        raise version_conflict(case.version)
    if case.status not in {s.value for s in OPEN_CASE_STATUSES}:
        raise invalid_transition(case.status, "action")
    if case.status == "escalated":
        actor.require_for_action(perm.ACTION_APPLY_HIGH)  # escalated cases are for supervisors
    if req.preventive and case.priority != 0:
        raise invalid_action("Preventive measures are for critical cases.")
    facts = await account_facts(session, subject)
    if (facts is None or not facts.active) and req.kind != ActionKind.NO_VIOLATION:
        raise subject_unavailable()

    action_id = uuid.uuid4()
    ends_at = now + timedelta(hours=req.duration_hours) if req.duration_hours else None
    target_ref: uuid.UUID | None = None
    target_detail: str | None = None
    if req.kind == ActionKind.CONTENT_REMOVAL:
        target_ref, target_detail = await _remove_content(
            session, ctx, subject, req, action_id, now
        )
    status = ActionStatus.ACTIVE if rules.is_restriction(req.kind) else ActionStatus.COMPLETED
    row = ActionModel(
        id=action_id,
        case_id=case.id,
        account_id=subject,
        kind=req.kind.value,
        reason_code=req.reason_code,
        target_ref=target_ref,
        target_detail=target_detail,
        status=status.value,
        preventive=req.preventive,
        justification=justification,
        applied_by=actor.account_id,
        starts_at=now,
        ends_at=ends_at,
        policy_version=MODERATION_POLICY_VERSION,
        synthetic=case.synthetic,
        created_at=now,
    )
    session.add(row)
    await session.flush()
    restriction_kind = rules.RESTRICTION_OF.get(req.kind)
    if restriction_kind is not None:
        restriction = await apply_restriction(
            session,
            ctx.safety,
            subject,
            restriction_kind,
            now,
            ends_at=ends_at,
            origin_ref=action_id,
            preventive=req.preventive,
        )
        row.restriction_id = restriction.id
    if not req.preventive:
        case.decision = req.kind.value
    case.version += 1
    case.updated_at = now
    await _event(
        session,
        case.id,
        CaseEventKind.ACTION_APPLIED,
        now,
        actor_id=actor.account_id,
        detail={"actionId": str(action_id), "kind": req.kind.value, "preventive": req.preventive},
    )
    await session.flush()
    await audit.append(
        session,
        now=now,
        action="action.applied",
        resource_kind="action",
        resource_id=action_id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=case.id,
        reason=req.reason_code,
        after={
            "kind": req.kind.value,
            "hours": req.duration_hours,
            "preventive": req.preventive,
            "subject": str(subject),
            "justificationProvided": True,  # the text is never copied into the audit
        },
        correlation_id=actor.request_id,
    )
    return row


async def _remove_content(
    session: AsyncSession,
    ctx: ModerationContext,
    subject: uuid.UUID,
    req: ActionRequest,
    action_id: uuid.UUID,
    now: datetime,
) -> tuple[uuid.UUID | None, str | None]:
    if (req.photo_id is None) == (req.field is None):
        raise invalid_action("Choose exactly one photo or one profile field.")
    if req.photo_id is not None:
        owner = await photo_moderation.photo_owner(session, req.photo_id)
        if owner is None or owner.account_id != subject or owner.status != "ready":
            raise invalid_action("The photo does not belong to this account.")
        await photo_moderation.set_moderation_status(
            session, req.photo_id, "removed", now, changes=ctx.changes
        )
        return req.photo_id, None
    field = rules.parse_field(req.field or "")
    if field is None:
        raise invalid_action("Unknown profile field.")
    removed = await profile_moderation.remove_field(
        session, subject, field, action_id, now, changes=ctx.changes
    )
    if not removed:
        raise invalid_action("There is nothing to remove in that field.")
    return None, field


def effective_status(row: ActionModel, now: datetime) -> str:
    """`active` stops at `ends_at` with no job (expiry is evaluated when read)."""
    if row.status == ActionStatus.ACTIVE.value and row.ends_at is not None and row.ends_at <= now:
        return ActionStatus.EXPIRED.value
    return row.status


async def revoke_action(
    session: AsyncSession,
    ctx: ModerationContext,
    actor: AdminActor,
    action_id: uuid.UUID,
    reason: str,
    now: datetime,
    *,
    appeal_upheld: bool = False,
) -> ActionModel:
    """Lift a restriction-type measure early. A moderator may revoke only their own, within 24 h;
    a supervisor any. (Removed content is NOT restored; see ADR 0022 §8.)"""
    head = await session.get(ActionModel, action_id)
    if head is None or head.account_id is None or head.account_id == actor.account_id:
        raise action_not_found()  # never one's own measure (D-01/D-02)
    if head.case_id is not None:
        await load_case(session, actor, head.case_id)
    await locks.lock_accounts(session, [head.account_id], shared=False)
    row = await session.get(ActionModel, action_id, with_for_update=True)
    assert row is not None  # noqa: S101
    own = (
        actor.has(perm.ACTION_REVOKE_OWN)
        and row.applied_by == actor.account_id
        and now - row.created_at <= rules.REVOKE_OWN_WINDOW
    )
    if not appeal_upheld and not (actor.has(perm.ACTION_REVOKE) or own):
        actor.require_for_action(perm.ACTION_REVOKE)
    in_force = effective_status(row, now) == ActionStatus.ACTIVE.value and rules.is_restriction(
        ActionKind(row.kind)
    )
    if row.status == ActionStatus.REVOKED.value or not (in_force or appeal_upheld):
        raise not_revocable()
    if row.restriction_id is not None:
        await revoke_restriction(session, ctx.safety, row.restriction_id, now)
    row.status = ActionStatus.REVOKED.value
    row.revoked_at = now
    row.revoked_by = actor.account_id
    row.revoke_reason = reason[:500]
    row.version += 1
    if row.case_id is not None:
        await _event(
            session,
            row.case_id,
            CaseEventKind.ACTION_REVOKED,
            now,
            actor_id=actor.account_id,
            detail={"actionId": str(row.id), "appeal": appeal_upheld},
        )
    await session.flush()
    await audit.append(
        session,
        now=now,
        action="action.revoked",
        resource_kind="action",
        resource_id=row.id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=row.case_id,
        reason="appeal_upheld" if appeal_upheld else reason,
        before={"status": ActionStatus.ACTIVE.value},
        after={"status": ActionStatus.REVOKED.value},
        correlation_id=actor.request_id,
    )
    return row


async def reconcile_actions(session: AsyncSession, now: datetime) -> int:
    """Bookkeeping only: mark due restriction measures `expired` (readers never need it)."""
    result = await session.execute(
        sa.update(ActionModel)
        .where(
            ActionModel.status == ActionStatus.ACTIVE.value,
            ActionModel.ends_at.is_not(None),
            ActionModel.ends_at <= now,
        )
        .values(status=ActionStatus.EXPIRED.value)
    )
    return int(result.rowcount)  # type: ignore[attr-defined]
