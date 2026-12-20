"""HTTP routers of the connections module (Phase 7, contract 07 §5).

Identity ONLY from the access token (`require_ready_account`). No route accepts an account id, lists
other people's recommendations or matches, creates a match directly, or changes a match state
other than ending one's own connection. Per-account rate limits use the identity limiter.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.connections.application import decisions, feed, impact, matches
from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.errors import match_not_found, rate_limited
from cupid_api.modules.connections.application.media import MediaKind, MediaSide
from cupid_api.modules.connections.application.serving import serve_connection_photo
from cupid_api.modules.connections.domain.rules import Decision, RevertKind
from cupid_api.modules.connections.presentation import mapping
from cupid_api.modules.connections.presentation import schemas as s
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.photos.application.container import PhotosContainer
from cupid_api.modules.profiles.domain.catalog import PhotoVariant
from cupid_api.modules.safety.domain.vocabulary import Capability
from cupid_api.modules.safety.presentation.dependencies import member

_PROBLEM = {"model": s.ConnectionProblem}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {**_PROBLEM, "description": "Requirements pending or role required."},
    404: {**_PROBLEM, "description": "Not found (or not yours)."},
    409: {**_PROBLEM, "description": "Conflict (decision, undo, match, operationId)."},
    410: {**_PROBLEM, "description": "Recommendation expired or no longer available."},
    422: {**_PROBLEM, "description": "Validation failed."},
    429: {**_PROBLEM, "description": "Too many requests."},
}
_CHANGED: dict[int | str, dict[str, Any]] = {
    200: {"model": s.ConnectionReceipt, "description": "Already processed (replayed)."},
    201: {"model": s.ConnectionReceipt, "description": "Recorded."},
}

recommendations_router = APIRouter(
    prefix="/recommendations", tags=["recommendations"], responses=_RESPONSES
)
matches_router = APIRouter(prefix="/matches", tags=["matches"], responses=_RESPONSES)
connections_router = APIRouter(prefix="/connections", tags=["connections"], responses=_RESPONSES)
impact_router = APIRouter(prefix="/cupid", tags=["cupid"], responses=_RESPONSES)
connection_media_router = APIRouter(
    prefix="/media/connections",
    tags=["media"],
    responses={422: {**_PROBLEM, "description": "Invalid query."}},
)

Session = Annotated[AsyncSession, Depends(get_session)]


def get_ctx(request: Request) -> ConnectionsContext:
    ctx: ConnectionsContext = request.app.state.connections
    return ctx


Ctx = Annotated[ConnectionsContext, Depends(get_ctx)]


def _limited(scope: str, limit: int, capability: Capability | None = None) -> Any:
    """Per-account limit (`limit` per minute) on top of authentication (401 comes first) and the
    safety guard: a suspended account gets 403 `account_suspended`; `capability` (decisions need
    `contact`) gets 403 `capability_restricted` (both describe the caller's OWN state)."""

    async def dependency(
        auth: Annotated[AuthenticatedAccount, member(capability)], request: Request, ctx: Ctx
    ) -> AuthenticatedAccount:
        retry = request.app.state.identity.limiter.hit(
            f"connections:{scope}:{auth.account.id}", limit, 60, ctx.now()
        )
        if retry is not None:
            raise rate_limited(retry)
        return auth

    return Depends(dependency)


def _receipt(response: Response, result: Any) -> s.ConnectionReceipt:
    receipt = mapping.to_receipt(result)
    response.status_code = status.HTTP_200_OK if receipt.replayed else status.HTTP_201_CREATED
    return receipt


# ------------------------------------------------------------------------------ recommendations
@recommendations_router.get("", summary="My recommendations («Para ti»): pending + reviewed")
async def list_recommendations(
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)],
    session: Session,
    ctx: Ctx,
    limit: Annotated[int | None, Query(ge=1, le=10)] = None,
) -> s.RecommendationFeed:
    now = ctx.now()
    result = await feed.build_feed(
        session, ctx, auth.account.id, limit or ctx.policy.page_size, now
    )
    return await mapping.to_feed(session, ctx, result, now)


@recommendations_router.get("/{recommendation_id}", summary="One of my recommendations")
async def get_recommendation(
    recommendation_id: UUID,
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)],
    session: Session,
    ctx: Ctx,
) -> s.Recommendation:
    now = ctx.now()
    item = await feed.get_recommendation(session, ctx, auth.account.id, recommendation_id, now)
    return (await mapping.to_recommendations(session, ctx, [item], now))[0]


@recommendations_router.post(
    "/{recommendation_id}/view", summary="Confirm the recommendation was shown (idempotent)"
)
async def view_recommendation(
    recommendation_id: UUID,
    auth: Annotated[AuthenticatedAccount, _limited("view", 120)],
    session: Session,
    ctx: Ctx,
) -> s.Recommendation:
    now = ctx.now()
    item = await feed.confirm_view(session, ctx, auth.account.id, recommendation_id, now)
    return (await mapping.to_recommendations(session, ctx, [item], now))[0]


@recommendations_router.post(
    "/{recommendation_id}/decision",
    status_code=status.HTTP_201_CREATED,
    summary="«Me interesa» / «Descartar» — idempotent by operationId; a match only if mutual",
    responses=_CHANGED,
)
async def decide(
    recommendation_id: UUID,
    body: s.DecisionRequest,
    auth: Annotated[AuthenticatedAccount, _limited("decide", 60, Capability.CONTACT)],
    session: Session,
    ctx: Ctx,
    response: Response,
) -> s.ConnectionReceipt:
    result = await decisions.decide(
        session,
        ctx,
        auth.account.id,
        recommendation_id,
        Decision(body.decision.value),
        body.operation_id,
        ctx.now(),
    )
    return _receipt(response, result)


def _revert_route(kind: RevertKind, summary: str) -> Any:
    async def route(
        recommendation_id: UUID,
        body: s.OperationRequest,
        auth: Annotated[AuthenticatedAccount, _limited("revert", 30, Capability.CONTACT)],
        session: Session,
        ctx: Ctx,
        response: Response,
    ) -> s.ConnectionReceipt:
        result = await decisions.revert(
            session, ctx, auth.account.id, recommendation_id, kind, body.operation_id, ctx.now()
        )
        return _receipt(response, result)

    route.__name__ = f"{kind.value}_recommendation"
    recommendations_router.post(
        f"/{{recommendation_id}}/{kind.value}",
        status_code=status.HTTP_201_CREATED,
        summary=summary,
        responses=_CHANGED,
    )(route)
    return route


_revert_route(RevertKind.UNDO, "Undo my latest decision (short window)")
_revert_route(RevertKind.WITHDRAW, "Withdraw my pending interest")
_revert_route(RevertKind.RECOVER, "Recover a recommendation I declined (limited)")


@connections_router.get(
    "/operations/{operation_id}", summary="Result of one of my connection operations"
)
async def get_operation(
    operation_id: UUID,
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)],
    session: Session,
) -> s.ConnectionReceipt:
    return mapping.to_receipt(
        await decisions.receipt_of_operation(session, auth.account.id, operation_id)
    )


# ------------------------------------------------------------------------------ matches
@matches_router.get("", summary="My active connections (newest first)")
async def list_matches(
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)],
    session: Session,
    ctx: Ctx,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> s.MatchPage:
    now = ctx.now()
    items, next_cursor = await matches.list_matches(
        session, ctx, auth.account.id, cursor, limit, now
    )
    return s.MatchPage(
        items=await mapping.to_match_summaries(session, ctx, items, now), next_cursor=next_cursor
    )


@matches_router.get("/{match_id}", summary="One of my connections (profile only while active)")
async def get_match(
    match_id: UUID,
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)],
    session: Session,
    ctx: Ctx,
) -> s.MatchDetail:
    now = ctx.now()
    item = await matches.get_match(session, ctx, auth.account.id, match_id, now)
    return await mapping.to_match_detail(session, ctx, item, now)


@matches_router.post(
    "/{match_id}/celebrated",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="The celebration of this connection was shown to me (idempotent)",
)
async def match_celebrated(
    match_id: UUID,
    auth: Annotated[AuthenticatedAccount, _limited("view", 120)],
    session: Session,
    ctx: Ctx,
) -> Response:
    await matches.mark_celebrated(session, ctx, auth.account.id, match_id, ctx.now())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@matches_router.post(
    "/{match_id}/end",
    status_code=status.HTTP_201_CREATED,
    summary="End this connection (unilateral, idempotent; the other person is not told who)",
    responses=_CHANGED,
)
async def end_match(
    match_id: UUID,
    body: s.OperationRequest,
    auth: Annotated[AuthenticatedAccount, _limited("revert", 30)],
    session: Session,
    ctx: Ctx,
    response: Response,
) -> s.ConnectionReceipt:
    result = await matches.end_match(
        session, ctx, auth.account.id, match_id, body.operation_id, ctx.now()
    )
    return _receipt(response, result)


# ------------------------------------------------------------------------------ impact
@impact_router.get("/impact", summary="My aggregate impact as a Cupid")
async def get_impact(
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)], session: Session, ctx: Ctx
) -> s.CupidImpact:
    return await impact.cupid_impact(session, ctx, auth.account.id, ctx.now())


# ------------------------------------------------------------------------------ media
@connection_media_router.get(
    "/{kind}/{handle}/{side}/{position}/{variant}",
    summary="A photo of a recommended person or a connection, through a short-lived signed URL",
    response_class=Response,
    responses={200: {"content": {"image/webp": {}}}, 404: {"description": "Not available."}},
)
async def get_connection_media(
    kind: MediaKind,
    handle: UUID,
    side: MediaSide,
    position: Annotated[int, Path(ge=0, le=5)],
    variant: PhotoVariant,
    exp: Annotated[int, Query()],
    sig: Annotated[str, Query(max_length=128)],
    session: Session,
    ctx: Ctx,
    request: Request,
) -> Response:
    photos: PhotosContainer = request.app.state.photos
    served = await serve_connection_photo(
        session,
        ctx,
        photos.storage,
        kind=kind,
        handle=handle,
        side=side,
        position=position,
        variant=variant,
        exp=exp,
        sig=sig,
        now=ctx.now(),
    )
    if served is None:
        raise match_not_found()  # the same 404 for every failure
    return Response(
        content=served.data,
        media_type="image/webp",
        headers={
            "Cache-Control": f"private, max-age={served.max_age}",
            "X-Content-Type-Options": "nosniff",
        },
    )
