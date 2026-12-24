"""HTTP routers of the reputation module (Phase 10, contract 10 §5).

Identity ONLY from the access token. Reading routes need the Cupid role (403
`cupid_role_required`, checked in the service); a suspended account gets 403 `account_suspended`
from the safety guard. No route accepts an account id, writes a score, level, badge or position,
or returns another Cupid's private data.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.reputation.application import rewards_service, service
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.application.errors import rate_limited
from cupid_api.modules.reputation.presentation import schemas as s
from cupid_api.modules.safety.domain.vocabulary import Capability
from cupid_api.modules.safety.presentation.dependencies import member

_PROBLEM = {"model": s.ReputationProblem}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {**_PROBLEM, "description": "Requirements pending, suspended or Cupid role required."},
    404: {**_PROBLEM, "description": "Not found (or not visible)."},
    410: {**_PROBLEM, "description": "No longer available."},
    422: {**_PROBLEM, "description": "Validation failed."},
    429: {**_PROBLEM, "description": "Too many requests."},
}

reputation_router = APIRouter(prefix="/cupid", tags=["reputation"], responses=_RESPONSES)
feedback_router = APIRouter(prefix="/matches", tags=["reputation"], responses=_RESPONSES)

Session = Annotated[AsyncSession, Depends(get_session)]


def get_ctx(request: Request) -> ReputationContext:
    ctx: ReputationContext = request.app.state.reputation
    return ctx


Ctx = Annotated[ReputationContext, Depends(get_ctx)]


def _limited(scope: str, limit: int | None, capability: Capability | None = None) -> Any:
    """`limit=None` reads the per-minute rate from the versioned policy (feedback, C-16)."""

    async def dependency(
        auth: Annotated[AuthenticatedAccount, member(capability)], request: Request, ctx: Ctx
    ) -> AuthenticatedAccount:
        per_minute = ctx.policy.feedback_rate_per_minute if limit is None else limit
        retry = request.app.state.identity.limiter.hit(
            f"reputation:{scope}:{auth.account.id}", per_minute, 60, ctx.now()
        )
        if retry is not None:
            raise rate_limited(retry)
        return auth

    return Depends(dependency)


@reputation_router.get("/reputation", summary="My reputation, level, progress and ranking status")
async def get_my_reputation(
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)], session: Session, ctx: Ctx
) -> s.MyReputation:
    return await service.my_reputation(session, ctx, auth.account.id, ctx.now())


@reputation_router.get("/reputation/history", summary="Evolution of my level (monthly)")
async def get_my_history(
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)], session: Session, ctx: Ctx
) -> s.ReputationHistory:
    return await service.my_history(session, ctx, auth.account.id, ctx.now())


@reputation_router.put(
    "/reputation/ranking-participation",
    summary="Join or leave the ranking (voluntary, revocable)",
)
async def put_participation(
    body: s.RankingParticipationIn,
    auth: Annotated[AuthenticatedAccount, _limited("participation", 10)],
    session: Session,
    ctx: Ctx,
) -> s.RankingStatus:
    return await service.set_participation(
        session, ctx, auth.account.id, body.participate, ctx.now()
    )


@reputation_router.get("/badges", summary="Badge catalog with my earned badges")
async def get_badges(
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)], session: Session, ctx: Ctx
) -> s.BadgeCatalog:
    return await service.my_badges(session, ctx, auth.account.id, ctx.now())


@reputation_router.get("/ranking", summary="Ranking of Cupids by quality (cursor pagination)")
async def get_ranking(
    auth: Annotated[AuthenticatedAccount, _limited("ranking", 60)],
    session: Session,
    ctx: Ctx,
    cursor: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> s.RankingPage:
    return await service.ranking_page(session, ctx, auth.account.id, cursor, limit, ctx.now())


@reputation_router.get("/ranking/{handle}", summary="Public reputation of a ranked Cupid")
async def get_public_cupid(
    handle: Annotated[UUID, Path()],
    auth: Annotated[AuthenticatedAccount, _limited("ranking", 60)],
    session: Session,
    ctx: Ctx,
) -> s.PublicCupidReputation:
    return await service.public_cupid(session, ctx, auth.account.id, handle, ctx.now())


# --- Phase 11: rewards and «Descubrir Cupidos» (ADR 0026, contract 11 §5) -----------------------

RewardId = Annotated[str, Path(min_length=1, max_length=40, pattern=r"^[a-z0-9_]+$")]


@reputation_router.get("/rewards", summary="Reward catalog with my state, progress and benefits")
async def get_rewards(
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)], session: Session, ctx: Ctx
) -> s.RewardsOverview:
    return await rewards_service.overview(session, ctx, auth.account.id, ctx.now())


@reputation_router.get("/rewards/history", summary="My reward grants, newest first (cursor)")
async def get_reward_history(
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)],
    session: Session,
    ctx: Ctx,
    cursor: Annotated[str | None, Query(max_length=96)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> s.RewardHistoryPage:
    return await rewards_service.history(session, ctx, auth.account.id, cursor, limit, ctx.now())


@reputation_router.put("/rewards/seen", summary="Mark unlock celebrations as seen (idempotent)")
async def put_rewards_seen(
    body: s.RewardsSeenIn,
    auth: Annotated[AuthenticatedAccount, _limited("rewards-seen", 30)],
    session: Session,
    ctx: Ctx,
) -> s.RewardsSeenOut:
    return await rewards_service.mark_seen(session, ctx, auth.account.id, body.grant_ids, ctx.now())


@reputation_router.get("/rewards/{reward_id}", summary="One reward with all my grants of it")
async def get_reward(
    reward_id: RewardId,
    auth: Annotated[AuthenticatedAccount, _limited("get", 60)],
    session: Session,
    ctx: Ctx,
) -> s.RewardDetail:
    return await rewards_service.detail(session, ctx, auth.account.id, reward_id, ctx.now())


@reputation_router.put(
    "/spotlight-participation",
    summary="Join or leave «Descubrir Cupidos» (voluntary, revocable)",
)
async def put_spotlight_participation(
    body: s.SpotlightParticipationIn,
    auth: Annotated[AuthenticatedAccount, _limited("spotlight", 10)],
    session: Session,
    ctx: Ctx,
) -> s.SpotlightStatus:
    return await rewards_service.set_spotlight_participation(
        session, ctx, auth.account.id, body.participate, ctx.now()
    )


@reputation_router.get("/discover", summary="«Descubrir Cupidos»: the current spotlight run")
async def get_discover(
    auth: Annotated[AuthenticatedAccount, _limited("discover", 60)], session: Session, ctx: Ctx
) -> s.DiscoverPage:
    return await rewards_service.discover(session, ctx, auth.account.id, ctx.now())


@reputation_router.get("/public/{handle}", summary="Public card of a Cupid (ranking or spotlight)")
async def get_public_card(
    handle: Annotated[UUID, Path()],
    auth: Annotated[AuthenticatedAccount, _limited("ranking", 60)],
    session: Session,
    ctx: Ctx,
) -> s.PublicCupidReputation:
    return await rewards_service.public_card(session, ctx, auth.account.id, handle, ctx.now())


@feedback_router.get(
    "/{match_id}/recommendation-feedback",
    summary="My private feedback about the recommendation behind a connection",
)
async def get_feedback(
    match_id: Annotated[UUID, Path()],
    auth: Annotated[AuthenticatedAccount, _limited("feedback-get", 60, Capability.CONTACT)],
    session: Session,
    ctx: Ctx,
) -> s.RecommendationFeedbackView:
    return await service.get_feedback(session, ctx, auth.account.id, match_id, ctx.now())


@feedback_router.put(
    "/{match_id}/recommendation-feedback",
    summary="Give or change my private feedback (one per person and connection)",
)
async def put_feedback(
    match_id: Annotated[UUID, Path()],
    body: s.RecommendationFeedbackIn,
    auth: Annotated[AuthenticatedAccount, _limited("feedback", None, Capability.CONTACT)],
    session: Session,
    ctx: Ctx,
) -> s.RecommendationFeedbackView:
    return await service.put_feedback(
        session, ctx, auth.account.id, match_id, body.value, ctx.now()
    )
