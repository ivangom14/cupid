"""HTTP routers: the public catalog and the development-only `/me` sandbox."""

from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request, Response, status

from cupid_api.core.errors import problem_response
from cupid_api.modules.profiles.application.service import ProfileService, ProfileUpdateInput
from cupid_api.modules.profiles.domain.errors import DomainValidationError, ProfileNotFoundError
from cupid_api.modules.profiles.domain.rules import (
    RawAbout,
    RawBasics,
    RawCrop,
    RawPhoto,
    RawPreferences,
    RawPrompt,
)
from cupid_api.modules.profiles.presentation import schemas as s
from cupid_api.modules.profiles.presentation.mapping import (
    build_catalog,
    to_completeness,
    to_my_profile,
    to_photo_meta,
    to_public_view,
)

DEV_USER_HEADER = "X-Dev-User-Id"

_PROBLEM = {"model": s.ProblemDetail}
_ME_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Missing or invalid X-Dev-User-Id."},
    404: {**_PROBLEM, "description": "Profile not found."},
    422: {**_PROBLEM, "description": "Validation failed."},
}

catalog_router = APIRouter(prefix="/catalog", tags=["catalog"])
me_router = APIRouter(prefix="/me", tags=["me (dev sandbox)"], responses=_ME_RESPONSES)


@catalog_router.get("/profile", summary="Profile vocabulary, labels and limits")
async def get_profile_catalog() -> s.ProfileCatalog:
    return build_catalog()


# ------------------------------------------------------------------------------ dependencies
def current_user_id(
    x_dev_user_id: Annotated[str | None, Header(alias=DEV_USER_HEADER)] = None,
) -> UUID:
    """Development-only identity. NOT authentication: Phase 3 replaces this dependency."""
    if x_dev_user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing development user header.")
    try:
        return UUID(x_dev_user_id)
    except ValueError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Invalid development user header."
        ) from None


def get_profile_service(request: Request) -> ProfileService:
    service: ProfileService = request.app.state.profile_service
    return service


UserId = Annotated[UUID, Depends(current_user_id)]
Service = Annotated[ProfileService, Depends(get_profile_service)]


# ------------------------------------------------------------------------------ routes
@me_router.get("/profile", summary="My profile")
async def get_my_profile(user_id: UserId, service: Service) -> s.MyProfile:
    return to_my_profile(await service.get_profile(user_id))


@me_router.patch("/profile", summary="Create or update profile sections")
async def update_my_profile(
    body: s.ProfileUpdate, user_id: UserId, service: Service
) -> s.MyProfile:
    data = ProfileUpdateInput(
        basics=(
            RawBasics(
                first_name=body.basics.first_name,
                birth_date=body.basics.birth_date,
                city=body.basics.city,
                gender=body.basics.gender,
            )
            if body.basics
            else None
        ),
        about=(
            RawAbout(
                bio=body.about.bio,
                occupation=body.about.occupation,
                interests=body.about.interests,
                lifestyle=body.about.lifestyle,
                traits=body.about.traits,
            )
            if body.about
            else None
        ),
        prompts=(
            [RawPrompt(p.question_id, p.answer) for p in body.prompts]
            if body.prompts is not None
            else None
        ),
    )
    return to_my_profile(await service.update_profile(user_id, data))


@me_router.put("/roles", summary="Set roles (at least one must be active)")
async def put_roles(body: s.RolesUpdate, user_id: UserId, service: Service) -> s.MyProfile:
    return to_my_profile(await service.set_roles(user_id, body.cupid, body.seeking))


@me_router.put("/preferences", summary="Set private search preferences")
async def put_preferences(
    body: s.SearchPreferencesInput, user_id: UserId, service: Service
) -> s.MyProfile:
    raw = RawPreferences(
        genders=body.genders,
        age_min=body.age_min,
        age_max=body.age_max,
        max_distance_km=body.max_distance_km,
        any_gender=body.any_gender,
    )
    return to_my_profile(await service.set_preferences(user_id, raw))


@me_router.get("/profile/completeness", summary="Profile completeness")
async def get_completeness(user_id: UserId, service: Service) -> s.ProfileCompleteness:
    return to_completeness(await service.completeness(user_id))


@me_router.get("/profile/preview", summary="How others will see me")
async def get_preview(user_id: UserId, service: Service) -> s.PublicProfileView:
    return to_public_view(await service.preview(user_id))


@me_router.post("/photos", status_code=status.HTTP_201_CREATED, summary="Register a photo")
async def register_photo(
    body: s.PhotoRegistration, user_id: UserId, service: Service
) -> s.PhotoMeta:
    photo = await service.register_photo(
        user_id,
        RawPhoto(
            body.mime_type,
            body.byte_size,
            body.width,
            body.height,
            _raw_crop(body.crop) if body.crop is not None else None,
        ),
    )
    return to_photo_meta(photo)


def _raw_crop(crop: s.PhotoCrop) -> RawCrop:
    return RawCrop(x=crop.x, y=crop.y, width=crop.width, height=crop.height)


@me_router.patch("/photos/{photo_id}", summary="Set the framing (crop) of a photo")
async def update_photo_crop(
    photo_id: UUID, body: s.PhotoCropUpdate, user_id: UserId, service: Service
) -> s.PhotoMeta:
    photo = await service.set_photo_crop(user_id, photo_id, _raw_crop(body.crop))
    return to_photo_meta(photo)


@me_router.put("/photos/order", summary="Reorder photos (exact permutation)")
async def put_photo_order(body: s.PhotoOrder, user_id: UserId, service: Service) -> s.MyProfile:
    return to_my_profile(await service.reorder_photos(user_id, body.photo_ids))


@me_router.delete(
    "/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a photo"
)
async def delete_photo(photo_id: UUID, user_id: UserId, service: Service) -> Response:
    await service.delete_photo(user_id, photo_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------------------ errors
async def _validation_error(request: Request, exc: Exception) -> Any:
    exc = cast(DomainValidationError, exc)
    return problem_response(
        422,
        "Profile validation failed.",
        instance=request.url.path,
        extra={"errors": [{"field": e.field, "code": e.code.value} for e in exc.errors]},
    )


async def _not_found(request: Request, exc: Exception) -> Any:
    return problem_response(404, "Resource not found.", instance=request.url.path)


def register_profile_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainValidationError, _validation_error)
    app.add_exception_handler(ProfileNotFoundError, _not_found)
