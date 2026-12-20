"""HTTP routers of the profiles module (Phase 4 contract §2.1).

Every `/me/*` route requires an authenticated account with no pending requirements: the identity
comes ONLY from the access token (`require_ready_account`). Bodies are `extra="forbid"`.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.profiles.application.service import ProfileService, ProfileUpdateInput
from cupid_api.modules.profiles.domain.rules import RawPrompt
from cupid_api.modules.profiles.presentation import schemas as s
from cupid_api.modules.profiles.presentation.mapping import (
    build_catalog,
    locality_option,
    to_draft,
    to_my_profile,
    to_public_profile_view,
    to_raw_about,
    to_raw_basics,
    to_raw_preferences,
)
from cupid_api.modules.safety.domain.vocabulary import Capability
from cupid_api.modules.safety.presentation.dependencies import member

_PROBLEM = {"model": s.ProblemDetail}
_ME_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {**_PROBLEM, "description": "Requirements pending or consent required."},
    409: {**_PROBLEM, "description": "Version conflict."},
    422: {**_PROBLEM, "description": "Validation failed."},
}

catalog_router = APIRouter(
    prefix="/catalog",
    tags=["catalog"],
    responses={422: {**_PROBLEM, "description": "Invalid query."}},
)
me_router = APIRouter(prefix="/me", tags=["me"], responses=_ME_RESPONSES)

# Phase 8: every `/me` route stays behind the safety guard. A suspended account is refused (403
# `account_suspended`); changing PUBLIC content (texts) also needs the `publish` capability.
# Reading the own profile and the other writes (roles, preferences, draft) only need no suspension.
Caller = Annotated[AuthenticatedAccount, member()]
Publisher = Annotated[AuthenticatedAccount, member(Capability.PUBLISH)]


async def get_profile_service(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> ProfileService:
    identity = request.app.state.identity
    return ProfileService(
        session,
        lambda: identity.clock.now(),
        request.app.state.profile_photos,
        getattr(request.app.state, "account_changes", None),
    )


Service = Annotated[ProfileService, Depends(get_profile_service)]


@catalog_router.get("/profile", summary="Profile vocabulary, labels and limits")
async def get_profile_catalog() -> s.ProfileCatalog:
    return build_catalog()


@catalog_router.get("/localities", summary="Search Spanish municipalities (prefix, accent-free)")
async def search_localities(
    q: Annotated[str, Query(min_length=2, max_length=60)],
    service: Service,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> list[s.LocalityOption]:
    return [locality_option(item) for item in await service.search_localities(q, limit)]


@me_router.get("/profile", summary="My profile (owner projection)")
async def get_my_profile(auth: Caller, service: Service) -> s.MyProfile:
    return to_my_profile(await service.get_profile(auth.account.id))


@me_router.patch("/profile", summary="Create or update profile sections")
async def update_my_profile(
    body: s.ProfileUpdate, auth: Publisher, service: Service
) -> s.MyProfile:
    data = ProfileUpdateInput(
        expected_version=body.expected_version,
        basics=to_raw_basics(body.basics) if body.basics is not None else None,
        about=to_raw_about(body.about) if body.about is not None else None,
        prompts=(
            [RawPrompt(p.question_id, p.answer) for p in body.prompts]
            if body.prompts is not None
            else None
        ),
    )
    return to_my_profile(await service.update_profile(auth.account.id, data))


@me_router.put("/roles", summary="Set roles (at least one; seeking requires consent)")
async def put_roles(body: s.RolesUpdate, auth: Caller, service: Service) -> s.MyProfile:
    return to_my_profile(await service.set_roles(auth.account.id, body.cupid, body.seeking))


@me_router.put("/preferences", summary="Set private search preferences (strict limits)")
async def put_preferences(
    body: s.SearchPreferencesInput, auth: Caller, service: Service
) -> s.MyProfile:
    view = await service.set_preferences(
        auth.account.id, to_raw_preferences(body), body.expected_version
    )
    return to_my_profile(view)


@me_router.get("/profile/preview", summary="How others will see me")
async def get_preview(auth: Caller, service: Service) -> s.PublicProfileView:
    return to_public_profile_view(await service.preview(auth.account.id))


@me_router.get("/onboarding-draft", summary="My onboarding draft (never published)")
async def get_draft(auth: Caller, service: Service) -> s.OnboardingDraftEnvelope:
    draft = await service.get_draft(auth.account.id)
    return s.OnboardingDraftEnvelope(draft=to_draft(draft) if draft is not None else None)


@me_router.put("/onboarding-draft", summary="Save the onboarding draft")
async def put_draft(
    body: s.OnboardingDraftInput, auth: Caller, service: Service
) -> s.OnboardingDraft:
    draft = await service.put_draft(auth.account.id, body.step, body.values, body.expected_revision)
    return to_draft(draft)


@me_router.delete(
    "/onboarding-draft", status_code=status.HTTP_204_NO_CONTENT, summary="Discard the draft"
)
async def delete_draft(auth: Caller, service: Service) -> Response:
    await service.delete_draft(auth.account.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
