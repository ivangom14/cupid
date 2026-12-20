"""Public interface of the profiles module for matchmaking (Phase 5, contract §3.1).

The ONLY way matchmaking learns about profiles: eligibility is decided by
`profiles.domain.rules.compute_eligibility` (never duplicated), reads are batched (no N+1) and
nothing here writes. Sensitive data (gender, preferences, birth date, locality) is returned only as
`CandidateFacts` for the server-side engine; the public projection is `public_views_many`.
"""

import uuid
from collections.abc import Collection, Sequence
from datetime import UTC, date, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import AccountFacts, account_facts_many
from cupid_api.modules.matchmaking.domain.model import CandidateFacts
from cupid_api.modules.profiles.application.service import account_state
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
    PublicProfile,
    Roles,
    SearchPreferences,
)
from cupid_api.modules.profiles.domain.rules import (
    compute_completeness,
    compute_eligibility,
    to_cupid_view,
)
from cupid_api.modules.profiles.infrastructure.models import (
    LocalityModel,
    ProfileInterestModel,
    ProfileLifestyleModel,
    ProfileModel,
    ProfilePromptModel,
    ProfileTraitModel,
    SearchPreferencesModel,
)
from cupid_api.modules.safety.application.policy import safety_of_many
from cupid_api.modules.safety.domain.vocabulary import Capability


async def _photo_counts(session: AsyncSession, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
    # Lazy import (same pattern as `PhotosModuleDirectory`): profiles works without photos wired.
    from cupid_api.modules.photos.application.queries import count_ready_photos_many

    return await count_ready_photos_many(session, ids)


async def _ordered_ids(
    session: AsyncSession,
    ids: list[uuid.UUID],
    account_col: Any,
    value_col: Any,
    position_col: Any,
) -> dict[uuid.UUID, list[str]]:
    rows = await session.execute(
        sa.select(account_col, value_col)
        .where(account_col.in_(ids))
        .order_by(account_col, position_col)
    )
    out: dict[uuid.UUID, list[str]] = {}
    for account_id, value in rows.all():
        out.setdefault(account_id, []).append(value)
    return out


async def load_profiles(
    session: AsyncSession, ids: Collection[uuid.UUID], with_photo_counts: bool = True
) -> dict[uuid.UUID, Profile]:
    """Profiles (no birth date) of many accounts in a fixed number of queries; missing = absent."""
    wanted = list(set(ids))
    if not wanted:
        return {}
    rows = (
        await session.execute(
            sa.select(ProfileModel, LocalityModel.name, LocalityModel.province)
            .outerjoin(LocalityModel, LocalityModel.id == ProfileModel.locality_id)
            .where(ProfileModel.account_id.in_(wanted))
            .execution_options(populate_existing=True)
        )
    ).all()
    present = [row[0].account_id for row in rows]
    if not present:
        return {}
    interests = await _ordered_ids(
        session,
        present,
        ProfileInterestModel.account_id,
        ProfileInterestModel.interest_id,
        ProfileInterestModel.position,
    )
    lifestyle = await _ordered_ids(
        session,
        present,
        ProfileLifestyleModel.account_id,
        ProfileLifestyleModel.lifestyle_id,
        ProfileLifestyleModel.position,
    )
    traits = await _ordered_ids(
        session,
        present,
        ProfileTraitModel.account_id,
        ProfileTraitModel.trait_id,
        ProfileTraitModel.position,
    )
    prompt_rows = await session.execute(
        sa.select(
            ProfilePromptModel.account_id, ProfilePromptModel.question_id, ProfilePromptModel.answer
        )
        .where(ProfilePromptModel.account_id.in_(present))
        .order_by(ProfilePromptModel.account_id, ProfilePromptModel.position)
    )
    prompts: dict[uuid.UUID, list[PromptAnswer]] = {}
    for account_id, question, answer in prompt_rows.all():
        prompts.setdefault(account_id, []).append(PromptAnswer(PromptId(question), answer))
    pref_rows = await session.execute(
        sa.select(SearchPreferencesModel).where(SearchPreferencesModel.account_id.in_(present))
    )
    prefs = {
        p.account_id: SearchPreferences(
            genders=[Gender(g) for g in p.genders],
            age_min=p.age_min,
            age_max=p.age_max,
            max_distance_km=p.max_distance_km,
            any_gender=p.any_gender,
            version=p.version,
        )
        for p in pref_rows.scalars().all()
    }
    photo_counts = await _photo_counts(session, present) if with_photo_counts else {}
    out: dict[uuid.UUID, Profile] = {}
    for row, locality_name, province in rows:
        account_id = row.account_id
        city = (
            Locality(row.locality_id, locality_name, province)
            if row.locality_id and locality_name is not None
            else None
        )
        out[account_id] = Profile(
            id=account_id,
            roles=Roles(cupid=row.is_cupid, seeking=row.is_seeking),
            basics=Basics(
                first_name=row.first_name,
                city=city,
                gender=Gender(row.gender) if row.gender else None,
            ),
            about=About(
                bio=row.bio,
                occupation=row.occupation,
                interests=[InterestId(i) for i in interests.get(account_id, [])],
                lifestyle=[LifestyleId(i) for i in lifestyle.get(account_id, [])],
                traits=[TraitId(i) for i in traits.get(account_id, [])],
            ),
            prompts=prompts.get(account_id, []),
            photo_count=photo_counts.get(account_id, 0),
            preferences=prefs.get(account_id),
            updated_at=row.updated_at,
            version=row.version,
        )
    return out


def _facts_of(profile: Profile, account: AccountFacts, today: date) -> CandidateFacts | None:
    """Pure: `CandidateFacts` when the person is VISIBLE (eligibility decided by profiles)."""
    profile.basics.birth_date = account.birth_date
    completeness = compute_completeness(profile, today)
    eligibility = compute_eligibility(profile, completeness, account_state(account), today)
    prefs = profile.preferences
    basics = profile.basics
    if (
        not eligibility.visible
        or prefs is None
        or basics.gender is None
        or basics.city is None
        or account.birth_date is None
    ):
        return None
    return CandidateFacts(
        account_id=profile.id,
        gender=basics.gender,
        birth_date=account.birth_date,
        any_gender=prefs.any_gender,
        accepted_genders=frozenset() if prefs.any_gender else frozenset(prefs.genders),
        age_min=prefs.age_min,
        age_max=prefs.age_max,
        max_distance_km=prefs.max_distance_km,
        locality_id=basics.city.id,
        interests=frozenset(profile.about.interests),
        lifestyle=frozenset(profile.about.lifestyle),
        traits=frozenset(profile.about.traits),
        profile_version=profile.version,
        preferences_version=prefs.version,
    )


async def candidate_facts_many(
    session: AsyncSession,
    ids: Collection[uuid.UUID],
    today: date,
    now: datetime | None = None,
) -> dict[uuid.UUID, CandidateFacts]:
    """Facts of the VISIBLE people among `ids`; the rest are absent (never relaxed).

    Always applied (fail-safe: without `now`, the current instant). A person under a
    `discover`, `contact` or suspension measure is NOT a candidate (Phase 8, ADR 0021 §3):
    the engine never indexes, pairs, assigns or recommends them (expiry read at query time)."""
    profiles = await load_profiles(session, ids)
    discoverable: set[uuid.UUID] | None = None
    if profiles:
        states = await safety_of_many(session, list(profiles), now or datetime.now(UTC))
        discoverable = {i for i, st in states.items() if st.allows(Capability.DISCOVER)}
    accounts = await account_facts_many(session, list(profiles))
    out: dict[uuid.UUID, CandidateFacts] = {}
    for account_id, profile in profiles.items():
        account = accounts.get(account_id)
        if account is None or (discoverable is not None and account_id not in discoverable):
            continue
        facts = _facts_of(profile, account, today)
        if facts is not None:
            out[account_id] = facts
    return out


async def candidate_facts(
    session: AsyncSession, account_id: uuid.UUID, today: date, now: datetime | None = None
) -> CandidateFacts | None:
    return (await candidate_facts_many(session, [account_id], today, now)).get(account_id)


async def seeking_account_ids(
    session: AsyncSession, after: uuid.UUID | None, limit: int
) -> list[uuid.UUID]:
    """Ids of accounts that ask to be a seeking person, ascending (pre-filter: the caller still
    asks `candidate_facts`, which decides). Used to seed/reconcile the index in batches."""
    stmt = (
        sa.select(ProfileModel.account_id)
        .where(ProfileModel.is_seeking, ProfileModel.gender.is_not(None))
        .order_by(ProfileModel.account_id)
        .limit(limit)
    )
    if after is not None:
        stmt = stmt.where(ProfileModel.account_id > after)
    return list((await session.scalars(stmt)).all())


async def locality_distances_km(
    session: AsyncSession, pairs: Sequence[tuple[str, str]]
) -> dict[tuple[str, str], float]:
    """Geodesic distance in km between municipality centres (the same `ST_Distance` the SQL
    search uses). Keys are the requested `(a, b)` pairs, in the order given."""
    unique = list(dict.fromkeys(pairs))
    if not unique:
        return {}
    rows = await session.execute(
        sa.text(
            "SELECT t.a, t.b, ST_Distance(la.location, lb.location) / 1000.0 AS km "
            "FROM unnest(CAST(:a AS text[]), CAST(:b AS text[])) AS t(a, b) "
            "JOIN localities la ON la.id = t.a JOIN localities lb ON lb.id = t.b"
        ),
        {"a": [p[0] for p in unique], "b": [p[1] for p in unique]},
    )
    return {(r.a, r.b): float(r.km) for r in rows.all()}


async def cupid_enabled(session: AsyncSession, account_id: uuid.UUID, today: date) -> bool:
    """Has the Cupid role and a Cupid-ready profile (first name + birth date)."""
    profile = (await load_profiles(session, [account_id], with_photo_counts=False)).get(account_id)
    if profile is None or not profile.roles.cupid:
        return False
    account = (await account_facts_many(session, [account_id])).get(account_id)
    if account is None or not account.active:
        return False
    profile.basics.birth_date = account.birth_date
    return compute_completeness(profile, today).cupid_ready


async def public_views_many(
    session: AsyncSession, ids: Collection[uuid.UUID], today: date
) -> dict[uuid.UUID, PublicProfile]:
    """Cupid projection (`to_cupid_view`, no photos) of many people; ineligible/unknown absent."""
    profiles = await load_profiles(session, ids, with_photo_counts=False)
    accounts = await account_facts_many(session, list(profiles))
    out: dict[uuid.UUID, PublicProfile] = {}
    for account_id, profile in profiles.items():
        account = accounts.get(account_id)
        if account is None or account.birth_date is None or not profile.basics.first_name:
            continue
        profile.basics.birth_date = account.birth_date
        out[account_id] = to_cupid_view(profile, today)
    return out
