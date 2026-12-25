"""Generation of shared opportunities from supported pairs (ADR 0019 §2-§3). OWNER: subagent A.

Hybrid strategy: the persisted `supported` cycle is the durable record; `run_generation` (API loop
and CLI) walks `supported_pairs()` by cursor in short transactions under an advisory lock, and
`generate_for_account` (lazy, on «Para ti») creates the pending ones of one person, bounded.

Both paths share `plan_batch` (set-based pre-filter: no N+1) and `generate_one` (the transaction
of ONE pair). `generate_one` follows the module's lock order (opportunity row -> participants ->
pair row): it INSERTS the opportunity first (the unique constraints arbitrate concurrent
generators), then locks the pair row and rechecks it under that lock, and rolls the savepoint back
when anything fails. Nothing here ever logs a person's data.
"""

import logging
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.db import set_local_timeouts
from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.events import EventKind, emit
from cupid_api.modules.connections.application.safety import can_connect, can_connect_many
from cupid_api.modules.connections.domain.rules import (
    CloseReason,
    PairLock,
    expires_at,
)
from cupid_api.modules.connections.infrastructure.models import (
    EvidenceModel,
    MatchModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.evaluations.application.support_queries import (
    SupportedPair,
    contributing_evaluations,
    cycle_support,
    supported_pairs,
    supported_pairs_of,
)
from cupid_api.modules.matchmaking.application import connection_hooks as hooks
from cupid_api.modules.safety.application.locks import lock_interaction
from cupid_api.modules.safety.domain.vocabulary import InteractionContext

logger = logging.getLogger("cupid_api.connections")

GENERATION_LOCK_NAMESPACE = 50_007
_LAZY_PAIR_WINDOW = 50  # a person has at most ~30 active pairs (engine cap)

CREATED = "created"
DEFERRED_CAPS = "deferred_caps"


@dataclass
class GenerationReport:
    ran: bool = False  # False when another runner held the advisory lock
    scanned: int = 0
    created: int = 0
    deferred_caps: int = 0  # a member was at a cap: retried later
    skipped: dict[str, int] = field(default_factory=dict)  # reason -> count (never names)

    def as_counts(self) -> dict[str, int]:
        return {
            "scanned": self.scanned,
            "created": self.created,
            "deferred_caps": self.deferred_caps,
            **{f"skipped_{k}": v for k, v in sorted(self.skipped.items())},
        }

    def add_skips(self, reasons: Counter[str]) -> None:
        for reason, n in reasons.items():
            self.skipped[reason] = self.skipped.get(reason, 0) + n


class _Abort(Exception):
    """Internal: roll the savepoint back and report `reason` (never leaves the module)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# ----------------------------------------------------------------------------- load per person
@dataclass(frozen=True, slots=True)
class PersonLoad:
    open: int = 0  # open opportunities where the person participates (any individual state)
    pending: int = 0  # ... where the person has not decided yet


async def person_loads(
    session: AsyncSession, accounts: Sequence[uuid.UUID]
) -> dict[uuid.UUID, PersonLoad]:
    """Open/pending recommendations per person, in one indexed query."""
    wanted = sorted(set(accounts))
    if not wanted:
        return {}
    rows = await session.execute(
        sa.select(
            ParticipantModel.account_id,
            sa.func.count().label("open"),
            sa.func.count().filter(ParticipantModel.state == "pending").label("pending"),
        )
        .join(OpportunityModel, OpportunityModel.id == ParticipantModel.opportunity_id)
        .where(ParticipantModel.account_id.in_(wanted), OpportunityModel.status == "open")
        .group_by(ParticipantModel.account_id)
    )
    return {r.account_id: PersonLoad(int(r.open), int(r.pending)) for r in rows.all()}


# ----------------------------------------------------------------------------- batch pre-filter
async def plan_batch(
    session: AsyncSession, ctx: ConnectionsContext, pairs: Sequence[SupportedPair], now: datetime
) -> tuple[list[SupportedPair], Counter[str]]:
    """Set-based pre-filter of supported pairs: the ones worth a creation attempt, ordered by
    exposure balance (the less exposed person first), and a count of the skip reasons. Pure
    optimisation: `generate_one` rechecks everything that matters under locks."""
    skipped: Counter[str] = Counter()
    if not pairs:
        return [], skipped
    states = await hooks.pair_states(session, [p.pair_id for p in pairs])
    alive: list[SupportedPair] = []
    for p in pairs:
        st = states.get(p.pair_id)
        if st is None or st.status != "active" or p.pair_status != "active":
            skipped["pair_inactive"] += 1
        elif st.evaluation_cycle != p.cycle:
            skipped["cycle_changed"] += 1
        elif st.recommendation_lock is not None:
            skipped["locked"] += 1
        else:
            alive.append(p)
    if not alive:
        return [], skipped
    # Existing opportunities of these pairs: same cycle (idempotence), still open, or a decline.
    known = await session.execute(
        sa.select(
            OpportunityModel.pair_id,
            OpportunityModel.cycle,
            OpportunityModel.status,
            OpportunityModel.close_reason,
        ).where(OpportunityModel.pair_id.in_([p.pair_id for p in alive]))
    )
    blocked: dict[uuid.UUID, str] = {}
    by_pair_cycle = {(p.pair_id, p.cycle) for p in alive}
    for row in known.all():
        if row.status == "open":
            blocked[row.pair_id] = "has_opportunity"
        elif row.close_reason == CloseReason.DECLINED.value:
            blocked.setdefault(row.pair_id, "declined_memory")
        elif (row.pair_id, row.cycle) in by_pair_cycle:
            blocked.setdefault(row.pair_id, "has_opportunity")
    matched = await session.execute(
        sa.select(MatchModel.account_low, MatchModel.account_high).where(
            sa.tuple_(MatchModel.account_low, MatchModel.account_high).in_(
                [(p.account_low, p.account_high) for p in alive]
            )
        )
    )
    matched_members = {(r.account_low, r.account_high) for r in matched.all()}
    free: list[SupportedPair] = []
    for p in alive:
        if (p.account_low, p.account_high) in matched_members:
            skipped["matched"] += 1
        elif p.pair_id in blocked:
            skipped[blocked[p.pair_id]] += 1
        else:
            free.append(p)
    if not free:
        return [], skipped
    verdicts = await hooks.validate_members(
        session, [(p.account_low, p.account_high) for p in free], now.date(), now
    )
    safety = await can_connect_many(
        session,
        [(p.account_low, p.account_high) for p in free],
        now,
        InteractionContext.RECOMMENDATION,
    )
    ready: list[SupportedPair] = []
    for p in free:
        key = (p.account_low, p.account_high)
        if not verdicts[key].ok:
            skipped["not_compatible"] += 1
        elif not safety[key]:
            skipped["safety"] += 1
        else:
            ready.append(p)
    loads = await person_loads(session, [m for p in ready for m in (p.account_low, p.account_high)])
    empty = PersonLoad()

    def exposure(p: SupportedPair) -> int:
        return max(loads.get(p.account_low, empty).open, loads.get(p.account_high, empty).open)

    ready.sort(key=exposure)  # stable: ties keep the oldest support first
    return ready, skipped


# ----------------------------------------------------------------------------- one pair
async def generate_one(
    session: AsyncSession, ctx: ConnectionsContext, pair: SupportedPair, now: datetime
) -> str:
    """Try to create the opportunity of ONE supported pair inside the caller's transaction (never
    commits; the caller commits when the result is `CREATED`). Returns `CREATED`, `DEFERRED_CAPS`
    or the reason it was skipped. Concurrent or repeated calls are safe: the unique constraints
    make the loser a no-op."""
    policy = ctx.policy
    members = (pair.account_low, pair.account_high)
    # Safety first (shared locks, before any row): a block that commits meanwhile is seen here.
    await lock_interaction(session, pair.account_low, pair.account_high)
    if not await can_connect(
        session, pair.account_low, pair.account_high, now, InteractionContext.RECOMMENDATION
    ):
        return "safety"
    if await session.scalar(
        sa.select(
            sa.exists().where(
                MatchModel.account_low == pair.account_low,
                MatchModel.account_high == pair.account_high,
            )
        )
    ):
        return "matched"
    if await session.scalar(
        sa.select(
            sa.exists().where(
                OpportunityModel.pair_id == pair.pair_id,
                OpportunityModel.status == "closed",
                OpportunityModel.close_reason == CloseReason.DECLINED.value,
            )
        )
    ):
        return "declined_memory"
    loads = await person_loads(session, members)
    for member in members:
        load = loads.get(member, PersonLoad())
        if load.pending >= policy.max_pending_per_person or load.open >= policy.max_open_per_person:
            return DEFERRED_CAPS
    support = (await cycle_support(session, [(pair.pair_id, pair.cycle)])).get(
        (pair.pair_id, pair.cycle)
    )
    if (
        support is None
        or support.status != "open"
        or support.support_state != "supported"
        or support.valid_count < 1
    ):
        return "support_withdrawn"
    evidence = {
        e.cupid_account_id: e
        for e in await contributing_evaluations(session, pair.pair_id, pair.cycle)
        if e.cupid_account_id is not None
    }
    opportunity = OpportunityModel(
        id=uuid.uuid4(),
        pair_id=pair.pair_id,
        account_low=pair.account_low,
        account_high=pair.account_high,
        cycle=pair.cycle,
        rules_version=policy.version,
        attribution_version=policy.attribution_version,
        support_policy_version=pair.policy_version,
        support_valid_count=support.valid_count,
        support_fits=support.fits,
        supported_at=pair.supported_at,
        available_at=now,
        expires_at=expires_at(now, policy),
    )
    try:
        async with session.begin_nested():
            session.add(opportunity)
            for mine, other in (
                (pair.account_low, pair.account_high),
                (pair.account_high, pair.account_low),
            ):
                session.add(
                    ParticipantModel(
                        id=uuid.uuid4(),
                        opportunity_id=opportunity.id,
                        account_id=mine,
                        other_account_id=other,
                    )
                )
            await session.flush()  # unique constraints decide concurrent generators here
            await hooks.lock_pair_rows(session, [pair.pair_id])
            state = (await hooks.pair_states(session, [pair.pair_id])).get(pair.pair_id)
            if state is None or state.status != "active":
                raise _Abort("pair_inactive")
            if state.evaluation_cycle != pair.cycle:
                raise _Abort("cycle_changed")
            if state.recommendation_lock is not None:
                raise _Abort("locked")
            for entry in evidence.values():
                session.add(
                    EvidenceModel(
                        opportunity_id=opportunity.id,
                        evaluation_id=entry.evaluation_id,
                        cupid_account_id=entry.cupid_account_id,
                        decision=entry.decision,
                        recorded_at=now,
                    )
                )
            await hooks.set_recommendation_lock(session, {pair.pair_id: PairLock.RECOMMENDED.value})
            emit(session, EventKind.RECOMMENDATION_CREATED, now, opportunity_id=opportunity.id)
            if evidence:
                emit(session, EventKind.CONTRIBUTION_RECORDED, now, opportunity_id=opportunity.id)
            await session.flush()
    except _Abort as stop:
        return stop.reason
    except IntegrityError:
        return "conflict"  # another generator (or a deleted pair) won: idempotent no-op
    return CREATED


async def _attempt(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ConnectionsContext,
    pair: SupportedPair,
    now: datetime,
) -> str:
    """One short transaction for one pair. Failures of one pair never stop the run."""
    async with sessionmaker() as session:
        try:
            outcome = await generate_one(session, ctx, pair, now)
            if outcome == CREATED:
                await session.commit()
            else:
                await session.rollback()
            return outcome
        except DBAPIError as exc:
            await session.rollback()
            logger.warning(
                "opportunity generation failed for one pair",
                extra={"error_type": type(exc).__name__},
            )
            return "error"


async def run_generation(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ConnectionsContext,
    now: datetime,
    *,
    max_batches: int | None = None,
) -> GenerationReport:
    """Walk every supported pair (cursor, batches of `policy.generation_batch`), one transaction
    per pair, under the advisory lock (one runner at a time; the loser returns `ran=False`)."""
    report = GenerationReport()
    async with sessionmaker() as guard:
        # Intentionally idle while the other sessions work (A-02).
        await set_local_timeouts(guard, idle_in_transaction_ms=0)
        got = await guard.scalar(
            sa.text("SELECT pg_try_advisory_xact_lock(:ns, 0)"), {"ns": GENERATION_LOCK_NAMESPACE}
        )
        if not got:
            return report
        report.ran = True
        try:
            cursor: str | None = None
            batches = 0
            while True:
                async with sessionmaker() as session:
                    page = await supported_pairs(
                        session,
                        cursor=cursor,
                        limit=ctx.policy.generation_batch,
                        only_unlocked=True,  # frozen pairs never yield anything (D-06)
                    )
                    ready, skipped = await plan_batch(session, ctx, page.items, now)
                    await session.rollback()
                report.scanned += len(page.items)
                report.add_skips(skipped)
                for pair in ready:
                    outcome = await _attempt(sessionmaker, ctx, pair, now)
                    if outcome == CREATED:
                        report.created += 1
                    elif outcome == DEFERRED_CAPS:
                        report.deferred_caps += 1
                    else:
                        report.skipped[outcome] = report.skipped.get(outcome, 0) + 1
                batches += 1
                if page.next_cursor is None or (max_batches is not None and batches >= max_batches):
                    break
                cursor = page.next_cursor
        finally:
            await guard.rollback()  # releases the advisory lock
    return report


async def generate_for_account(
    session: AsyncSession, ctx: ConnectionsContext, account_id: uuid.UUID, now: datetime
) -> int:
    """Lazy generation for ONE person (bounded by `policy.lazy_generation_limit`). Commits each
    created opportunity in its own savepoint; returns how many were created."""
    limit = ctx.policy.lazy_generation_limit
    if limit <= 0:
        return 0
    pairs = await supported_pairs_of(session, account_id, limit=_LAZY_PAIR_WINDOW)
    ready, _skipped = await plan_batch(session, ctx, pairs, now)
    created = 0
    for pair in ready:
        if created >= limit:
            break
        try:
            outcome = await generate_one(session, ctx, pair, now)
            if outcome == CREATED:
                await session.commit()  # releases the pair lock before anything else is locked
                created += 1
        except DBAPIError as exc:
            await session.rollback()
            logger.warning(
                "lazy opportunity generation failed for one pair",
                extra={"error_type": type(exc).__name__},
            )
            break
    return created
