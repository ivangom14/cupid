"""User routes of the moderation module: `/reports*` and `/me/measures*` (contract 08 §B4).

Identity ONLY from the token (`require_ready_account`): a suspended person can still report, see
their measures and appeal (these routes carry no suspension guard on purpose)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application.dependencies import require_ready_account
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.moderation.application import appeals, reports
from cupid_api.modules.moderation.application.context import ModerationContext
from cupid_api.modules.moderation.domain.categories import CATEGORIES
from cupid_api.modules.moderation.domain.errors import rate_limited
from cupid_api.modules.moderation.presentation import mapping
from cupid_api.modules.moderation.presentation import schemas as s
from cupid_api.modules.safety.application.ports import TargetRef

_PROBLEM: dict[str, Any] = {"model": s.ModerationProblem}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {**_PROBLEM, "description": "Account requirements pending."},
    404: {**_PROBLEM, "description": "Not found (or not yours)."},
    409: {**_PROBLEM, "description": "Conflict."},
    410: {**_PROBLEM, "description": "The measure no longer applies."},
    422: {**_PROBLEM, "description": "Validation failed."},
    429: {**_PROBLEM, "description": "Too many requests."},
}
reports_router = APIRouter(prefix="/reports", tags=["safety"], responses=_RESPONSES)
measures_router = APIRouter(prefix="/me/measures", tags=["safety"], responses=_RESPONSES)

Caller = Annotated[AuthenticatedAccount, Depends(require_ready_account)]
Db = Annotated[AsyncSession, Depends(get_session)]


def _ctx(request: Request) -> ModerationContext:
    ctx: ModerationContext = request.app.state.moderation
    return ctx


Ctx = Annotated[ModerationContext, Depends(_ctx)]


def _limited(scope: str, limit: int) -> Any:
    async def dependency(auth: Caller, request: Request, ctx: Ctx) -> AuthenticatedAccount:
        retry = request.app.state.identity.limiter.hit(
            f"moderation:{scope}:{auth.account.id}", limit, 60, ctx.now()
        )
        if retry is not None:
            raise rate_limited(retry)
        return auth

    return Depends(dependency)


@reports_router.get("/categories", response_model=list[s.CategoryOut])
async def report_categories(_auth: Caller) -> list[s.CategoryOut]:
    """Categories and where each one applies (no priorities: they are internal)."""
    return [
        s.CategoryOut(id=c.id, targets=sorted(c.targets, key=lambda t: t.value))
        for c in CATEGORIES.values()
    ]


@reports_router.post(
    "",
    response_model=s.ReportReceiptOut,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": s.ReportReceiptOut, "description": "Already received."}},
)
async def create_report(
    body: s.ReportIn,
    response: Response,
    session: Db,
    ctx: Ctx,
    auth: Annotated[AuthenticatedAccount, _limited("report", 30)],
) -> s.ReportReceiptOut:
    """File a report. It never records a vote and never sanctions anybody by itself."""
    t = body.target
    ref = TargetRef(kind=t.kind, id=t.id, side=t.side, via=t.via, position=t.position)
    receipt = await reports.create_report(
        session,
        ctx,
        auth.account.id,
        ref,
        body.category.value,
        body.description,
        body.operation_id,
        ctx.now(),
    )
    await session.commit()
    if not receipt.created:
        response.status_code = status.HTTP_200_OK
    return s.ReportReceiptOut.model_validate(
        {"id": receipt.id, "status": receipt.status, "createdAt": receipt.created_at}
    )


@reports_router.get("", response_model=s.ReportPage)
async def my_reports(
    session: Db,
    auth: Caller,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> s.ReportPage:
    items, nxt = await reports.my_reports(session, auth.account.id, cursor, limit)
    return s.ReportPage(
        items=[
            s.ReportOut.model_validate(
                {
                    "id": i.id,
                    "category": i.category,
                    "targetKind": i.target_kind,
                    "status": i.status,
                    "createdAt": i.created_at,
                }
            )
            for i in items
        ],
        next_cursor=nxt,
    )


@measures_router.get("", response_model=s.MeasuresOut)
async def my_measures(session: Db, ctx: Ctx, auth: Caller) -> s.MeasuresOut:
    """Own measures: kind, reason by category, dates, state and outcome. Never who reported."""
    views, notices, photos = await appeals.my_measures(session, auth.account.id, ctx.now())
    return s.MeasuresOut(
        items=[mapping.measure_out(v) for v in views],
        removed_fields=[s.FieldNoticeOut(field=n.field, created_at=n.created_at) for n in notices],
        hidden_photos=[
            s.PhotoNoticeOut.model_validate({"photoId": pid, "state": state})
            for pid, state in photos
        ],
    )


@measures_router.post(
    "/{measure_id}/appeal",
    response_model=s.AppealOut,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": s.AppealOut, "description": "Already received."}},
)
async def appeal_measure(
    measure_id: UUID,
    body: s.AppealIn,
    response: Response,
    session: Db,
    ctx: Ctx,
    auth: Annotated[AuthenticatedAccount, _limited("appeal", 10)],
) -> s.AppealOut:
    """Appeal a measure (one per measure). It does NOT suspend the measure."""
    appeal, created = await appeals.submit_appeal(
        session, auth.account.id, measure_id, body.statement, body.operation_id, ctx.now()
    )
    await session.commit()
    if not created:
        response.status_code = status.HTTP_200_OK
    return s.AppealOut.model_validate(
        {"id": appeal.id, "status": appeal.status, "createdAt": appeal.created_at}
    )
