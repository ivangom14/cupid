"""HTTP routers of the safety module (Phase 8, contract 08 §A4).

Identity ONLY from the access token. These routes stay open to a SUSPENDED account (a person must
always be able to block, unblock and read the safety centre). The client sends handles it holds
(assignment + side, recommendation, match), never another person's account id; every failure to
resolve one is the same 404. Nothing here tells a blocked person anything.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from psycopg import errors as pg_errors
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.safety.application import blocks
from cupid_api.modules.safety.application.context import SafetyContext
from cupid_api.modules.safety.application.policy import safety_of
from cupid_api.modules.safety.application.ports import TargetRef
from cupid_api.modules.safety.domain.errors import rate_limited
from cupid_api.modules.safety.domain.policy import ALL_CAPABILITIES
from cupid_api.modules.safety.domain.vocabulary import SAFETY_POLICY_VERSION, Capability
from cupid_api.modules.safety.presentation import mapping
from cupid_api.modules.safety.presentation import schemas as s
from cupid_api.modules.safety.presentation.dependencies import authenticated_member

_PROBLEM = {"model": s.SafetyProblem}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {**_PROBLEM, "description": "Requirements pending."},
    404: {**_PROBLEM, "description": "Not found (unknown, not yours, or too old)."},
    422: {**_PROBLEM, "description": "Validation failed."},
    429: {**_PROBLEM, "description": "Too many requests."},
}

safety_router = APIRouter(prefix="/safety", tags=["safety"], responses=_RESPONSES)

Caller = Annotated[AuthenticatedAccount, Depends(authenticated_member)]
Session = Annotated[AsyncSession, Depends(get_session)]

_WRITES_PER_MINUTE = 20
_ATTEMPTS = 3


def get_ctx(request: Request) -> SafetyContext:
    ctx: SafetyContext = request.app.state.safety
    return ctx


Ctx = Annotated[SafetyContext, Depends(get_ctx)]


def _limit_writes(request: Request, ctx: SafetyContext, account_id: UUID) -> None:
    retry = request.app.state.identity.limiter.hit(
        f"safety:blocks:{account_id}", _WRITES_PER_MINUTE, 60, ctx.now()
    )
    if retry is not None:
        raise rate_limited(retry)


def _is_deadlock(exc: DBAPIError) -> bool:
    return isinstance(exc.orig, pg_errors.DeadlockDetected | pg_errors.SerializationFailure)


@safety_router.post(
    "/blocks",
    status_code=status.HTTP_201_CREATED,
    summary="Block a person I met in the app (idempotent; the other person is never told)",
    responses={200: {"model": s.BlockOut, "description": "Already blocked."}},
)
async def block_person(
    body: s.BlockRequest,
    auth: Caller,
    session: Session,
    ctx: Ctx,
    request: Request,
    response: Response,
) -> s.BlockOut:
    _limit_writes(request, ctx, auth.account.id)
    ref = TargetRef(
        kind=body.target.kind,
        id=body.target.id,
        side="a" if body.target.side == "a" else "b" if body.target.side == "b" else None,
        via=body.target.via,
        position=body.target.position,
    )
    for attempt in range(_ATTEMPTS):
        try:
            result = await blocks.block_target(session, ctx, auth.account.id, ref, ctx.now())
            out = (await mapping.to_block_outs(session, [result.block]))[0]
            await session.commit()
            break
        except DBAPIError as exc:  # a lost lock race: nothing was written, try again
            await session.rollback()
            if not _is_deadlock(exc) or attempt == _ATTEMPTS - 1:
                raise
        except Exception:
            await session.rollback()
            raise
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return out


@safety_router.get("/blocks", summary="My active blocks (newest first)")
async def list_blocks(
    auth: Caller,
    session: Session,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> s.BlockPage:
    rows, next_cursor = await blocks.my_active_blocks(
        session, auth.account.id, cursor=cursor, limit=limit
    )
    return s.BlockPage(items=await mapping.to_block_outs(session, rows), next_cursor=next_cursor)


@safety_router.delete(
    "/blocks/{block_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Lift one of my blocks (restores nothing: matches and measures stay as they are)",
)
async def unblock_person(
    block_id: UUID, auth: Caller, session: Session, ctx: Ctx, request: Request
) -> Response:
    _limit_writes(request, ctx, auth.account.id)
    for attempt in range(_ATTEMPTS):
        try:
            await blocks.unblock(session, ctx, auth.account.id, block_id, ctx.now())
            await session.commit()
            break
        except DBAPIError as exc:
            await session.rollback()
            if not _is_deadlock(exc) or attempt == _ATTEMPTS - 1:
                raise
        except Exception:
            await session.rollback()
            raise
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@safety_router.get("/status", summary="My own safety state (suspension and restrictions)")
async def get_status(auth: Caller, session: Session, ctx: Ctx) -> s.SafetyStatus:
    state = await safety_of(session, auth.account.id, ctx.now())
    await session.rollback()
    denied = [c for c in Capability if c in state.denied and c in ALL_CAPABILITIES]
    return s.SafetyStatus(
        suspended=state.suspended, restricted=denied, policy_version=SAFETY_POLICY_VERSION
    )


@safety_router.get("/center", summary="Safety centre: norms, advice and help lines (draft text)")
async def get_center(auth: Caller) -> s.SafetyCenter:
    return mapping.to_center()


def safety_routers() -> list[APIRouter]:
    """Every router of the module, included by `api/v1/router.py`."""
    return [safety_router]
