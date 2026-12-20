"""Bounded SQL search over the candidate index (contract §5.1).

`reciprocal_predicate` is the SINGLE builder of the reciprocal compatibility filter: the search
for a seed's partners and the invalidation/revalidation of its existing pairs use it, and the
equivalence test pins it to the pure domain `check_pair` (same `birth_date_window`, same
inclusive distance limit measured with the same `ST_Distance`). Window dates are computed in
Python and passed as parameters: `now()` never appears in these queries.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, cast

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from cupid_api.modules.matchmaking.domain.compatibility import age_on, birth_date_window
from cupid_api.modules.matchmaking.domain.model import CandidateFacts
from cupid_api.modules.matchmaking.infrastructure.models import CandidateModel, PairModel
from cupid_api.modules.profiles.domain.catalog import Gender, InterestId, LifestyleId, TraitId
from cupid_api.modules.profiles.infrastructure.models import LocalityModel
from cupid_api.modules.safety.application.policy import not_blocked, restricted_accounts
from cupid_api.modules.safety.domain.vocabulary import Capability, InteractionContext


def facts_of_row(row: CandidateModel) -> CandidateFacts:
    return CandidateFacts(
        account_id=row.account_id,
        gender=Gender(row.gender),
        birth_date=row.birth_date,
        any_gender=row.any_gender,
        accepted_genders=frozenset(Gender(g) for g in row.accepted_genders),
        age_min=row.age_min,
        age_max=row.age_max,
        max_distance_km=row.max_distance_km,
        locality_id=row.locality_id,
        interests=frozenset(InterestId(i) for i in row.interests),
        lifestyle=frozenset(LifestyleId(i) for i in row.lifestyle),
        traits=frozenset(TraitId(i) for i in row.traits),
        profile_version=row.profile_version,
        preferences_version=row.preferences_version,
    )


def _seed_location(seed: CandidateFacts) -> Any:
    return (
        sa.select(LocalityModel.location)
        .where(LocalityModel.id == seed.locality_id)
        .scalar_subquery()
    )


def reciprocal_predicate(seed: CandidateFacts, c: Any, today: date) -> sa.ColumnElement[bool]:
    """Rows `c` (a `CandidateModel` or an alias) mutually compatible with `seed`:
    gender and age accepted in BOTH directions, distance within the smaller limit (inclusive),
    and not the seed itself. Every condition is a hard limit; nothing is ever relaxed."""
    after, on_or_before = birth_date_window(seed.age_min, seed.age_max, today)
    seed_age = age_on(seed.birth_date, today)
    parts: list[sa.ColumnElement[bool]] = [c.account_id != seed.account_id]
    # The seed accepts c's gender (`any_gender` is explicit; an empty list accepts nobody).
    if not seed.any_gender:
        accepted = sorted(g.value for g in seed.accepted_genders)
        parts.append(c.gender.in_(accepted) if accepted else sa.false())
    # c accepts the seed's gender.
    parts.append(sa.or_(c.any_gender, c.accepted_genders.contains([seed.gender.value])))
    # The seed accepts c's age, and c accepts the seed's age.
    parts.append(c.birth_date > after)
    parts.append(c.birth_date <= on_or_before)
    parts.append(c.age_min <= seed_age)
    parts.append(c.age_max >= seed_age)
    # Distance: coarse indexable radius (+1 m slack) and the exact inclusive limit of both.
    location = _seed_location(seed)
    parts.append(
        sa.func.ST_DWithin(c.location, location, sa.cast(seed.max_distance_km * 1000 + 1, sa.Float))
    )
    parts.append(
        sa.func.ST_Distance(c.location, location) / 1000.0
        <= sa.func.least(seed.max_distance_km, c.max_distance_km)
    )
    return sa.and_(*parts)


def pair_exists(seed_id: uuid.UUID, c: Any) -> sa.ColumnElement[bool]:
    return sa.exists().where(
        PairModel.account_low == sa.func.least(c.account_id, seed_id),
        PairModel.account_high == sa.func.greatest(c.account_id, seed_id),
    )


@dataclass(frozen=True, slots=True)
class FoundPartner:
    row: CandidateModel
    distance_km: float


def search_statement(
    seed: CandidateFacts,
    today: date,
    *,
    cursor: uuid.UUID | None,
    budget: int,
    max_active_pairs: int,
    now: datetime | None = None,
) -> sa.Select[Any]:
    """The bounded search query (also used by the performance measurements: `EXPLAIN`).

    With `now` (production) the safety policy is part of the SQL (Phase 8): nobody blocked by or
    blocking the seed (lifted blocks count during their cool-down) and nobody without `discover`
    is ever returned, even if the index row were stale."""
    c = CandidateModel
    location = _seed_location(seed)
    distance = (sa.func.ST_Distance(c.location, location) / 1000.0).label("distance_km")
    stmt = (
        sa.select(c, distance)
        .options(defer(c.location))
        .where(
            reciprocal_predicate(seed, c, today),
            c.active_pair_count < max_active_pairs,
            ~pair_exists(seed.account_id, c),
        )
        .order_by(c.account_id)
        .limit(budget)
    )
    if cursor is not None:
        stmt = stmt.where(c.account_id > cursor)
    if now is not None:
        stmt = stmt.where(
            not_blocked(
                cast("sa.ColumnElement[uuid.UUID]", c.account_id),
                sa.literal(seed.account_id, sa.Uuid),
                now,
                context=InteractionContext.PAIR_GENERATION,
            ),
            c.account_id.notin_(restricted_accounts(Capability.DISCOVER, now)),
        )
    return cast("sa.Select[Any]", stmt)


async def search_partners(
    session: AsyncSession,
    seed: CandidateFacts,
    today: date,
    *,
    cursor: uuid.UUID | None,
    budget: int,
    max_active_pairs: int,
    now: datetime | None = None,
) -> list[FoundPartner]:
    """At most `budget` mutually compatible people without a pair with the seed, in `account_id`
    order after `cursor` (one indexed query; never all-against-all)."""
    stmt = search_statement(
        seed, today, cursor=cursor, budget=budget, max_active_pairs=max_active_pairs, now=now
    )
    rows = (await session.execute(stmt)).all()
    return [FoundPartner(r[0], float(r[1])) for r in rows]


async def compatible_among(
    session: AsyncSession, seed: CandidateFacts, ids: Sequence[uuid.UUID], today: date
) -> set[uuid.UUID]:
    """Which of `ids` are (still) in the index AND mutually compatible with `seed`."""
    if not ids:
        return set()
    c = CandidateModel
    stmt = sa.select(c.account_id).where(
        c.account_id.in_(list(ids)), reciprocal_predicate(seed, c, today)
    )
    return set((await session.scalars(stmt)).all())
