"""The ONLY door through which `connections` (Phase 7) touches matchmaking state (contract 07 §3).

`connections` depends on `matchmaking.application`; `matchmaking` never imports `connections`.
Live revalidation of a pair uses exactly the same predicate as the delivery to Cupids
(`candidate_facts_many` → `compute_eligibility`, plus `check_pair` with the municipality distance):
roles, consent, visibility, completeness, account state and reciprocal preferences.
`recommendation_lock` (ADR 0019 §3) is written only here. None of these functions commits.
"""

import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.pairs import lock_pairs
from cupid_api.modules.matchmaking.domain.compatibility import check_pair
from cupid_api.modules.matchmaking.domain.model import CandidateFacts, Spark
from cupid_api.modules.matchmaking.domain.sparks import sparks_for
from cupid_api.modules.matchmaking.infrastructure.models import PairModel
from cupid_api.modules.profiles.application import matchmaking_facts as profiles_facts

__all__ = [
    "PairState",
    "PairVerdict",
    "lock_pair_rows",
    "pair_states",
    "set_recommendation_lock",
    "shared_sparks",
    "validate_members",
    "validate_pairs",
]


@dataclass(frozen=True, slots=True)
class PairState:
    id: uuid.UUID
    account_low: uuid.UUID
    account_high: uuid.UUID
    status: str
    evaluation_cycle: int
    recommendation_lock: str | None


@dataclass(frozen=True, slots=True)
class PairVerdict:
    """`ok` ⇒ both people are visible and reciprocally compatible right now."""

    ok: bool
    reason: str | None
    low: CandidateFacts | None = None
    high: CandidateFacts | None = None
    distance_km: float | None = None


async def pair_states(
    session: AsyncSession, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, PairState]:
    wanted = sorted(set(ids))
    if not wanted:
        return {}
    rows = await session.execute(
        sa.select(
            PairModel.id,
            PairModel.account_low,
            PairModel.account_high,
            PairModel.status,
            PairModel.evaluation_cycle,
            PairModel.recommendation_lock,
        ).where(PairModel.id.in_(wanted))
    )
    return {r.id: PairState(*r) for r in rows.all()}


async def validate_members(
    session: AsyncSession,
    members: Collection[tuple[uuid.UUID, uuid.UUID]],
    today: date,
    now: datetime | None = None,
) -> dict[tuple[uuid.UUID, uuid.UUID], PairVerdict]:
    """Live verdict for `(low, high)` people pairs, in a fixed number of queries (no N+1).
    A person without the `discover` capability is never visible (Phase 8; always applied)."""
    wanted = list(dict.fromkeys(members))
    if not wanted:
        return {}
    people = {m for pair in wanted for m in pair}
    facts = await profiles_facts.candidate_facts_many(session, people, today, now)
    distances = await profiles_facts.locality_distances_km(
        session,
        [
            (facts[low].locality_id, facts[high].locality_id)
            for low, high in wanted
            if low in facts and high in facts
        ],
    )
    out: dict[tuple[uuid.UUID, uuid.UUID], PairVerdict] = {}
    for low, high in wanted:
        a, b = facts.get(low), facts.get(high)
        if a is None or b is None:
            out[(low, high)] = PairVerdict(False, "not_visible")
            continue
        distance = distances.get((a.locality_id, b.locality_id))
        verdict = check_pair(a, b, distance, today)
        if not verdict.ok or distance is None:
            reason = verdict.reasons[0].value if verdict.reasons else "incompatible"
            out[(low, high)] = PairVerdict(False, reason)
            continue
        out[(low, high)] = PairVerdict(True, None, a, b, distance)
    return out


async def validate_pairs(
    session: AsyncSession,
    ids: Collection[uuid.UUID],
    today: date,
    now: datetime | None = None,
) -> dict[uuid.UUID, PairVerdict]:
    """Live verdict per matchmaking pair id: the pair must exist and be `active`, and its members
    visible and compatible. Unknown ids get `pair_missing`."""
    states = await pair_states(session, ids)
    live = {pid: st for pid, st in states.items() if st.status == "active"}
    verdicts = await validate_members(
        session, [(st.account_low, st.account_high) for st in live.values()], today, now
    )
    out: dict[uuid.UUID, PairVerdict] = {}
    for pid in set(ids):
        st = states.get(pid)
        if st is None:
            out[pid] = PairVerdict(False, "pair_missing")
        elif st.status != "active":
            out[pid] = PairVerdict(False, "pair_invalidated")
        else:
            out[pid] = verdicts[(st.account_low, st.account_high)]
    return out


def shared_sparks(ctx: MatchmakingContext, verdict: PairVerdict) -> list[Spark]:
    """«Chispas en común» of a valid verdict (real coincidences of both people only)."""
    if not verdict.ok or verdict.low is None or verdict.high is None:
        return []
    return sparks_for(
        verdict.low, verdict.high, verdict.distance_km, nearby_km=ctx.config.nearby_km
    )


async def lock_pair_rows(session: AsyncSession, ids: Collection[uuid.UUID]) -> None:
    """`FOR UPDATE` of pair rows (sorted). Callers already hold their opportunity row lock."""
    await lock_pairs(session, ids)


async def set_recommendation_lock(
    session: AsyncSession, locks: Mapping[uuid.UUID, str | None]
) -> None:
    """Set/clear `recommendation_lock` ('recommended' | 'matched' | 'declined' | None)."""
    if not locks:
        return
    await lock_pairs(session, locks.keys())
    for pair_id in sorted(locks):
        await session.execute(
            sa.update(PairModel)
            .where(PairModel.id == pair_id)
            .values(recommendation_lock=locks[pair_id])
        )
