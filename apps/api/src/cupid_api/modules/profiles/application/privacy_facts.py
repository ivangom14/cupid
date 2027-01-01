"""The requester's own profile data for the export (Phase 15)."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.privacy_facts import capped
from cupid_api.modules.profiles.infrastructure.models import (
    LocalityModel,
    OnboardingDraftModel,
    ProfileInterestModel,
    ProfileModel,
    SearchPreferencesModel,
)


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    profile = await session.get(ProfileModel, account_id)
    preferences = await session.get(SearchPreferencesModel, account_id)
    draft = await session.get(OnboardingDraftModel, account_id)
    interests, truncated = await capped(
        session,
        sa.select(ProfileInterestModel.interest_id)
        .where(ProfileInterestModel.account_id == account_id)
        .order_by(ProfileInterestModel.position),
    )
    locality = None
    if profile is not None and profile.locality_id is not None:
        row = (
            await session.execute(
                sa.select(LocalityModel.name, LocalityModel.province, LocalityModel.country).where(
                    LocalityModel.id == profile.locality_id
                )
            )
        ).one_or_none()
        if row is not None:  # the municipality only: the app never stores a person's coordinates
            locality = {
                "id": profile.locality_id,
                "name": row.name,
                "province": row.province,
                "country": row.country,
            }
    return {
        "profile": None
        if profile is None
        else {
            "firstName": profile.first_name,
            "gender": profile.gender,
            "bio": profile.bio,
            "occupation": profile.occupation,
            "locality": locality,
            "createdAt": profile.created_at,
            "updatedAt": profile.updated_at,
        },
        "modes": None
        if profile is None
        else {"cupid": profile.is_cupid, "seeking": profile.is_seeking},
        "interests": list(interests),
        "preferences": None
        if preferences is None
        else {
            "genders": preferences.genders,
            "anyGender": preferences.any_gender,
            "ageMin": preferences.age_min,
            "ageMax": preferences.age_max,
            "maxDistanceKm": preferences.max_distance_km,
            "updatedAt": preferences.updated_at,
        },
        "onboardingDraft": None
        if draft is None
        else {"step": draft.step, "values": draft.values, "updatedAt": draft.updated_at},
        "truncated": truncated,
    }
