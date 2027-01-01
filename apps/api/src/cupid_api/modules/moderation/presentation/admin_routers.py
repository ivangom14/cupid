"""Administrative API `/api/v1/admin/*` (contract 08 §B5). Every route sits behind
`require_admin(permission)`. There is NO endpoint that grants roles and no generic write route;
bulk export and free browsing of profiles/photos do not exist."""

import contextlib
from typing import Annotated, Any
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Query, Response

from cupid_api.modules.moderation.application import (
    accounts,
    actions,
    appeals,
    cases,
    evidence,
    mfa,
    withholding,
)
from cupid_api.modules.moderation.application import (
    stats as notes_stats,
)
from cupid_api.modules.moderation.application.actor import AdminActor
from cupid_api.modules.moderation.application.pagination import decode, encode
from cupid_api.modules.moderation.domain import permissions as perm
from cupid_api.modules.moderation.domain.errors import invalid_code, mfa_locked
from cupid_api.modules.moderation.infrastructure.models import ActionModel, AuditLogModel
from cupid_api.modules.moderation.presentation import mapping
from cupid_api.modules.moderation.presentation import schemas as s
from cupid_api.modules.moderation.presentation.dependencies import (
    Ctx,
    Db,
    MfaCallerInfo,
    require_admin,
    require_mfa_caller,
)
from cupid_api.modules.profiles.domain.catalog import PhotoVariant

_PROBLEM: dict[str, Any] = {"model": s.ModerationProblem}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {
        **_PROBLEM,
        "description": "`admin_forbidden`, `reauthentication_required`, `admin_mfa_required`,"
        " `admin_mfa_not_enrolled` or `invalid_code`.",
    },
    404: {**_PROBLEM, "description": "Not found."},
    409: {**_PROBLEM, "description": "Version conflict or invalid transition."},
    422: {**_PROBLEM, "description": "Validation failed."},
    429: {**_PROBLEM, "description": "Too many requests."},
    503: {**_PROBLEM, "description": "`admin_mfa_unavailable`."},
}
admin_router = APIRouter(prefix="/admin", tags=["admin"], responses=_RESPONSES)
_NO_STORE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}

MfaCaller = Annotated[MfaCallerInfo, require_mfa_caller()]
Actor = Annotated[AdminActor, require_admin(None)]
CaseReader = Annotated[AdminActor, require_admin(perm.CASE_READ)]
AuditReader = Annotated[AdminActor, require_admin(perm.AUDIT_READ)]
StatsReader = Annotated[AdminActor, require_admin(perm.STATS_READ)]
Appeals = Annotated[AdminActor, require_admin(perm.APPEAL_REVIEW)]
Photos = Annotated[AdminActor, require_admin(perm.PHOTO_REVIEW)]
Accounts = Annotated[AdminActor, require_admin(perm.ACCOUNT_VIEW)]
Evidence = Annotated[AdminActor, require_admin(perm.EVIDENCE_VIEW)]
Assigner = Annotated[AdminActor, require_admin(perm.CASE_ASSIGN)]
Noter = Annotated[AdminActor, require_admin(perm.CASE_NOTE)]
Transitioner = Annotated[AdminActor, require_admin(perm.CASE_TRANSITION)]
Applier = Annotated[AdminActor, require_admin(perm.ACTION_APPLY)]
Revoker = Annotated[AdminActor, require_admin(None)]


@admin_router.get("/mfa/status", response_model=s.MfaStatusOut)
async def mfa_status(caller: MfaCaller, session: Db, ctx: Ctx) -> s.MfaStatusOut:
    state = await mfa.status(session, ctx.settings, caller.account_id, caller.session_id, ctx.now())
    return s.MfaStatusOut.model_validate(state, from_attributes=True)


async def _finish_mfa(
    session: Db, ctx: Ctx, caller: MfaCallerInfo, outcome: mfa.Outcome
) -> s.MfaStatusOut:
    await session.commit()  # failures and lockouts must persist before the error answer
    if outcome.locked_seconds is not None:
        raise mfa_locked(outcome.locked_seconds)
    if not outcome.ok:
        raise invalid_code()
    state = await mfa.status(session, ctx.settings, caller.account_id, caller.session_id, ctx.now())
    return s.MfaStatusOut.model_validate(state, from_attributes=True)


@admin_router.post("/mfa/verify", response_model=s.MfaStatusOut)
async def mfa_verify(body: s.MfaCodeIn, caller: MfaCaller, session: Db, ctx: Ctx) -> s.MfaStatusOut:
    """TOTP code: the first success activates a pending factor; elevates this session."""
    outcome = await mfa.verify_totp(
        session,
        ctx.settings,
        caller.account_id,
        caller.session_id,
        body.code,
        ctx.now(),
        correlation_id=caller.request_id,
    )
    return await _finish_mfa(session, ctx, caller, outcome)


@admin_router.post("/mfa/recovery", response_model=s.MfaStatusOut)
async def mfa_recovery(
    body: s.MfaCodeIn, caller: MfaCaller, session: Db, ctx: Ctx
) -> s.MfaStatusOut:
    """One-time recovery code of an active factor; elevates this session."""
    outcome = await mfa.verify_recovery(
        session,
        ctx.settings,
        caller.account_id,
        caller.session_id,
        body.code,
        ctx.now(),
        correlation_id=caller.request_id,
    )
    return await _finish_mfa(session, ctx, caller, outcome)


@admin_router.get("/me", response_model=s.AdminMeOut)
async def me(actor: Actor, ctx: Ctx) -> s.AdminMeOut:
    return s.AdminMeOut(
        account_id=actor.account_id,
        roles=sorted(actor.roles),
        permissions=sorted(actor.permissions),
        reauth_window_minutes=ctx.settings.admin_reauth_window_minutes,
    )


@admin_router.get("/overview", response_model=s.AdminOverviewOut)
async def overview(actor: CaseReader, session: Db, ctx: Ctx) -> s.AdminOverviewOut:
    data = await cases.overview(session, actor, ctx.now())
    return s.AdminOverviewOut.model_validate(data)


@admin_router.get("/cases", response_model=s.CasePage)
async def list_cases(
    actor: CaseReader,
    session: Db,
    ctx: Ctx,
    status_: Annotated[str | None, Query(alias="status", max_length=30)] = None,
    priority: Annotated[int | None, Query(ge=0, le=3)] = None,
    category: Annotated[str | None, Query(max_length=40)] = None,
    assignee: Annotated[str | None, Query(max_length=40)] = None,
    restricted: bool | None = None,
    overdue: bool = False,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
) -> s.CasePage:
    now = ctx.now()
    rows, nxt = await cases.list_cases(
        session,
        actor,
        cases.CaseFilters(status_, priority, category, assignee, restricted, overdue=overdue),
        cursor,
        limit,
        now,
    )
    return s.CasePage(items=[mapping.case_summary(r, now) for r in rows], next_cursor=nxt)


@admin_router.get("/cases/{case_id}", response_model=s.CaseDetailOut)
async def get_case(case_id: UUID, actor: CaseReader, session: Db, ctx: Ctx) -> s.CaseDetailOut:
    """Case detail: reporters are «Denunciante n». The consultation is audited."""
    now = ctx.now()
    detail = await cases.case_detail(session, ctx, actor, case_id, now)
    await session.commit()
    return mapping.case_detail(detail, now)


@admin_router.post("/cases/{case_id}/assign", response_model=s.CaseSummaryOut)
async def assign_case(
    case_id: UUID, body: s.AssignIn, actor: Assigner, session: Db, ctx: Ctx
) -> s.CaseSummaryOut:
    now = ctx.now()
    row = await cases.assign(session, ctx, actor, case_id, body.assignee, now)
    await session.commit()
    return mapping.case_summary(row, now)


@admin_router.post("/cases/{case_id}/transition", response_model=s.CaseSummaryOut)
async def transition_case(
    case_id: UUID, body: s.TransitionIn, actor: Transitioner, session: Db, ctx: Ctx
) -> s.CaseSummaryOut:
    now = ctx.now()
    row = await cases.transition(
        session,
        ctx,
        actor,
        case_id,
        body.to,
        body.expected_version,
        body.reason,
        now,
        resolution_justification=body.resolution_justification,
    )
    await session.commit()
    return mapping.case_summary(row, now)


@admin_router.post("/cases/{case_id}/notes", response_model=s.NoteOut, status_code=201)
async def add_note(case_id: UUID, body: s.NoteIn, actor: Noter, session: Db, ctx: Ctx) -> s.NoteOut:
    note = await cases.add_note(session, actor, case_id, body.body, ctx.now())
    await session.commit()
    return s.NoteOut(id=note.id, author=note.author_id, body=note.body, created_at=note.created_at)


@admin_router.post("/cases/{case_id}/actions", response_model=s.ActionOut, status_code=201)
async def apply_action(
    case_id: UUID, body: s.ActionIn, actor: Applier, session: Db, ctx: Ctx
) -> s.ActionOut:
    """Apply a measure. High-impact ones need a recent sign-in (`reauthentication_required`)."""
    now = ctx.now()
    target = body.target
    row = await actions.apply_action(
        session,
        ctx,
        actor,
        case_id,
        actions.ActionRequest(
            kind=body.kind,
            reason_code=body.reason_code.value,
            duration_hours=body.duration_hours,
            photo_id=target.photo_id if target else None,
            field=target.field if target else None,
            preventive=body.preventive,
            justification=body.justification,
        ),
        body.expected_version,
        now,
    )
    await session.commit()
    return mapping.action_out(row, now)


@admin_router.post("/actions/{action_id}/revoke", response_model=s.ActionOut)
async def revoke_action(
    action_id: UUID, body: s.RevokeIn, actor: Revoker, session: Db, ctx: Ctx
) -> s.ActionOut:
    now = ctx.now()
    row = await actions.revoke_action(session, ctx, actor, action_id, body.reason, now)
    await session.commit()
    return mapping.action_out(row, now)


@admin_router.get("/evidence/{evidence_id}", response_model=s.EvidenceOut)
async def get_evidence(evidence_id: UUID, actor: Evidence, session: Db, ctx: Ctx) -> s.EvidenceOut:
    row = await evidence.view_evidence(session, actor, evidence_id, ctx.now())
    await session.commit()
    return mapping.evidence_out(row)


@admin_router.get("/evidence/{evidence_id}/photo", response_class=Response)
async def get_evidence_photo(
    evidence_id: UUID,
    actor: Evidence,
    session: Db,
    ctx: Ctx,
    variant: PhotoVariant = PhotoVariant.THUMB,
) -> Response:
    data = await evidence.evidence_photo(session, ctx, actor, evidence_id, variant, ctx.now())
    await session.commit()
    return Response(data, media_type="image/webp", headers=_NO_STORE)


@admin_router.get("/accounts/{account_id}", response_model=s.AccountViewOut)
async def get_account(account_id: UUID, actor: Accounts, session: Db, ctx: Ctx) -> s.AccountViewOut:
    now = ctx.now()
    view = await accounts.account_view(session, actor, account_id, now)
    await session.commit()
    return mapping.account_view(view, now)


@admin_router.get("/photos/review", response_model=s.PhotoReviewPage)
async def photo_review_queue(
    actor: Photos,
    session: Db,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> s.PhotoReviewPage:
    rows, nxt = await evidence.review_queue(session, actor, cursor, limit)
    return s.PhotoReviewPage(
        items=[
            s.PhotoReviewItem(
                photo_id=p,
                created_at=c,
                position=pos,
                withheld=await withholding.photo_withheld(session, p),
            )
            for p, c, pos in rows
        ],
        next_cursor=nxt,
    )


@admin_router.get("/photos/{photo_id}/image", response_class=Response)
async def photo_review_image(
    photo_id: UUID,
    actor: Photos,
    session: Db,
    ctx: Ctx,
    variant: PhotoVariant = PhotoVariant.THUMB,
) -> Response:
    data = await evidence.review_photo_bytes(session, ctx, actor, photo_id, variant, ctx.now())
    await session.commit()
    return Response(data, media_type="image/webp", headers=_NO_STORE)


@admin_router.post("/photos/{photo_id}/review", response_model=s.PhotoReviewOut)
async def review_photo(
    photo_id: UUID, body: s.PhotoReviewIn, actor: Photos, session: Db, ctx: Ctx
) -> s.PhotoReviewOut:
    result = await evidence.review_photo(session, ctx, actor, photo_id, body.status, ctx.now())
    await session.commit()
    return s.PhotoReviewOut.model_validate({"photoId": photo_id, "status": result})


@admin_router.get("/appeals", response_model=s.AppealAdminPage)
async def list_appeals(
    actor: Appeals,
    session: Db,
    status_: Annotated[str | None, Query(alias="status", max_length=20)] = None,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
) -> s.AppealAdminPage:
    rows, nxt = await appeals.list_appeals(session, actor, status_, cursor, limit)
    return s.AppealAdminPage(items=[mapping.appeal_admin(a, m) for a, m in rows], next_cursor=nxt)


@admin_router.get("/appeals/{appeal_id}", response_model=s.AppealAdminOut)
async def get_appeal(appeal_id: UUID, actor: Appeals, session: Db, ctx: Ctx) -> s.AppealAdminOut:
    appeal, action = await appeals.appeal_detail(session, actor, appeal_id, ctx.now())
    await session.commit()
    return mapping.appeal_admin(appeal, action)


@admin_router.post("/appeals/{appeal_id}/resolve", response_model=s.AppealAdminOut)
async def resolve_appeal(
    appeal_id: UUID, body: s.ResolveAppealIn, actor: Appeals, session: Db, ctx: Ctx
) -> s.AppealAdminOut:
    appeal = await appeals.resolve_appeal(
        session, ctx, actor, appeal_id, body.outcome, body.note, ctx.now()
    )
    action = await session.get(ActionModel, appeal.action_id)
    await session.commit()
    return mapping.appeal_admin(appeal, action)


@admin_router.get("/audit", response_model=s.AuditPage)
async def read_audit(
    actor: AuditReader,
    session: Db,
    resource: Annotated[str | None, Query(max_length=100)] = None,
    actor_id: Annotated[UUID | None, Query(alias="actor")] = None,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> s.AuditPage:
    """Audit entries, newest first (`resource` = kind or `kind:id`). No export."""
    A = AuditLogModel
    stmt = (
        sa.select(A)
        .where(cases.audit_case_visible(actor, A.case_id))
        .order_by(A.id.desc())
        .limit(limit + 1)
    )
    if resource:
        kind, _, rid = resource.partition(":")
        stmt = stmt.where(A.resource_kind == kind)
        if rid:
            stmt = stmt.where(A.resource_id == rid)
    if actor_id is not None:
        stmt = stmt.where(A.actor_id == actor_id)
    decoded = decode(cursor, 1)
    if decoded is not None:
        with contextlib.suppress(ValueError, TypeError):
            stmt = stmt.where(A.id < int(decoded[0]))
    rows = list((await session.execute(stmt)).scalars().all())
    nxt = encode([rows[limit - 1].id]) if len(rows) > limit else None
    return s.AuditPage(items=[mapping.audit_entry(r) for r in rows[:limit]], next_cursor=nxt)


@admin_router.get("/stats", response_model=s.StatsOut)
async def stats(
    actor: StatsReader,
    session: Db,
    ctx: Ctx,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    include_synthetic: Annotated[bool, Query(alias="includeSynthetic")] = False,
) -> s.StatsOut:
    data = await notes_stats.collect(
        session, ctx.now(), days=days, include_synthetic=include_synthetic
    )
    return s.StatsOut.model_validate(data)
