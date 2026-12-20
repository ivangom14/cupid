"""Candidate-index maintenance and targeted invalidation (contract §3.2-§3.4).

`refresh_candidate` is the ONLY writer of `matchmaking_candidates` identity data. It runs inside
the producer's transaction (hub listener, identity lifecycle listener) or in the reconciler's own
short transaction, never commits and is idempotent. Who is visible is decided by
`profiles.application.matchmaking_facts` (which delegates to `compute_eligibility`).
"""

import logging
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.pairs import (
    OPEN_STATUSES,
    close_with_slots,
    invalidate_pairs,
    lock_candidates,
    lock_pairs,
    recount_active,
)
from cupid_api.modules.matchmaking.domain.compatibility import check_pair
from cupid_api.modules.matchmaking.domain.model import CandidateFacts
from cupid_api.modules.matchmaking.infrastructure.models import (
    AssignmentModel,
    CandidateModel,
    DevSyntheticAccountModel,
    ExposureModel,
    PairModel,
)
from cupid_api.modules.matchmaking.infrastructure.search import compatible_among, facts_of_row
from cupid_api.modules.profiles.application import matchmaking_facts as profiles_facts
from cupid_api.modules.profiles.infrastructure.models import LocalityModel
from cupid_api.modules.safety.application.policy import blocked_pairs
from cupid_api.modules.safety.domain.vocabulary import InteractionContext

logger = logging.getLogger("cupid_api.matchmaking")

_PAIRS_PER_PERSON_LIMIT = 400


class Refresh(StrEnum):
    ADDED = "added"
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    REMOVED = "removed"
    ABSENT = "absent"  # not visible and not indexed: nothing to do


@dataclass(frozen=True, slots=True)
class PairRef:
    id: uuid.UUID
    other: uuid.UUID
    status: str


async def _pairs_of(session: AsyncSession, account_id: uuid.UUID) -> list[PairRef]:
    rows = (
        await session.execute(
            sa.select(PairModel.id, PairModel.account_low, PairModel.account_high, PairModel.status)
            .where(
                sa.or_(PairModel.account_low == account_id, PairModel.account_high == account_id)
            )
            .order_by(PairModel.status, PairModel.id)
            .limit(_PAIRS_PER_PERSON_LIMIT)
        )
    ).all()
    return [
        PairRef(r.id, r.account_high if r.account_low == account_id else r.account_low, r.status)
        for r in rows
    ]


def _values_of(facts: CandidateFacts) -> dict[str, object]:
    return {
        "gender": facts.gender.value,
        "birth_date": facts.birth_date,
        "any_gender": facts.any_gender,
        "accepted_genders": sorted(g.value for g in facts.accepted_genders),
        "age_min": facts.age_min,
        "age_max": facts.age_max,
        "max_distance_km": facts.max_distance_km,
        "locality_id": facts.locality_id,
        "interests": sorted(i.value for i in facts.interests),
        "lifestyle": sorted(i.value for i in facts.lifestyle),
        "traits": sorted(i.value for i in facts.traits),
        "profile_version": facts.profile_version,
        "preferences_version": facts.preferences_version,
    }


def _differs(row: CandidateModel, values: dict[str, object]) -> bool:
    for key, value in values.items():
        stored = getattr(row, key)
        if key in ("interests", "lifestyle", "traits", "accepted_genders"):
            stored = sorted(stored)
        if stored != value:
            return True
    return False


async def _is_synthetic(session: AsyncSession, account_id: uuid.UUID) -> bool:
    found = await session.scalar(
        sa.select(DevSyntheticAccountModel.account_id).where(
            DevSyntheticAccountModel.account_id == account_id
        )
    )
    return found is not None


async def _lock_person_and_partners(
    session: AsyncSession, account_id: uuid.UUID
) -> tuple[dict[uuid.UUID, CandidateModel], list[PairRef]]:
    """Lock `{person} + partners` candidate rows in id order (re-reading until stable)."""
    pairs = await _pairs_of(session, account_id)
    locked: dict[uuid.UUID, CandidateModel] = {}
    for _ in range(3):
        ids = {account_id, *(p.other for p in pairs)}
        locked = await lock_candidates(session, ids)
        again = await _pairs_of(session, account_id)
        if {p.other for p in again} <= ids:
            return locked, again
        pairs = again
    return locked, pairs


async def refresh_candidate(
    session: AsyncSession, ctx: MatchmakingContext, account_id: uuid.UUID, now: datetime
) -> Refresh:
    """Bring the index row of `account_id` in line with the source of truth (and revalidate its
    pairs when something relevant changed)."""
    today = now.date()
    facts = await profiles_facts.candidate_facts(session, account_id, today, now)
    if facts is not None and ctx.exclude_synthetic and await _is_synthetic(session, account_id):
        facts = None
    locked, pairs = await _lock_person_and_partners(session, account_id)
    existing = locked.get(account_id)
    if facts is None:
        if existing is None:
            return Refresh.ABSENT
        await invalidate_pairs(
            session, {p.id: "not_visible" for p in pairs if p.status == "active"}, now
        )
        await session.execute(
            sa.delete(CandidateModel).where(CandidateModel.account_id == account_id)
        )
        await recount_active(session, [p.other for p in pairs])
        return Refresh.REMOVED
    values = _values_of(facts)
    location = (
        sa.select(LocalityModel.location)
        .where(LocalityModel.id == facts.locality_id)
        .scalar_subquery()
    )
    if existing is None:
        await session.execute(
            pg_insert(CandidateModel)
            .values(
                account_id=account_id,
                **values,
                location=location,
                joined_at=now,
                refreshed_at=now,
            )
            .on_conflict_do_nothing()
        )
        await session.flush()
        if pairs:  # a returning person: their old pairs may be valid again
            await revalidate_pairs(session, ctx, facts, now)
        return Refresh.ADDED
    changed = _differs(existing, values)
    update = sa.update(CandidateModel).where(CandidateModel.account_id == account_id)
    await session.execute(
        update.values(**values, location=location, refreshed_at=now)
        if changed
        else update.values(refreshed_at=now)
    )
    if changed:
        await session.flush()
        await revalidate_pairs(session, ctx, facts, now)
        return Refresh.UPDATED
    return Refresh.UNCHANGED


async def revalidate_pairs(
    session: AsyncSession, ctx: MatchmakingContext, facts: CandidateFacts, now: datetime
) -> tuple[int, int]:
    """Re-check ONLY the pairs of `facts.account_id` (O(pairs of the person)) with the same
    reciprocal predicate the search uses. Returns `(invalidated, reactivated)`.

    Incompatible active pairs -> invalidated (+ open assignments). Invalidated pairs that are
    compatible again -> reactivated in the same row (`revision + 1`). The caller already holds the
    candidate locks of the person and their partners (`_lock_person_and_partners`)."""
    today = now.date()
    me = facts.account_id
    pairs = await _pairs_of(session, me)
    if not pairs:
        return 0, 0
    partner_ids = [p.other for p in pairs]
    rows = await lock_candidates(session, [me, *partner_ids])
    compatible = await compatible_among(session, facts, partner_ids, today)
    incompatible = [p for p in pairs if p.status == "active" and p.other not in compatible]
    reasons: dict[uuid.UUID, str] = {}
    if incompatible:
        distances = await profiles_facts.locality_distances_km(
            session,
            [
                (facts.locality_id, rows[p.other].locality_id)
                for p in incompatible
                if p.other in rows
            ],
        )
        for pair in incompatible:
            partner = rows.get(pair.other)
            if partner is None:
                reasons[pair.id] = "partner_not_visible"
                continue
            result = check_pair(
                facts,
                facts_of_row(partner),
                distances.get((facts.locality_id, partner.locality_id)),
                today,
            )
            reasons[pair.id] = result.reasons[0].value if result.reasons else "incompatible"
    invalidated = await invalidate_pairs(session, reasons, now)
    cap = ctx.config.max_active_pairs_per_person
    reactivated = 0
    candidates = [p for p in pairs if p.id not in reasons and p.other in compatible]
    stay = [p for p in candidates if p.status == "active"]
    revive = [p for p in candidates if p.status == "invalidated"]
    if revive:
        # A pair closed by a block (or still in its cool-down) is NEVER revived (ADR 0021 §6.5).
        barred = await blocked_pairs(
            session,
            [(me, p.other) for p in revive],
            now,
            context=InteractionContext.PAIR_GENERATION,
        )
        revive = [p for p in revive if frozenset((me, p.other)) not in barred]
    me_row = rows.get(me)
    active_now = (
        int(
            await session.scalar(
                sa.select(sa.func.count())
                .select_from(PairModel)
                .where(
                    PairModel.status == "active",
                    sa.or_(PairModel.account_low == me, PairModel.account_high == me),
                )
            )
            or 0
        )
        if me_row is not None
        else cap
    )
    touched = {p.other for p in stay}
    locked_pairs = {p.id: p for p in await lock_pairs(session, [p.id for p in stay + revive])}
    for ref in revive:
        partner = rows[ref.other]
        if active_now >= cap or partner.active_pair_count >= cap:
            continue
        revived = locked_pairs[ref.id]
        revived.status = "active"
        revived.invalid_reason = None
        revived.invalidated_at = None
        revived.revision = revived.revision + 1
        active_now += 1
        reactivated += 1
        touched.add(ref.other)
    for ref in stay + revive:
        stored = locked_pairs[ref.id]
        if stored.status != "active":
            continue
        low, high = (me, ref.other) if stored.account_low == me else (ref.other, me)
        low_row, high_row = rows[low], rows[high]
        stored.low_profile_version = low_row.profile_version
        stored.high_profile_version = high_row.profile_version
        stored.low_preferences_version = low_row.preferences_version
        stored.high_preferences_version = high_row.preferences_version
        stored.last_validated_at = now
        stored.updated_at = now
    await session.flush()
    await recount_active(session, [me, *touched])
    return invalidated, reactivated


async def withdraw_if_not_cupid(
    session: AsyncSession, ctx: MatchmakingContext, account_id: uuid.UUID, now: datetime
) -> int:
    """A Cupid who lost the role (or whose profile stopped being Cupid-ready, or whose account is
    no longer active) keeps no open assignments: they become `withdrawn` (plazas returned)."""
    has_open = await session.scalar(
        sa.select(AssignmentModel.id)
        .where(
            AssignmentModel.cupid_account_id == account_id,
            AssignmentModel.status.in_(OPEN_STATUSES),
        )
        .limit(1)
    )
    if has_open is None:
        return 0
    if await profiles_facts.cupid_enabled(session, account_id, now.date()):
        return 0
    return await close_with_slots(
        session,
        now=now,
        status="withdrawn",
        reason="cupid_role_lost",
        period_days=ctx.config.exposure_period_days,
        cupid_id=account_id,
    )


async def refresh_many(
    session: AsyncSession, ctx: MatchmakingContext, ids: Collection[uuid.UUID], now: datetime
) -> dict[Refresh, int]:
    out: dict[Refresh, int] = {}
    for account_id in sorted(set(ids)):
        outcome = await refresh_candidate(session, ctx, account_id, now)
        out[outcome] = out.get(outcome, 0) + 1
    return out


# ------------------------------------------------------------------------------ listeners
class MatchmakingChangeListener:
    """Hub listener (profiles/photos changes): runs in the producer's transaction."""

    def __init__(self, ctx: MatchmakingContext) -> None:
        self._ctx = ctx

    async def __call__(self, session: AsyncSession, account_id: uuid.UUID, reason: str) -> None:
        now = self._ctx.now()
        await refresh_candidate(session, self._ctx, account_id, now)
        await withdraw_if_not_cupid(session, self._ctx, account_id, now)


class MatchmakingLifecycle:
    """Identity lifecycle listener: account deletion and sensitive-data consent changes."""

    def __init__(self, ctx: MatchmakingContext) -> None:
        self._ctx = ctx

    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        # Profiles' listener (registered earlier) already erased the profile: not visible any more.
        await refresh_candidate(session, self._ctx, account_id, now)
        await close_with_slots(
            session,
            now=now,
            status="withdrawn",
            reason="account_deleted",
            period_days=self._ctx.config.exposure_period_days,
            cupid_id=account_id,
        )
        # The account row stays as a tombstone (no FK cascade): leave NO matchmaking row that
        # links its id to anybody (pairs with their scores, assignments, exposure, synthetic mark).
        await self._erase(session, account_id)

    @staticmethod
    async def _erase(session: AsyncSession, account_id: uuid.UUID) -> None:
        involved = sa.or_(PairModel.account_low == account_id, PairModel.account_high == account_id)
        rows = (
            await session.execute(
                sa.select(PairModel.id, PairModel.account_low, PairModel.account_high).where(
                    involved
                )
            )
        ).all()
        partners = {m for r in rows for m in (r.account_low, r.account_high)} - {account_id}
        # Lock order of the module: candidate rows (sorted), then pair rows (sorted).
        await lock_candidates(session, partners)
        await lock_pairs(session, [r.id for r in rows])
        await session.execute(
            sa.delete(AssignmentModel).where(AssignmentModel.cupid_account_id == account_id)
        )
        await session.execute(sa.delete(PairModel).where(PairModel.id.in_([r.id for r in rows])))
        await recount_active(session, partners)
        await session.execute(
            sa.delete(ExposureModel).where(ExposureModel.account_id == account_id)
        )
        await session.execute(
            sa.delete(DevSyntheticAccountModel).where(
                DevSyntheticAccountModel.account_id == account_id
            )
        )

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        if kind != ConsentKind.SENSITIVE_PROFILE_DATA:
            return
        await refresh_candidate(session, self._ctx, account_id, now)

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        return False
