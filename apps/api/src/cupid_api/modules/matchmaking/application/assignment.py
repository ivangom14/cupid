"""Assignment of pairs to Cupids (contract §5.2).

Everything for one Cupid runs under `pg_advisory_xact_lock(50002, hashtext(cupid))`: the open
assignments, the expiry and the top-up of that Cupid are serialised. Caps (per pair, per person
and period) are enforced by conditional `UPDATE ... WHERE counter < cap RETURNING`, so they hold
under concurrent Cupids. Every pair is REVALIDATED LIVE (visibility, consent, active account,
reciprocal compatibility with the same domain `check_pair`) before it is handed out or shown;
a pair that fails is invalidated and skipped. Expected failures are raised AFTER committing the
state changes they caused.
"""

import hashlib
import logging
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import cast

import sqlalchemy as sa
from psycopg import errors as pg_errors
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.matchmaking.application import errors as err
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.generation import run_generation
from cupid_api.modules.matchmaking.application.pairs import (
    OPEN_STATUSES,
    adjust_exposure,
    close_with_slots,
    invalidate_pairs,
    lock_pairs,
)
from cupid_api.modules.matchmaking.application.safety_locks import lock_assignment_scope
from cupid_api.modules.matchmaking.application.sync import withdraw_if_not_cupid
from cupid_api.modules.matchmaking.domain.compatibility import check_pair
from cupid_api.modules.matchmaking.domain.config import EngineConfig
from cupid_api.modules.matchmaking.domain.exposure import exposure_ok, period_start
from cupid_api.modules.matchmaking.domain.model import CandidateFacts, PairCandidate
from cupid_api.modules.matchmaking.domain.selection import rank_for_cupid
from cupid_api.modules.matchmaking.infrastructure.models import (
    AssignmentModel,
    CandidateModel,
    ExposureModel,
    PairModel,
)
from cupid_api.modules.profiles.application import matchmaking_facts as profiles_facts
from cupid_api.modules.safety.application import locks as safety_locks
from cupid_api.modules.safety.application.policy import (
    authorize_cupid_members,
    blocked_pairs,
    blocked_with_select,
    has_capability,
    restricted_accounts,
    same_cohort,
)
from cupid_api.modules.safety.domain.errors import capability_restricted
from cupid_api.modules.safety.domain.vocabulary import Capability, InteractionContext

logger = logging.getLogger("cupid_api.matchmaking")

CUPID_LOCK_NAMESPACE = 50_002
_RETRIES = 3


@dataclass
class OpenAssignment:
    """An open assignment that passed the live revalidation, ready to be presented."""

    assignment: AssignmentModel
    pair: PairModel
    first_id: uuid.UUID
    second_id: uuid.UUID
    first: CandidateFacts
    second: CandidateFacts
    distance_km: float


AuthorizedAssignment = OpenAssignment


@dataclass
class TopUp:
    items: list[OpenAssignment]
    exhausted: bool


@dataclass
class _Validation:
    valid: list[OpenAssignment] = field(default_factory=list)
    dead_assignments: list[uuid.UUID] = field(default_factory=list)
    bad_pairs: dict[uuid.UUID, str] = field(default_factory=dict)


def slot_order(
    assignment_id: uuid.UUID, low: uuid.UUID, high: uuid.UUID
) -> tuple[uuid.UUID, uuid.UUID]:
    """Which member is shown first: a stable pseudo-random choice per assignment (so the
    canonical id order never leaks, and nobody is always first)."""

    def rank(member: uuid.UUID) -> bytes:
        return hashlib.sha256(f"{assignment_id}|{member}".encode()).digest()

    return (low, high) if rank(low) <= rank(high) else (high, low)


async def _lock_cupid(session: AsyncSession, cupid_id: uuid.UUID) -> None:
    # Safety lock first (shared: a restriction or block of this account serialises with us).
    await safety_locks.lock_accounts(session, [cupid_id])
    await session.execute(
        sa.text("SELECT pg_advisory_xact_lock(:ns, hashtext(:c))"),
        {"ns": CUPID_LOCK_NAMESPACE, "c": str(cupid_id)},
    )


async def _open_rows(session: AsyncSession, cupid_id: uuid.UUID) -> list[AssignmentModel]:
    rows = await session.scalars(
        sa.select(AssignmentModel)
        .where(
            AssignmentModel.cupid_account_id == cupid_id,
            AssignmentModel.status.in_(OPEN_STATUSES),
        )
        .order_by(AssignmentModel.assigned_at, AssignmentModel.id)
        .execution_options(populate_existing=True)
    )
    return list(rows.all())


async def expire_assignments(
    session: AsyncSession,
    ctx: MatchmakingContext,
    now: datetime,
    *,
    cupid_id: uuid.UUID | None = None,
    limit: int | None = None,
) -> int:
    """Open assignments past `expires_at` -> `expired`; the never-viewed ones free their plaza."""
    return await close_with_slots(
        session,
        now=now,
        status="expired",
        reason="ttl",
        period_days=ctx.config.exposure_period_days,
        cupid_id=cupid_id,
        only_expired=True,
        limit=limit,
    )


async def _validate(
    session: AsyncSession,
    ctx: MatchmakingContext,
    cupid_id: uuid.UUID,
    rows: list[AssignmentModel],
    now: datetime,
) -> _Validation:
    """Live revalidation of open assignments in a fixed number of queries (no N+1)."""
    result = _Validation()
    if not rows:
        return result
    today = now.date()
    pairs = {
        p.id: p
        for p in (
            await session.scalars(
                sa.select(PairModel)
                .where(PairModel.id.in_([r.pair_id for r in rows]))
                .execution_options(populate_existing=True)
            )
        ).all()
    }
    members = {m for p in pairs.values() for m in (p.account_low, p.account_high)}
    facts = await profiles_facts.candidate_facts_many(session, members, today, now)
    # Safety (Phase 8): the Cupid must be allowed to evaluate and to see each member (no block
    # either way, member discoverable) and the two members must not be blocked from each other.
    allowed = await authorize_cupid_members(session, cupid_id, members, now)
    pair_blocks = await blocked_pairs(
        session,
        [(p.account_low, p.account_high) for p in pairs.values()],
        now,
        context=InteractionContext.PAIR_GENERATION,
    )
    wanted = [
        (facts[p.account_low].locality_id, facts[p.account_high].locality_id)
        for p in pairs.values()
        if p.account_low in facts and p.account_high in facts
    ]
    distances = await profiles_facts.locality_distances_km(session, wanted)
    for row in rows:
        pair = pairs.get(row.pair_id)
        if (
            pair is None
            or pair.status != "active"
            or pair.revision != row.pair_revision
            or pair.evaluation_cycle != row.evaluation_cycle  # an earlier cycle (ADR 0018)
        ):
            result.dead_assignments.append(row.id)
            continue
        if cupid_id in (pair.account_low, pair.account_high):
            result.dead_assignments.append(row.id)
            continue
        if frozenset((pair.account_low, pair.account_high)) in pair_blocks:
            result.bad_pairs[pair.id] = "blocked"
            continue
        low, high = facts.get(pair.account_low), facts.get(pair.account_high)
        if low is None or high is None:
            result.bad_pairs[pair.id] = "not_visible"
            continue
        distance = distances.get((low.locality_id, high.locality_id))
        verdict = check_pair(low, high, distance, today)
        if not verdict.ok or distance is None:
            reason = verdict.reasons[0].value if verdict.reasons else "incompatible"
            result.bad_pairs[pair.id] = reason
            continue
        if not (allowed.get(pair.account_low) and allowed.get(pair.account_high)):
            result.dead_assignments.append(row.id)  # this Cupid only; the pair stays for others
            continue
        first_id, second_id = slot_order(row.id, pair.account_low, pair.account_high)
        result.valid.append(
            OpenAssignment(
                row, pair, first_id, second_id, facts[first_id], facts[second_id], distance
            )
        )
    return result


async def _apply_invalid(session: AsyncSession, v: _Validation, now: datetime) -> None:
    await invalidate_pairs(session, v.bad_pairs, now)
    if v.dead_assignments:
        await session.execute(
            sa.update(AssignmentModel)
            .where(
                AssignmentModel.id.in_(sorted(v.dead_assignments)),
                AssignmentModel.status.in_(OPEN_STATUSES),
            )
            .values(status="invalidated", closed_at=now, close_reason="pair_unavailable")
        )


async def _require_cupid(
    session: AsyncSession, ctx: MatchmakingContext, cupid_id: uuid.UUID, now: datetime
) -> None:
    if not await profiles_facts.cupid_enabled(session, cupid_id, now.date()):
        await withdraw_if_not_cupid(session, ctx, cupid_id, now)
        await session.commit()
        raise err.cupid_role_required()
    # Phase 8: a Cupid under an `evaluate` restriction (or suspended) gets no assignments.
    if not await has_capability(session, cupid_id, Capability.EVALUATE, now):
        await session.rollback()
        raise capability_restricted()


# ------------------------------------------------------------------------------ list / get
async def list_open(
    session: AsyncSession, ctx: MatchmakingContext, cupid_id: uuid.UUID, now: datetime
) -> list[OpenAssignment]:
    """The Cupid's open assignments (expired ones are closed first; invalid ones are dropped)."""
    await _lock_cupid(session, cupid_id)
    await _require_cupid(session, ctx, cupid_id, now)
    await expire_assignments(session, ctx, now, cupid_id=cupid_id)
    validation = await _validate(session, ctx, cupid_id, await _open_rows(session, cupid_id), now)
    await _apply_invalid(session, validation, now)
    _mark_delivered(validation.valid, now)
    await session.commit()
    return validation.valid


def _mark_delivered(items: list[OpenAssignment], now: datetime) -> None:
    for item in items:
        if item.assignment.delivered_at is None:
            item.assignment.delivered_at = now


async def authorize_assignment(
    session: AsyncSession,
    ctx: MatchmakingContext,
    cupid_id: uuid.UUID,
    assignment_id: uuid.UUID,
    now: datetime,
) -> AuthorizedAssignment:
    """Revalidate ONE open assignment of `cupid_id` and return it (Phase 6 votes go through here).

    404 `assignment_not_found` for unknown or someone else's; 410 `assignment_expired`; 410
    `assignment_unavailable` (the pair is no longer authorised: it is invalidated); 403 when the
    Cupid role is gone, 403 `capability_restricted` under an `evaluate` restriction. State changes
    caused by a failure are committed before raising. The shared safety locks (Cupid, both members
    and their pairings) are taken FIRST: a concurrent block either commits before this runs (and
    is seen) or after this transaction (and closes the assignment)."""
    await lock_assignment_scope(session, cupid_id, assignment_id)
    await _lock_cupid(session, cupid_id)
    row = await session.scalar(
        sa.select(AssignmentModel)
        .where(AssignmentModel.id == assignment_id, AssignmentModel.cupid_account_id == cupid_id)
        .execution_options(populate_existing=True)
    )
    if row is None:
        await session.rollback()
        raise err.not_found()
    if row.status not in OPEN_STATUSES:
        closed = row.status
        await session.rollback()
        if closed == "expired":
            raise err.expired()
        if closed in ("invalidated", "withdrawn"):
            raise err.unavailable()
        raise err.not_found()
    if row.expires_at <= now:
        await expire_assignments(session, ctx, now, cupid_id=cupid_id)
        await session.commit()
        raise err.expired()
    await _require_cupid(session, ctx, cupid_id, now)
    validation = await _validate(session, ctx, cupid_id, [row], now)
    if not validation.valid:
        await _apply_invalid(session, validation, now)
        await session.commit()
        raise err.unavailable()
    return validation.valid[0]


async def get_assignment(
    session: AsyncSession,
    ctx: MatchmakingContext,
    cupid_id: uuid.UUID,
    assignment_id: uuid.UUID,
    now: datetime,
) -> OpenAssignment:
    item = await authorize_assignment(session, ctx, cupid_id, assignment_id, now)
    _mark_delivered([item], now)
    await session.commit()
    return item


async def confirm_view(
    session: AsyncSession,
    ctx: MatchmakingContext,
    cupid_id: uuid.UUID,
    assignment_id: uuid.UUID,
    now: datetime,
) -> OpenAssignment:
    """The pair was really shown. Idempotent: counted once in the pair and in the exposure."""
    item = await authorize_assignment(session, ctx, cupid_id, assignment_id, now)
    row = item.assignment
    _mark_delivered([item], now)
    if row.status == "assigned":
        # Lock order: exposure rows, then the pair, then the assignment (see `pairs.py`).
        await adjust_exposure(
            session,
            [item.pair.account_low, item.pair.account_high],
            period_start(now, ctx.config.exposure_period_days),
            now,
            viewed=1,
        )
        await session.execute(
            sa.update(PairModel)
            .where(PairModel.id == item.pair.id)
            .values(viewed_count=PairModel.viewed_count + 1)
        )
        row.status = "viewed"
        row.viewed_at = now
        await session.refresh(item.pair)
    await session.commit()
    return item


# ------------------------------------------------------------------------------ top-up
async def top_up(
    sessionmaker: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    ctx: MatchmakingContext,
    cupid_id: uuid.UUID,
    want: int,
    now: datetime,
) -> TopUp:
    """Bring the Cupid's open assignments up to `min(want, max_open_per_cupid)`.

    Idempotent (repeating never exceeds the cap). When no pair can be found, a bounded on-demand
    generation runs (it never waits for another generator) and the selection is retried once."""
    target = max(1, min(want, ctx.config.max_open_per_cupid))
    result = await _fill_with_retry(session, ctx, cupid_id, target, now)
    if len(result) < target and ctx.config.on_demand_seeds > 0:
        report = await run_generation(
            sessionmaker, ctx, now, max_seeds=ctx.config.on_demand_seeds, reconcile=False
        )
        if report.pairs_created + report.pairs_reactivated > 0:
            result = await _fill_with_retry(session, ctx, cupid_id, target, now)
    return TopUp(result, exhausted=len(result) < target)


async def _fill_with_retry(
    session: AsyncSession,
    ctx: MatchmakingContext,
    cupid_id: uuid.UUID,
    target: int,
    now: datetime,
) -> list[OpenAssignment]:
    for attempt in range(_RETRIES):
        try:
            return await _fill(session, ctx, cupid_id, target, now)
        except DBAPIError as exc:
            await session.rollback()
            retryable = isinstance(
                exc.orig, pg_errors.DeadlockDetected | pg_errors.SerializationFailure
            )
            if not retryable or attempt == _RETRIES - 1:
                raise
    raise AssertionError  # pragma: no cover


async def _fill(
    session: AsyncSession,
    ctx: MatchmakingContext,
    cupid_id: uuid.UUID,
    target: int,
    now: datetime,
) -> list[OpenAssignment]:
    await _lock_cupid(session, cupid_id)
    await _require_cupid(session, ctx, cupid_id, now)
    await expire_assignments(session, ctx, now, cupid_id=cupid_id)
    validation = await _validate(session, ctx, cupid_id, await _open_rows(session, cupid_id), now)
    await _apply_invalid(session, validation, now)
    items = list(validation.valid)
    need = target - len(items)
    if need > 0:
        items.extend(await _assign_new(session, ctx, cupid_id, need, items, now))
    # Same order as `_open_rows` (assigned_at, id): repeating the call or a GET returns the open
    # assignments in the same order, so the pair on screen does not change after a reload.
    items.sort(key=lambda it: (it.assignment.assigned_at, it.assignment.id))
    _mark_delivered(items, now)
    await session.commit()
    return items


def _exposure_cap_ok(ctx: MatchmakingContext, counts: dict[uuid.UUID, int], who: uuid.UUID) -> bool:
    return exposure_ok(counts.get(who, 0), ctx.config)


async def _assign_new(
    session: AsyncSession,
    ctx: MatchmakingContext,
    cupid_id: uuid.UUID,
    need: int,
    current: list[OpenAssignment],
    now: datetime,
) -> list[OpenAssignment]:
    config = ctx.config
    today = now.date()
    window = await _selection_window(session, config, cupid_id, now)
    if not window:
        return []
    members = sorted({m for p in window for m in (p.account_low, p.account_high)})
    start = period_start(now, config.exposure_period_days)
    exposures = {
        r[0]: int(r[1])
        for r in (
            await session.execute(
                sa.select(ExposureModel.account_id, ExposureModel.assigned).where(
                    ExposureModel.account_id.in_(members), ExposureModel.period_start == start
                )
            )
        ).all()
    }
    horizon = now - timedelta(days=config.new_profile_days)
    joined = {
        r[0]: r[1]
        for r in (
            await session.execute(
                sa.select(CandidateModel.account_id, CandidateModel.joined_at).where(
                    CandidateModel.account_id.in_(members)
                )
            )
        ).all()
    }
    candidates = [
        PairCandidate(
            pair_id=p.id,
            account_low=p.account_low,
            account_high=p.account_high,
            score=p.score,
            assigned_count=p.assigned_count,
            evaluation_priority=p.evaluation_priority,
            member_exposures=(exposures.get(p.account_low, 0), exposures.get(p.account_high, 0)),
            member_is_new=(
                joined.get(p.account_low, now) >= horizon,
                joined.get(p.account_high, now) >= horizon,
            ),
        )
        for p in window
    ]
    by_id = {p.id: p for p in window}
    ranked = rank_for_cupid(candidates, config, cupid_id, f"{config.version}|{start}")
    used: set[uuid.UUID] = {
        m for item in current for m in (item.pair.account_low, item.pair.account_high)
    }
    chosen: list[tuple[PairModel, CandidateFacts, CandidateFacts, float]] = []
    bad: dict[uuid.UUID, str] = {}
    position = 0
    while len(chosen) < need and position < len(ranked):
        chunk = ranked[position : position + max(need * 3, 6)]
        position += len(chunk)
        usable = [
            c
            for c in chunk
            if not ({c.account_low, c.account_high} & used)
            and _exposure_cap_ok(ctx, exposures, c.account_low)
            and _exposure_cap_ok(ctx, exposures, c.account_high)
        ]
        chunk_members = {m for c in usable for m in (c.account_low, c.account_high)}
        facts = await profiles_facts.candidate_facts_many(session, chunk_members, today, now)
        allowed = await authorize_cupid_members(session, cupid_id, chunk_members, now)
        distances = await profiles_facts.locality_distances_km(
            session,
            [
                (facts[c.account_low].locality_id, facts[c.account_high].locality_id)
                for c in usable
                if c.account_low in facts and c.account_high in facts
            ],
        )
        for c in usable:
            if len(chosen) >= need:
                break
            if {c.account_low, c.account_high} & used:
                continue
            if not (allowed.get(c.account_low) and allowed.get(c.account_high)):
                continue  # not for THIS Cupid (block / restriction); the pair stays for others
            low, high = facts.get(c.account_low), facts.get(c.account_high)
            if low is None or high is None:
                bad[c.pair_id] = "not_visible"
                continue
            distance = distances.get((low.locality_id, high.locality_id))
            verdict = check_pair(low, high, distance, today)
            if not verdict.ok or distance is None:
                bad[c.pair_id] = verdict.reasons[0].value if verdict.reasons else "incompatible"
                continue
            chosen.append((by_id[c.pair_id], low, high, distance))
            used |= {c.account_low, c.account_high}
            exposures[c.account_low] = exposures.get(c.account_low, 0) + 1
            exposures[c.account_high] = exposures.get(c.account_high, 0) + 1
    if bad:
        await invalidate_pairs(session, bad, now)
    created: list[OpenAssignment] = []
    if chosen:
        # Shared safety locks, then a last look: a block committed since the selection is seen.
        chosen_members = {m for c in chosen for m in (c[0].account_low, c[0].account_high)}
        await safety_locks.lock_scope(
            session,
            accounts=[cupid_id, *chosen_members],
            pairs=[(cupid_id, m) for m in chosen_members],
        )
        final = await authorize_cupid_members(session, cupid_id, chosen_members, now)
        chosen = [c for c in chosen if final.get(c[0].account_low) and final.get(c[0].account_high)]
    await _prelock(session, [c[0] for c in chosen], start, now)
    for pair, low, high, distance in sorted(chosen, key=lambda t: t[0].id):
        item = await _persist_assignment(
            session, ctx, cupid_id, pair, low, high, distance, now, start
        )
        if item is not None:
            created.append(item)
    return created


def _selection_filter(
    config: EngineConfig, cupid_id: uuid.UUID, now: datetime
) -> list[sa.ColumnElement[bool]]:
    """Active pairs that still ask for evaluations and that this Cupid has not evaluated, nor seen,
    in the pair's CURRENT cycle (an old cycle's assignment does not exclude)."""
    reopenable = sa.and_(
        AssignmentModel.status.in_(("expired", "invalidated")),
        AssignmentModel.viewed_at.is_(None),
    )
    return [
        PairModel.status == "active",
        PairModel.evaluation_open.is_(True),
        PairModel.recommendation_lock.is_(None),  # Phase 7: recommended/matched/declined pairs
        PairModel.account_low != cupid_id,
        PairModel.account_high != cupid_id,
        # Phase 8: nobody the Cupid blocked or who blocked the Cupid, nobody without `discover`.
        PairModel.account_low.notin_(blocked_with_select(cupid_id)),
        PairModel.account_high.notin_(blocked_with_select(cupid_id)),
        PairModel.account_low.notin_(restricted_accounts(Capability.DISCOVER, now)),
        PairModel.account_high.notin_(restricted_accounts(Capability.DISCOVER, now)),
        # Phase 14 (ADR 0032): only pairs of the Cupid's own cohort (controlled test / real).
        same_cohort(cast("sa.ColumnElement[uuid.UUID]", PairModel.account_low), cupid_id),
        same_cohort(cast("sa.ColumnElement[uuid.UUID]", PairModel.account_high), cupid_id),
        PairModel.assigned_count < config.max_assignments_per_pair,
        ~sa.exists().where(
            AssignmentModel.pair_id == PairModel.id,
            AssignmentModel.cupid_account_id == cupid_id,
            AssignmentModel.evaluation_cycle == PairModel.evaluation_cycle,
            ~reopenable,
        ),
    ]


async def _selection_window(
    session: AsyncSession, config: EngineConfig, cupid_id: uuid.UUID, now: datetime
) -> list[PairModel]:
    """The candidate window: the least-assigned pairs (as in Phase 5) PLUS, up to half a window,
    the pairs with evaluations in progress (priority > 0), which a flood of fresh pairs would
    otherwise keep out of it. `rank_for_cupid` decides the final order."""
    base = _selection_filter(config, cupid_id, now)
    window = list(
        (
            await session.scalars(
                sa.select(PairModel)
                .where(*base)
                .order_by(PairModel.assigned_count, PairModel.score.desc(), PairModel.id)
                .limit(config.selection_window)
                .execution_options(populate_existing=True)
            )
        ).all()
    )
    in_progress = list(
        (
            await session.scalars(
                sa.select(PairModel)
                .where(*base, PairModel.evaluation_priority > 0)
                .order_by(
                    PairModel.evaluation_priority.desc(),
                    PairModel.assigned_count,
                    PairModel.score.desc(),
                    PairModel.id,
                )
                .limit(max(1, config.selection_window // 2))
                .execution_options(populate_existing=True)
            )
        ).all()
    )
    seen = {p.id for p in window}
    window.extend(p for p in in_progress if p.id not in seen)
    return window


async def _prelock(
    session: AsyncSession, pairs: list[PairModel], start: date, now: datetime
) -> None:
    """Take every lock this top-up needs in the global order (exposure rows sorted, then pair
    rows sorted) BEFORE writing, so concurrent Cupids and the expiry job cannot deadlock."""
    members = sorted({m for p in pairs for m in (p.account_low, p.account_high)})
    if not members:
        return
    for member in members:
        await session.execute(
            pg_insert(ExposureModel)
            .values(account_id=member, period_start=start, assigned=0, viewed=0)
            .on_conflict_do_nothing()
        )
    await session.execute(
        sa.select(ExposureModel.account_id)
        .where(ExposureModel.account_id.in_(members), ExposureModel.period_start == start)
        .order_by(ExposureModel.account_id)
        .with_for_update()
    )
    await lock_pairs(session, [p.id for p in pairs])


async def _persist_assignment(
    session: AsyncSession,
    ctx: MatchmakingContext,
    cupid_id: uuid.UUID,
    pair: PairModel,
    low: CandidateFacts,
    high: CandidateFacts,
    distance: float,
    now: datetime,
    start: date,
) -> OpenAssignment | None:
    """Create/reopen the assignment and take the plazas atomically (savepoint: all or nothing)."""
    config = ctx.config
    reopen_where = sa.and_(
        AssignmentModel.status.in_(("expired", "invalidated")),
        AssignmentModel.viewed_at.is_(None),
    )
    expires = now + timedelta(minutes=config.assignment_ttl_minutes)
    try:
        async with session.begin_nested():
            new_id = (
                await session.execute(
                    pg_insert(AssignmentModel)
                    .values(
                        id=uuid.uuid4(),
                        pair_id=pair.id,
                        cupid_account_id=cupid_id,
                        status="assigned",
                        pair_revision=pair.revision,
                        evaluation_cycle=pair.evaluation_cycle,
                        engine_version=config.version,
                        assigned_at=now,
                        expires_at=expires,
                    )
                    .on_conflict_do_update(
                        constraint="uq_matchmaking_assignments_pair_cupid",
                        set_={
                            "status": "assigned",
                            "pair_revision": pair.revision,
                            "engine_version": config.version,
                            "assigned_at": now,
                            "expires_at": expires,
                            "delivered_at": None,
                            "viewed_at": None,
                            "closed_at": None,
                            "close_reason": None,
                        },
                        where=reopen_where,
                    )
                    .returning(AssignmentModel.id)
                )
            ).scalar_one_or_none()
            if new_id is None:
                raise _Skip
            taken = await session.execute(
                sa.update(PairModel)
                .where(
                    PairModel.id == pair.id,
                    PairModel.status == "active",
                    PairModel.evaluation_open,
                    PairModel.evaluation_cycle == pair.evaluation_cycle,
                    PairModel.assigned_count < config.max_assignments_per_pair,
                )
                .values(
                    assigned_count=PairModel.assigned_count + 1,
                    last_assigned_at=now,
                    updated_at=now,
                )
                .returning(PairModel.id)
            )
            if taken.scalar_one_or_none() is None:
                raise _Skip
            for member in sorted((pair.account_low, pair.account_high)):
                got = await session.execute(
                    pg_insert(ExposureModel)
                    .values(
                        account_id=member,
                        period_start=start,
                        assigned=1,
                        viewed=0,
                        last_assigned_at=now,
                    )
                    .on_conflict_do_update(
                        index_elements=["account_id", "period_start"],
                        set_={
                            "assigned": ExposureModel.assigned + 1,
                            "last_assigned_at": now,
                        },
                        where=ExposureModel.assigned < config.max_assignments_per_person_per_period,
                    )
                    .returning(ExposureModel.assigned)
                )
                if got.scalar_one_or_none() is None:
                    raise _Skip
    except _Skip:
        return None
    row = await session.get(AssignmentModel, new_id, populate_existing=True)
    assert row is not None  # noqa: S101
    await session.refresh(pair)
    first_id, second_id = slot_order(row.id, pair.account_low, pair.account_high)
    by_id = {low.account_id: low, high.account_id: high}
    return OpenAssignment(
        row, pair, first_id, second_id, by_id[first_id], by_id[second_id], distance
    )


class _Skip(Exception):
    """Roll the savepoint back and skip this pair (a cap was reached or a race was lost)."""
