"""Account-lifecycle listener of the profiles module (Phase 4 contract §3).

Runs INSIDE the identity transaction (never commits). Consent withdrawal retires everything that
depends on `sensitive_profile_data`; account deletion erases the profile and the draft.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.profiles.infrastructure.models import (
    OnboardingDraftModel,
    ProfileModel,
    SearchPreferencesModel,
)


class ProfilesLifecycleListener:
    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        # Cascades to interests, lifestyle, traits, prompts and search preferences.
        await session.execute(sa.delete(ProfileModel).where(ProfileModel.account_id == account_id))
        await session.execute(
            sa.delete(OnboardingDraftModel).where(OnboardingDraftModel.account_id == account_id)
        )

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        if kind != ConsentKind.SENSITIVE_PROFILE_DATA or granted:
            return
        # Lock first so a concurrent profile write cannot re-insert what we are removing.
        await session.execute(
            sa.select(ProfileModel.account_id)
            .where(ProfileModel.account_id == account_id)
            .with_for_update()
        )
        await session.execute(
            sa.update(ProfileModel)
            .where(
                ProfileModel.account_id == account_id,
                sa.or_(ProfileModel.is_seeking, ProfileModel.gender.is_not(None)),
            )
            .values(
                is_seeking=False,
                is_cupid=True,
                gender=None,
                version=ProfileModel.version + 1,
                updated_at=now,
            )
        )
        await session.execute(
            sa.delete(SearchPreferencesModel).where(SearchPreferencesModel.account_id == account_id)
        )
        # The draft may hold a typed gender or preferences: drop exactly those keys.
        await session.execute(
            sa.text(
                "UPDATE onboarding_drafts SET \"values\" = \"values\" - 'gender' - 'preferences', "
                "revision = revision + 1, updated_at = :now WHERE account_id = :a "
                "AND jsonb_exists_any(\"values\", ARRAY['gender', 'preferences'])"
            ),
            {"a": account_id, "now": now},
        )

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        return False  # profiles keeps no files
