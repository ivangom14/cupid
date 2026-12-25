"""Pair generation (contract §5.1): bounded, incremental, idempotent, one generator at a time.

Per seed: ONE indexed query over the candidate index (`search_partners`, scan budget + rotating
cursor, every reciprocal filter in SQL), `choose_partners` (pure domain), then an idempotent
`INSERT ... ON CONFLICT` of the canonical pair. Each seed is its own short transaction. A single
generator runs at a time (`pg_try_advisory_xact_lock(50001, 1)` held by a dedicated transaction
for the whole run); uniqueness of the canonical pair protects against any remaining race.
"""

import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.db import set_local_timeouts
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.pairs import lock_candidates, recount_active
from cupid_api.modules.matchmaking.application.sync import Refresh, refresh_candidate
from cupid_api.modules.matchmaking.domain.config import EngineConfig
from cupid_api.modules.matchmaking.domain.exposure import period_start
from cupid_api.modules.matchmaking.domain.model import PartnerChoice, PartnerOption
from cupid_api.modules.matchmaking.domain.selection import choose_partners
from cupid_api.modules.matchmaking.infrastructure.models import (
    CandidateModel,
    ExposureModel,
    PairModel,
)
from cupid_api.modules.matchmaking.infrastructure.search import (
    compatible_among,
    facts_of_row,
    search_partners,
)
from cupid_api.modules.profiles.application import matchmaking_facts as profiles_facts
from cupid_api.modules.safety.application import locks as safety_locks
from cupid_api.modules.safety.application.policy import blocked_pairs
from cupid_api.modules.safety.domain.vocabulary import InteractionContext

logger = logging.getLogger("cupid_api.matchmaking")

GENERATOR_LOCK = (50_001, 1)


@dataclass
class GenerationReport:
    ran: bool = False  # False: another generator holds the lock (nothing was done)
    seeds: int = 0
    scanned: int = 0  # options returned by the bounded searches
    pairs_created: int = 0
    pairs_reactivated: int = 0
    refreshed: int = 0
    removed: int = 0
    duration_ms: int = 0
    errors: int = 0
    by_bucket: dict[str, int] = field(default_factory=dict)

    def as_counts(self) -> dict[str, int]:
        return {
            "seeds": self.seeds,
            "scanned": self.scanned,
            "pairsCreated": self.pairs_created,
            "pairsReactivated": self.pairs_reactivated,
            "refreshed": self.refreshed,
            "removed": self.removed,
            "durationMs": self.duration_ms,
            "errors": self.errors,
        }


async def _exposure_of(
    session: AsyncSession, ids: list[uuid.UUID], start: date
) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = await session.execute(
        sa.select(ExposureModel.account_id, ExposureModel.assigned).where(
            ExposureModel.account_id.in_(ids), ExposureModel.period_start == start
        )
    )
    return {r[0]: int(r[1]) for r in rows.all()}


async def seed_one(
    session: AsyncSession,
    ctx: MatchmakingContext,
    config: EngineConfig,
    seed_id: uuid.UUID,
    now: datetime,
    report: GenerationReport,
) -> None:
    """Generate pairs for one seed inside the caller's transaction (the caller commits)."""
    today = now.date()
    row = await session.get(CandidateModel, seed_id, populate_existing=True)
    if row is None or row.active_pair_count >= config.max_active_pairs_per_person:
        return
    seed = facts_of_row(row)
    found = await search_partners(
        session,
        seed,
        today,
        cursor=row.scan_cursor,
        budget=config.scan_budget_rows,
        max_active_pairs=config.max_active_pairs_per_person,
        now=now,
    )
    report.scanned += len(found)
    choices: list[PartnerChoice] = []
    if found:
        start = period_start(now, config.exposure_period_days)
        exposures = await _exposure_of(session, [f.row.account_id for f in found], start)
        horizon = now - timedelta(days=config.new_profile_days)
        options = [
            PartnerOption(
                facts=facts_of_row(f.row),
                distance_km=f.distance_km,
                active_pairs=f.row.active_pair_count,
                exposure=exposures.get(f.row.account_id, 0),
                is_new=f.row.joined_at >= horizon,
            )
            for f in found
        ]
        choices = choose_partners(seed, options, config, salt=f"{config.version}|{start}")
    # Lock the seed and the chosen partners (sorted), then re-check under the locks: the people
    # may have changed between the search and now. Nothing is ever relaxed.
    # Safety locks FIRST (shared, one sorted pass), then the rows: a block that commits meanwhile
    # is seen below, and a block that starts later finds the pair and invalidates it.
    partner_ids = [c.option.facts.account_id for c in choices]
    if partner_ids:
        await safety_locks.lock_scope(
            session,
            accounts=[seed_id, *partner_ids],
            pairs=[(seed_id, p) for p in partner_ids],
        )
        barred = await blocked_pairs(
            session,
            [(seed_id, p) for p in partner_ids],
            now,
            context=InteractionContext.PAIR_GENERATION,
        )
        choices = [
            c for c in choices if frozenset((seed_id, c.option.facts.account_id)) not in barred
        ]
    locked = await lock_candidates(
        session, [seed_id, *(c.option.facts.account_id for c in choices)]
    )
    if seed_id not in locked:
        return
    kept: list[PartnerChoice] = []
    if choices:
        still = await compatible_among(
            session,
            facts_of_row(locked[seed_id]),
            [c.option.facts.account_id for c in choices],
            today,
        )
        seed_room = config.max_active_pairs_per_person - locked[seed_id].active_pair_count
        for choice in choices:
            partner = locked.get(choice.option.facts.account_id)
            if (
                partner is not None
                and choice.option.facts.account_id in still
                and partner.active_pair_count < config.max_active_pairs_per_person
                and len(kept) < seed_room
            ):
                kept.append(choice)
    created, reactivated = await _store_pairs(session, config, locked, seed_id, kept, now)
    report.pairs_created += created
    report.pairs_reactivated += reactivated
    for choice in kept:
        report.by_bucket[choice.bucket.value] = report.by_bucket.get(choice.bucket.value, 0) + 1
    await recount_active(session, [seed_id, *(c.option.facts.account_id for c in kept)])
    last = found[-1].row.account_id if len(found) >= config.scan_budget_rows else None
    await session.execute(
        sa.update(CandidateModel)
        .where(CandidateModel.account_id == seed_id)
        .values(scan_cursor=last, last_found_count=len(found), last_seeded_at=now)
    )


async def _store_pairs(
    session: AsyncSession,
    config: EngineConfig,
    locked: dict[uuid.UUID, CandidateModel],
    seed_id: uuid.UUID,
    choices: list[PartnerChoice],
    now: datetime,
) -> tuple[int, int]:
    created = reactivated = 0
    for choice in choices:
        partner_id = choice.option.facts.account_id
        low, high = (seed_id, partner_id) if seed_id < partner_id else (partner_id, seed_id)
        low_row, high_row = locked[low], locked[high]
        values = {
            "bucket": choice.bucket.value,
            "score": choice.score.total,
            "score_components": dict(choice.score.components),
            "engine_version": config.version,
            "low_profile_version": low_row.profile_version,
            "high_profile_version": high_row.profile_version,
            "low_preferences_version": low_row.preferences_version,
            "high_preferences_version": high_row.preferences_version,
            "created_at": now,
            "updated_at": now,
            "last_validated_at": now,
        }
        stmt = (
            pg_insert(PairModel)
            .values(id=uuid.uuid4(), account_low=low, account_high=high, status="active", **values)
            .on_conflict_do_update(
                constraint="uq_matchmaking_pairs_members",
                set_={
                    "status": "active",
                    "invalid_reason": None,
                    "invalidated_at": None,
                    "revision": PairModel.revision + 1,
                    "bucket": values["bucket"],
                    "score": values["score"],
                    "score_components": values["score_components"],
                    "engine_version": values["engine_version"],
                    "low_profile_version": values["low_profile_version"],
                    "high_profile_version": values["high_profile_version"],
                    "low_preferences_version": values["low_preferences_version"],
                    "high_preferences_version": values["high_preferences_version"],
                    "updated_at": now,
                    "last_validated_at": now,
                },
                where=PairModel.status == "invalidated",
            )
            .returning(PairModel.revision)
        )
        revision = (await session.execute(stmt)).scalar_one_or_none()
        if revision is None:
            continue  # an ACTIVE pair already exists: idempotent no-op
        if revision == 1:
            created += 1
        else:
            reactivated += 1
    return created, reactivated


async def _reconcile_batch(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: MatchmakingContext,
    config: EngineConfig,
    now: datetime,
    report: GenerationReport,
) -> None:
    """One bounded batch of index upkeep: stale rows are re-read from the source of truth and
    seeking people that are not indexed yet are added (rotating cursor, no all-pairs work)."""
    stale_before = now - timedelta(hours=config.reconcile_stale_hours)
    async with sessionmaker() as session:
        stale = list(
            (
                await session.scalars(
                    sa.select(CandidateModel.account_id)
                    .where(CandidateModel.refreshed_at < stale_before)
                    .order_by(CandidateModel.refreshed_at)
                    .limit(config.reconcile_batch)
                )
            ).all()
        )
        await session.rollback()
    missing: list[uuid.UUID] = []
    async with sessionmaker() as session:
        page = await profiles_facts.seeking_account_ids(
            session, ctx.reconcile.after, config.reconcile_batch
        )
        ctx.reconcile.after = page[-1] if len(page) >= config.reconcile_batch else None
        if page:
            indexed = set(
                (
                    await session.scalars(
                        sa.select(CandidateModel.account_id).where(
                            CandidateModel.account_id.in_(page)
                        )
                    )
                ).all()
            )
            missing = [i for i in page if i not in indexed]
        await session.rollback()
    for account_id in [*stale, *missing]:
        async with sessionmaker() as session:
            try:
                outcome = await refresh_candidate(session, ctx, account_id, now)
                await session.commit()
            except Exception as exc:
                await session.rollback()
                report.errors += 1
                logger.warning("candidate refresh failed", extra={"error_type": type(exc).__name__})
                continue
        if outcome in (Refresh.ADDED, Refresh.UPDATED, Refresh.UNCHANGED):
            report.refreshed += 1
        elif outcome == Refresh.REMOVED:
            report.removed += 1


async def pick_seeds(session: AsyncSession, config: EngineConfig, limit: int) -> list[uuid.UUID]:
    """People with the fewest active pairs, least recently seeded first (NULLS FIRST)."""
    rows = await session.scalars(
        sa.select(CandidateModel.account_id)
        .where(CandidateModel.active_pair_count < config.max_active_pairs_per_person)
        .order_by(
            CandidateModel.active_pair_count, CandidateModel.last_seeded_at.asc().nulls_first()
        )
        .limit(limit)
    )
    return list(rows.all())


async def run_generation(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: MatchmakingContext,
    now: datetime,
    *,
    max_seeds: int | None = None,
    reconcile: bool = True,
) -> GenerationReport:
    """One generation pass. Returns `ran=False` immediately when another generator is active."""
    config = ctx.config
    started = time.monotonic()
    report = GenerationReport()
    limit = max_seeds if max_seeds is not None else config.seeds_per_run
    async with sessionmaker() as guard:
        # Intentionally idle while the other sessions work (A-02).
        await set_local_timeouts(guard, idle_in_transaction_ms=0)
        got = await guard.scalar(
            sa.text("SELECT pg_try_advisory_xact_lock(:a, :b)"),
            {"a": GENERATOR_LOCK[0], "b": GENERATOR_LOCK[1]},
        )
        if not got:
            return report
        report.ran = True
        try:
            if reconcile:
                await _reconcile_batch(sessionmaker, ctx, config, now, report)
            async with sessionmaker() as session:
                seeds = await pick_seeds(session, config, limit)
                await session.rollback()
            for seed_id in seeds:
                async with sessionmaker() as session:
                    try:
                        await seed_one(session, ctx, config, seed_id, now, report)
                        await session.commit()
                        report.seeds += 1
                    except Exception as exc:
                        await session.rollback()
                        report.errors += 1
                        logger.warning(
                            "seed generation failed", extra={"error_type": type(exc).__name__}
                        )
        finally:
            await guard.rollback()  # releases the advisory lock
    report.duration_ms = int((time.monotonic() - started) * 1000)
    return report
