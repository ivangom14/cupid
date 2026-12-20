"""HTTP routes of community evaluations (Phase 6, contract §3).

Identity ONLY from the access token (`require_ready_account`); the Cupid is never taken from the
request. There is no route to read a pair's votes, counters or support state, nor anything about
other Cupids. Errors are `MatchmakingProblem` (problem+json) with a `MatchmakingErrorCode`.
Skeleton by the orchestrator; implemented by subagent A.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.evaluations.application import activity as activity_svc
from cupid_api.modules.evaluations.application import errors as err
from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.application.record import (
    Receipt,
    receipt_of_operation,
    record_evaluation,
)
from cupid_api.modules.evaluations.domain.model import Decision
from cupid_api.modules.evaluations.presentation import schemas as s
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.matchmaking.presentation.schemas import MatchmakingProblem
from cupid_api.modules.safety.domain.vocabulary import Capability
from cupid_api.modules.safety.presentation.dependencies import member

_PROBLEM = {"model": MatchmakingProblem}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {**_PROBLEM, "description": "Requirements pending or Cupid role required."},
    422: {**_PROBLEM, "description": "Validation failed."},
    429: {**_PROBLEM, "description": "Too many requests or daily limit reached."},
}

evaluations_router = APIRouter(prefix="/cupid", tags=["cupid"], responses=_RESPONSES)

Session = Annotated[AsyncSession, Depends(get_session)]


def get_ctx(request: Request) -> EvaluationsContext:
    ctx: EvaluationsContext = request.app.state.evaluations
    return ctx


Ctx = Annotated[EvaluationsContext, Depends(get_ctx)]


def _limited(scope: str, limit: int | None = None, capability: Capability | None = None) -> Any:
    """Per-account limit per minute on top of authentication (401 comes first). Votes use the
    policy's `votes_per_minute`; reads a generous fixed one. Identity limiter (per instance)."""

    async def dependency(
        auth: Annotated[AuthenticatedAccount, member(capability)], request: Request, ctx: Ctx
    ) -> AuthenticatedAccount:
        allowed = limit if limit is not None else ctx.policy.abuse.votes_per_minute
        retry = request.app.state.identity.limiter.hit(
            f"evaluations:{scope}:{auth.account.id}", allowed, 60, ctx.now()
        )
        if retry is not None:
            raise err.rate_limited(retry)
        return auth

    return Depends(dependency)


def _receipt(receipt: Receipt) -> s.EvaluationReceipt:
    return s.EvaluationReceipt(
        operation_id=receipt.operation_id,
        assignment_id=receipt.assignment_id,
        decision=s.EvaluationDecision(receipt.decision.value),
        recorded_at=receipt.recorded_at,
        replayed=receipt.replayed,
        activity=receipt.activity,
    )


@evaluations_router.post(
    "/assignments/{assignment_id}/evaluation",
    status_code=status.HTTP_201_CREATED,
    summary="Evaluate an open assignment (fit / no_fit) — idempotent by operationId",
    responses={
        200: {"model": s.EvaluationReceipt, "description": "Already processed (replayed)."},
        404: {**_PROBLEM, "description": "Assignment not found (or not yours)."},
        409: {**_PROBLEM, "description": "A different decision exists / operationId reused."},
        410: {**_PROBLEM, "description": "Assignment expired or pair no longer available."},
    },
)
async def evaluate_assignment(
    assignment_id: UUID,
    body: s.EvaluationRequest,
    auth: Annotated[AuthenticatedAccount, _limited("vote", None, Capability.EVALUATE)],
    session: Session,
    ctx: Ctx,
    response: Response,
) -> s.EvaluationReceipt:
    receipt = await record_evaluation(
        session,
        ctx,
        auth.account.id,
        assignment_id,
        Decision(body.decision.value),
        body.operation_id,
        ctx.now(),
    )
    response.status_code = status.HTTP_200_OK if receipt.replayed else status.HTTP_201_CREATED
    return _receipt(receipt)


@evaluations_router.get(
    "/evaluations/operations/{operation_id}",
    summary="Result of one of my evaluation operations",
    responses={404: {**_PROBLEM, "description": "Unknown operation (or not yours)."}},
)
async def get_operation(
    operation_id: UUID,
    auth: Annotated[AuthenticatedAccount, _limited("read", 120)],
    session: Session,
) -> s.EvaluationReceipt:
    return _receipt(await receipt_of_operation(session, auth.account.id, operation_id))


@evaluations_router.get("/activity", summary="My activity as a Cupid (server counters)")
async def get_activity(
    auth: Annotated[AuthenticatedAccount, _limited("read", 120)], session: Session, ctx: Ctx
) -> s.CupidActivity:
    now = ctx.now()
    await activity_svc.require_cupid(session, auth.account.id, now)
    return await activity_svc.get_activity(session, ctx, auth.account.id, now)


@evaluations_router.get(
    "/evaluations", summary="My evaluation history (decision and date only), by cursor"
)
async def list_evaluations(
    auth: Annotated[AuthenticatedAccount, _limited("read", 120)],
    session: Session,
    request: Request,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> s.EvaluationHistoryPage:
    await activity_svc.require_cupid(session, auth.account.id, request.app.state.evaluations.now())
    try:
        return await activity_svc.history(session, auth.account.id, cursor, limit)
    except activity_svc.InvalidCursorError:
        raise RequestValidationError(
            [{"loc": ("query", "cursor"), "msg": "Invalid cursor", "type": "value_error"}]
        ) from None
