"""HTTP routers of the matchmaking module (Phase 5, contract §4).

Identity ONLY from the access token (`require_ready_account`); no route accepts a Cupid id and
there is none to list candidates, read profiles, preferences, scores, exposure or other Cupids'
assignments. Per-account rate limits use the identity limiter.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application.dependencies import require_ready_account
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.matchmaking.application import assignment as svc
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.errors import AssignmentError, not_found
from cupid_api.modules.matchmaking.application.serving import serve_assignment_photo
from cupid_api.modules.matchmaking.presentation import schemas as s
from cupid_api.modules.matchmaking.presentation.mapping import to_assignments
from cupid_api.modules.photos.application.container import PhotosContainer
from cupid_api.modules.profiles.domain.catalog import PhotoVariant

_PROBLEM = {"model": s.MatchmakingProblem}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {**_PROBLEM, "description": "Requirements pending or Cupid role required."},
    404: {**_PROBLEM, "description": "Assignment not found (or not yours)."},
    410: {**_PROBLEM, "description": "Assignment expired or pair no longer available."},
    422: {**_PROBLEM, "description": "Validation failed."},
    429: {**_PROBLEM, "description": "Too many requests."},
}

cupid_router = APIRouter(prefix="/cupid", tags=["cupid"], responses=_RESPONSES)
assignment_media_router = APIRouter(
    prefix="/media/assignments",
    tags=["media"],
    responses={422: {**_PROBLEM, "description": "Invalid query."}},
)

Caller = Annotated[AuthenticatedAccount, Depends(require_ready_account)]
Session = Annotated[AsyncSession, Depends(get_session)]


def get_ctx(request: Request) -> MatchmakingContext:
    ctx: MatchmakingContext = request.app.state.matchmaking
    return ctx


Ctx = Annotated[MatchmakingContext, Depends(get_ctx)]


def _limited(scope: str, limit: int) -> Any:
    """Per-account limit (`limit` per minute) on top of authentication (401 comes first)."""

    async def dependency(auth: Caller, request: Request, ctx: Ctx) -> AuthenticatedAccount:
        retry = request.app.state.identity.limiter.hit(
            f"matchmaking:{scope}:{auth.account.id}", limit, 60, ctx.now()
        )
        if retry is not None:
            raise AssignmentError(
                429,
                s.MatchmakingErrorCode.RATE_LIMITED,
                "Too many requests. Try again shortly.",
                retry_after_seconds=retry,
            )
        return auth

    return Depends(dependency)


def _batch(
    ctx: MatchmakingContext, items: list[s.CupidAssignment], exhausted: bool
) -> s.CupidAssignmentBatch:
    return s.CupidAssignmentBatch(
        items=items,
        exhausted=exhausted,
        preview_navigation=ctx.settings.preview_navigation,
        max_open=ctx.config.max_open_per_cupid,
    )


@cupid_router.get("/assignments", summary="My open assignments (no side effects but expiry)")
async def list_assignments(
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)], session: Session, ctx: Ctx
) -> s.CupidAssignmentBatch:
    now = ctx.now()
    items = await svc.list_open(session, ctx, auth.account.id, now)
    return _batch(ctx, await to_assignments(session, ctx, items, now), exhausted=False)


@cupid_router.post(
    "/assignments",
    summary="Top up my open assignments to `want` (bounded) and return them",
)
async def request_assignments(
    body: s.AssignmentRequest,
    auth: Annotated[AuthenticatedAccount, _limited("post", 20)],
    session: Session,
    ctx: Ctx,
    request: Request,
) -> s.CupidAssignmentBatch:
    now = ctx.now()
    result = await svc.top_up(
        request.app.state.sessionmaker, session, ctx, auth.account.id, body.want, now
    )
    items = await to_assignments(session, ctx, result.items, now)
    return _batch(ctx, items, exhausted=result.exhausted)


@cupid_router.get("/assignments/{assignment_id}", summary="One of my open assignments")
async def get_assignment(
    assignment_id: UUID,
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)],
    session: Session,
    ctx: Ctx,
) -> s.CupidAssignment:
    now = ctx.now()
    item = await svc.get_assignment(session, ctx, auth.account.id, assignment_id, now)
    return (await to_assignments(session, ctx, [item], now))[0]


@cupid_router.post(
    "/assignments/{assignment_id}/view",
    summary="Confirm the pair was actually shown on screen (idempotent)",
)
async def confirm_view(
    assignment_id: UUID,
    auth: Annotated[AuthenticatedAccount, _limited("view", 120)],
    session: Session,
    ctx: Ctx,
) -> s.CupidAssignment:
    now = ctx.now()
    item = await svc.confirm_view(session, ctx, auth.account.id, assignment_id, now)
    return (await to_assignments(session, ctx, [item], now))[0]


@cupid_router.post(
    "/assignments/{assignment_id}/preview-skip",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="TEST ONLY: close without evaluating (never a vote; refused in production)",
)
async def preview_skip(
    assignment_id: UUID,
    auth: Annotated[AuthenticatedAccount, _limited("skip", 60)],
    session: Session,
    ctx: Ctx,
) -> Response:
    await svc.preview_skip(session, ctx, auth.account.id, assignment_id, ctx.now())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@assignment_media_router.get(
    "/{assignment_id}/{slot}/{position}/{variant}",
    summary="A pair member's photo through an assignment-bound, short-lived signed URL",
    response_class=Response,
    responses={200: {"content": {"image/webp": {}}}, 404: {"description": "Not available."}},
)
async def get_assignment_media(
    assignment_id: UUID,
    slot: s.PairSlot,
    position: Annotated[int, Path(ge=0, le=5)],
    variant: PhotoVariant,
    exp: Annotated[int, Query()],
    sig: Annotated[str, Query(max_length=128)],
    session: Session,
    ctx: Ctx,
    request: Request,
) -> Response:
    # Every failure yields the same 404 (nothing can be probed).
    photos: PhotosContainer = request.app.state.photos
    served = await serve_assignment_photo(
        session,
        ctx,
        photos.storage,
        assignment_id=assignment_id,
        slot=slot.value,
        position=position,
        variant=variant,
        exp=exp,
        sig=sig,
        now=ctx.now(),
    )
    if served is None:
        raise not_found()
    return Response(
        content=served.data,
        media_type="image/webp",
        headers={
            "Cache-Control": f"private, max-age={served.max_age}",
            "X-Content-Type-Options": "nosniff",
        },
    )
