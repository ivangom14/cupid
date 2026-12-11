"""PostgreSQL persistence of profiles, preferences, drafts and localities.

Write paths lock the owner's `profiles` row (`SELECT ... FOR UPDATE`) so that concurrent requests
of the same account serialise. Nothing here commits: the use case owns the transaction.
"""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.profiles.domain.catalog import (
    Gender,
    InterestId,
    LifestyleId,
    PromptId,
    TraitId,
)
from cupid_api.modules.profiles.domain.models import (
    About,
    Basics,
    Locality,
    Profile,
    PromptAnswer,
    Roles,
    SearchPreferences,
)
from cupid_api.modules.profiles.infrastructure.models import (
    LocalityModel,
    OnboardingDraftModel,
    ProfileInterestModel,
    ProfileLifestyleModel,
    ProfileModel,
    ProfilePromptModel,
    ProfileTraitModel,
    SearchPreferencesModel,
)


def _like_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class ProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    # ------------------------------------------------------------------ localities
    async def locality(self, locality_id: str) -> Locality | None:
        stmt = sa.select(LocalityModel.id, LocalityModel.name, LocalityModel.province).where(
            LocalityModel.id == locality_id
        )
        row = (await self.s.execute(stmt)).one_or_none()
        return Locality(row.id, row.name, row.province) if row is not None else None

    async def search_localities(self, normalized_prefix: str, limit: int) -> list[Locality]:
        stmt = (
            sa.select(LocalityModel.id, LocalityModel.name, LocalityModel.province)
            .where(LocalityModel.search_name.like(_like_escape(normalized_prefix) + "%", "\\"))
            .order_by(LocalityModel.population.desc(), LocalityModel.id)
            .limit(limit)
        )
        return [Locality(r.id, r.name, r.province) for r in (await self.s.execute(stmt)).all()]

    # ------------------------------------------------------------------ profile row
    async def create_if_missing(self, account_id: uuid.UUID, now: datetime) -> bool:
        """INSERT ... ON CONFLICT DO NOTHING. True when THIS call created the row (race-safe)."""
        stmt = (
            pg_insert(ProfileModel)
            .values(account_id=account_id, created_at=now, updated_at=now)
            .on_conflict_do_nothing(index_elements=[ProfileModel.account_id])
            .returning(ProfileModel.account_id)
        )
        return (await self.s.execute(stmt)).scalar_one_or_none() is not None

    async def lock_row(self, account_id: uuid.UUID) -> ProfileModel | None:
        stmt = (
            sa.select(ProfileModel)
            .where(ProfileModel.account_id == account_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def load(self, account_id: uuid.UUID) -> Profile | None:
        """The stored profile (no birth date, no photo count), or None when there is no row."""
        row = await self.s.get(ProfileModel, account_id, populate_existing=True)
        if row is None:
            return None
        locality = await self.locality(row.locality_id) if row.locality_id else None
        interests = await self._ordered(ProfileInterestModel, account_id)
        lifestyle = await self._ordered(ProfileLifestyleModel, account_id)
        traits = await self._ordered(ProfileTraitModel, account_id)
        prompts = (
            await self.s.scalars(
                sa.select(ProfilePromptModel)
                .where(ProfilePromptModel.account_id == account_id)
                .order_by(ProfilePromptModel.position)
            )
        ).all()
        prefs = await self.preferences(account_id)
        return Profile(
            id=account_id,
            roles=Roles(cupid=row.is_cupid, seeking=row.is_seeking),
            basics=Basics(
                first_name=row.first_name,
                city=locality,
                gender=Gender(row.gender) if row.gender else None,
            ),
            about=About(
                bio=row.bio,
                occupation=row.occupation,
                interests=[InterestId(i) for i in interests],
                lifestyle=[LifestyleId(i) for i in lifestyle],
                traits=[TraitId(i) for i in traits],
            ),
            prompts=[PromptAnswer(PromptId(p.question_id), p.answer) for p in prompts],
            preferences=prefs,
            updated_at=row.updated_at,
            version=row.version,
        )

    async def _ordered(self, model: Any, account_id: uuid.UUID) -> list[str]:
        id_column = {
            ProfileInterestModel: ProfileInterestModel.interest_id,
            ProfileLifestyleModel: ProfileLifestyleModel.lifestyle_id,
            ProfileTraitModel: ProfileTraitModel.trait_id,
        }[model]
        stmt = sa.select(id_column).where(model.account_id == account_id).order_by(model.position)
        return list((await self.s.scalars(stmt)).all())

    async def replace_list(
        self, model: Any, account_id: uuid.UUID, ids: list[str], column: str
    ) -> None:
        """Replace an ordered id list (delete first: UNIQUE (account, position) is immediate)."""
        await self.s.execute(sa.delete(model).where(model.account_id == account_id))
        if ids:
            await self.s.execute(
                sa.insert(model),
                [
                    {"account_id": account_id, column: value, "position": index}
                    for index, value in enumerate(ids)
                ],
            )

    async def replace_prompts(self, account_id: uuid.UUID, prompts: list[PromptAnswer]) -> None:
        await self.s.execute(
            sa.delete(ProfilePromptModel).where(ProfilePromptModel.account_id == account_id)
        )
        if prompts:
            await self.s.execute(
                sa.insert(ProfilePromptModel),
                [
                    {
                        "account_id": account_id,
                        "question_id": p.question_id.value,
                        "answer": p.answer,
                        "position": index,
                    }
                    for index, p in enumerate(prompts)
                ],
            )

    # ------------------------------------------------------------------ preferences
    async def preferences(self, account_id: uuid.UUID) -> SearchPreferences | None:
        row = await self.s.get(SearchPreferencesModel, account_id, populate_existing=True)
        if row is None:
            return None
        return SearchPreferences(
            genders=[Gender(g) for g in row.genders],
            age_min=row.age_min,
            age_max=row.age_max,
            max_distance_km=row.max_distance_km,
            any_gender=row.any_gender,
            version=row.version,
        )

    async def save_preferences(
        self, account_id: uuid.UUID, prefs: SearchPreferences, now: datetime
    ) -> int:
        """Insert (version 1) or update (version + 1). The profile row is already locked."""
        stored = (
            await self.s.execute(
                sa.select(SearchPreferencesModel.version).where(
                    SearchPreferencesModel.account_id == account_id
                )
            )
        ).scalar_one_or_none()
        values = {
            "genders": [g.value for g in prefs.genders],
            "any_gender": prefs.any_gender,
            "age_min": prefs.age_min,
            "age_max": prefs.age_max,
            "max_distance_km": prefs.max_distance_km,
            "updated_at": now,
        }
        if stored is None:
            await self.s.execute(
                sa.insert(SearchPreferencesModel).values(account_id=account_id, **values)
            )
            return 1
        await self.s.execute(
            sa.update(SearchPreferencesModel)
            .where(SearchPreferencesModel.account_id == account_id)
            .values(version=SearchPreferencesModel.version + 1, **values)
        )
        return stored + 1

    async def preferences_version(self, account_id: uuid.UUID) -> int:
        value = (
            await self.s.execute(
                sa.select(SearchPreferencesModel.version).where(
                    SearchPreferencesModel.account_id == account_id
                )
            )
        ).scalar_one_or_none()
        return value or 0

    # ------------------------------------------------------------------ drafts
    async def draft(self, account_id: uuid.UUID) -> OnboardingDraftModel | None:
        return await self.s.get(OnboardingDraftModel, account_id, populate_existing=True)

    async def create_draft_if_missing(
        self, account_id: uuid.UUID, step: str, values: dict[str, Any], now: datetime
    ) -> bool:
        stmt = (
            pg_insert(OnboardingDraftModel)
            .values(account_id=account_id, step=step, values=values, revision=1, updated_at=now)
            .on_conflict_do_nothing(index_elements=[OnboardingDraftModel.account_id])
            .returning(OnboardingDraftModel.account_id)
        )
        return (await self.s.execute(stmt)).scalar_one_or_none() is not None

    async def lock_draft(self, account_id: uuid.UUID) -> OnboardingDraftModel | None:
        stmt = (
            sa.select(OnboardingDraftModel)
            .where(OnboardingDraftModel.account_id == account_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def delete_draft(self, account_id: uuid.UUID) -> None:
        await self.s.execute(
            sa.delete(OnboardingDraftModel).where(OnboardingDraftModel.account_id == account_id)
        )
