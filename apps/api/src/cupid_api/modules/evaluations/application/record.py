"""Record ONE evaluation: idempotent, transactional, serialised per Cupid (ADR 0017 §4-5).

Lock order: safety (shared advisory) -> Cupid (advisory) -> exposure rows -> pair -> cycle ->
assignment -> vote. A vote is immutable: a repeated or concurrent request never creates a second
one and a different decision on an already-evaluated pair is a 409 (never a replacement).
Anti-abuse signals are RECORDED (for an operator) and NEVER block or invalidate anything; only
the per-minute limit (router) and the daily cap (here) refuse a request.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from psycopg import errors as pg_errors
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.evaluations.application import activity
from cupid_api.modules.evaluations.application import errors as err
from cupid_api.modules.evaluations.application.aggregates import (
    aggregate_of,
    lock_cycle,
    pair_state,
    write_aggregate,
)
from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.domain import cycles as cycle_rules
from cupid_api.modules.evaluations.domain import support
from cupid_api.modules.evaluations.domain.model import Decision, VoteEvent
from cupid_api.modules.evaluations.infrastructure.models import (
    CupidDailyModel,
    EvaluationModel,
    SignalModel,
)
from cupid_api.modules.evaluations.presentation.schemas import ActivityCounts
from cupid_api.modules.identity.application.facts import account_facts_many
from cupid_api.modules.matchmaking.application import errors as mm_err
from cupid_api.modules.matchmaking.application import evaluation_hooks as hooks
from cupid_api.modules.matchmaking.application.assignment import authorize_assignment
from cupid_api.modules.matchmaking.application.safety_locks import lock_assignment_scope
from cupid_api.modules.profiles.application.evaluation_facts import presentation_facts_many

logger = logging.getLogger("cupid_api.evaluations")

_RETRIES = 3
_SIGNAL_DEDUPE = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class Receipt:
    """Result of an evaluation operation (the original one when `replayed`)."""

    operation_id: uuid.UUID
    assignment_id: uuid.UUID
    decision: Decision
    recorded_at: datetime
    replayed: bool
    activity: ActivityCounts


async def _signal(
    session: AsyncSession,
    cupid_id: uuid.UUID,
    kind: str,
    now: datetime,
    detail: dict[str, Any],
    evaluation_id: uuid.UUID | None = None,
    *,
    dedupe: bool = False,
) -> None:
    """Record an anti-abuse signal (numbers only, no personal data). Never raises to the caller's
    flow for business reasons; `dedupe` keeps one per Cupid and kind per 24 h."""
    if dedupe:
        recent = await session.scalar(
            sa.select(SignalModel.id)
            .where(
                SignalModel.cupid_account_id == cupid_id,
                SignalModel.kind == kind,
                SignalModel.created_at > now - _SIGNAL_DEDUPE,
            )
            .limit(1)
        )
        if recent is not None:
            return
    session.add(
        SignalModel(
            id=uuid.uuid4(),
            cupid_account_id=cupid_id,
            kind=kind,
            created_at=now,
            evaluation_id=evaluation_id,
            detail=detail,
        )
    )
    await session.flush()


async def _receipt(
    session: AsyncSession, row: EvaluationModel, requested_operation: uuid.UUID, replayed: bool
) -> Receipt:
    if row.assignment_id is None or row.cupid_account_id is None:
        raise err.operation_not_found()  # detached since (a person left): nothing to echo
    return Receipt(
        operation_id=requested_operation,
        assignment_id=row.assignment_id,
        decision=Decision(row.decision),
        recorded_at=row.created_at,
        replayed=replayed,
        activity=await activity.totals(session, row.cupid_account_id),
    )


async def receipt_of_operation(
    session: AsyncSession, cupid_id: uuid.UUID, operation_id: uuid.UUID
) -> Receipt:
    """`GET /cupid/evaluations/operations/{id}`: scoped to the caller (404 for anyone else's)."""
    row = await session.scalar(
        sa.select(EvaluationModel).where(
            EvaluationModel.cupid_account_id == cupid_id,
            EvaluationModel.operation_id == operation_id,
        )
    )
    if row is None:
        raise err.operation_not_found()
    return await _receipt(session, row, operation_id, True)


async def record_evaluation(
    session: AsyncSession,
    ctx: EvaluationsContext,
    cupid_id: uuid.UUID,
    assignment_id: uuid.UUID,
    decision: Decision,
    operation_id: uuid.UUID,
    now: datetime,
) -> Receipt:
    """See the module docstring. Retries deadlocks/serialisation failures with the SAME
    operation id (so a lost race can only turn into a replay or a conflict, never a duplicate)."""
    for attempt in range(_RETRIES):
        try:
            return await _record_once(
                session, ctx, cupid_id, assignment_id, decision, operation_id, now
            )
        except IntegrityError:
            # A unique violation that slipped past the lock: re-read (replay / conflict).
            await session.rollback()
            if attempt == _RETRIES - 1:
                raise
        except DBAPIError as exc:
            await session.rollback()
            retryable = isinstance(
                exc.orig, pg_errors.DeadlockDetected | pg_errors.SerializationFailure
            )
            if not retryable or attempt == _RETRIES - 1:
                raise
    raise AssertionError  # pragma: no cover


async def _record_once(
    session: AsyncSession,
    ctx: EvaluationsContext,
    cupid_id: uuid.UUID,
    assignment_id: uuid.UUID,
    decision: Decision,
    operation_id: uuid.UUID,
    now: datetime,
) -> Receipt:
    # 0a. Exact replay, read without locks (D-07): a recorded vote is immutable, so its receipt
    # needs no safety lock. Anything else (new vote, reused id) goes through the locked path.
    known = await session.scalar(
        sa.select(EvaluationModel).where(
            EvaluationModel.cupid_account_id == cupid_id,
            EvaluationModel.operation_id == operation_id,
            EvaluationModel.assignment_id == assignment_id,
            EvaluationModel.decision == decision.value,
        )
    )
    if known is not None:
        receipt = await _receipt(session, known, operation_id, True)
        await session.rollback()
        return receipt

    # 0b. Shared safety locks first (Phase 8): Cupid, both members and their pairings. A block or
    # an `evaluate` restriction either commits before this vote (and is seen below) or after it.
    await lock_assignment_scope(session, cupid_id, assignment_id)
    await hooks.lock_cupid(session, cupid_id)

    # 1. Is this operation already known? Same evaluation => its original result.
    by_operation = await session.scalar(
        sa.select(EvaluationModel)
        .where(
            EvaluationModel.cupid_account_id == cupid_id,
            EvaluationModel.operation_id == operation_id,
        )
        .execution_options(populate_existing=True)
    )
    if by_operation is not None:
        if by_operation.assignment_id == assignment_id and by_operation.decision == decision.value:
            receipt = await _receipt(session, by_operation, operation_id, True)
            await session.rollback()
            return receipt
        await _signal(session, cupid_id, "op_reuse_attempt", now, {}, by_operation.id)
        await session.commit()
        raise err.operation_id_reused()

    # 2. Was this assignment already evaluated (under another operation id)?
    by_assignment = await session.scalar(
        sa.select(EvaluationModel)
        .where(
            EvaluationModel.cupid_account_id == cupid_id,
            EvaluationModel.assignment_id == assignment_id,
        )
        .execution_options(populate_existing=True)
    )
    if by_assignment is not None:
        if by_assignment.decision == decision.value:
            receipt = await _receipt(session, by_assignment, operation_id, True)
            await session.rollback()
            return receipt
        await _signal(session, cupid_id, "conflict_attempt", now, {}, by_assignment.id)
        await session.commit()
        raise err.evaluation_conflict()

    # 3. Daily cap (PostgreSQL: survives restarts and is shared by every instance).
    cap = ctx.policy.abuse.daily_cap
    if await activity.today_total(session, cupid_id, now) >= cap:
        await _signal(session, cupid_id, "daily_cap_hit", now, {"cap": cap}, dedupe=True)
        await session.commit()
        raise err.daily_limit_reached(now)

    # 4. Live authorisation of the assignment (role, account, consents, visibility, reciprocity).
    item = await authorize_assignment(session, ctx.matchmaking, cupid_id, assignment_id, now)
    assignment, pair = item.assignment, item.pair
    cycle = assignment.evaluation_cycle

    # 5. The assignment becomes `completed` (plazas kept); exposure counts one more evaluation.
    if not await hooks.complete_assignment(
        session,
        assignment.id,
        pair.id,
        now,
        period_days=ctx.matchmaking.config.exposure_period_days,
    ):
        await session.rollback()
        raise mm_err.expired()

    # 6. The cycle aggregate row, locked BEFORE the vote is written (serialises concurrent votes on
    # a pair). The vote's instant is never earlier than the cycle's last vote: commit order and
    # `(created_at, id)` order are the same, so `replay` rebuilds exactly what `apply_vote` built
    # (found by the benchmark: concurrent requests could carry out-of-order `now` values).
    row = await lock_cycle(session, ctx, pair.id, cycle, now)
    vote_at = now
    if row.last_vote_at is not None and row.last_vote_at >= vote_at:
        vote_at = row.last_vote_at + timedelta(microseconds=1)

    # 7. The vote.
    vote_id = uuid.uuid4()
    session.add(
        EvaluationModel(
            id=vote_id,
            operation_id=operation_id,
            cupid_account_id=cupid_id,
            pair_id=pair.id,
            member_low=pair.account_low,
            member_high=pair.account_high,
            assignment_id=assignment.id,
            cycle=cycle,
            decision=decision.value,
            created_at=vote_at,
            assignment_delivered_at=assignment.delivered_at,
            policy_version=ctx.policy.support.version,
            cycle_policy_version=ctx.policy.cycle.version,
            engine_version=assignment.engine_version,
            status="valid",
        )
    )
    await session.flush()

    # 8. Aggregate and pair state.
    if row.valid_count == 0 and row.baseline_low is None:
        facts = await presentation_facts_many(session, [pair.account_low, pair.account_high])
        if pair.account_low in facts and pair.account_high in facts:
            row.baseline_low = cycle_rules.fingerprint(facts[pair.account_low]).to_json()
            row.baseline_high = cycle_rules.fingerprint(facts[pair.account_high]).to_json()
    agg = support.apply_vote(
        aggregate_of(row), VoteEvent(vote_id, vote_at, decision, True), ctx.policy.support
    )
    write_aggregate(row, agg)
    row.distinct_cupids += 1
    open_, priority = pair_state(agg, ctx.policy.support)
    await hooks.set_pair_evaluation_state(session, pair.id, cycle, open_=open_, priority=priority)

    # 9. The Cupid's daily activity.
    fit = 1 if decision is Decision.FIT else 0
    await session.execute(
        pg_insert(CupidDailyModel)
        .values(
            cupid_account_id=cupid_id,
            day=activity.utc_day(vote_at),
            fits=fit,
            no_fits=1 - fit,
            last_at=vote_at,
        )
        .on_conflict_do_update(
            index_elements=["cupid_account_id", "day"],
            set_={
                "fits": CupidDailyModel.fits + fit,
                "no_fits": CupidDailyModel.no_fits + (1 - fit),
                "last_at": vote_at,
            },
        )
    )

    # 10. Signals for an operator (never a block).
    await _record_signals(session, ctx, cupid_id, vote_id, assignment.delivered_at, vote_at)

    result = Receipt(
        operation_id=operation_id,
        assignment_id=assignment.id,
        decision=decision,
        recorded_at=vote_at,
        replayed=False,
        activity=await activity.totals(session, cupid_id),
    )
    await session.commit()
    return result


async def _record_signals(
    session: AsyncSession,
    ctx: EvaluationsContext,
    cupid_id: uuid.UUID,
    vote_id: uuid.UUID,
    delivered_at: datetime | None,
    now: datetime,
) -> None:
    abuse = ctx.policy.abuse
    if delivered_at is not None:
        seconds = (now - delivered_at).total_seconds()
        if seconds < abuse.fast_vote_seconds:
            await _signal(
                session, cupid_id, "fast_vote", now, {"seconds": round(seconds, 2)}, vote_id
            )
    window_start = now - timedelta(seconds=abuse.burst_window_seconds)
    recent = int(
        await session.scalar(
            sa.select(sa.func.count())
            .select_from(EvaluationModel)
            .where(
                EvaluationModel.cupid_account_id == cupid_id,
                EvaluationModel.created_at >= window_start,
            )
        )
        or 0
    )
    if recent >= abuse.burst_votes:
        await _signal(
            session,
            cupid_id,
            "burst",
            now,
            {"votes": recent, "windowSeconds": abuse.burst_window_seconds},
            vote_id,
            dedupe=True,
        )
    totals = await activity.totals(session, cupid_id)
    if totals.evaluated >= abuse.extreme_ratio_min_votes:
        ratio = max(totals.fits, totals.no_fits) / totals.evaluated
        if ratio >= abuse.extreme_ratio:
            await _signal(
                session,
                cupid_id,
                "extreme_ratio",
                now,
                {"votes": totals.evaluated, "ratio": round(ratio, 3)},
                vote_id,
                dedupe=True,
            )
    if abuse.new_account_days > 0 and totals.evaluated == 1:
        created = await _account_created_at(session, cupid_id)
        if created is not None and now - created < timedelta(days=abuse.new_account_days):
            await _signal(
                session,
                cupid_id,
                "new_account",
                now,
                {"accountAgeDays": round((now - created).total_seconds() / 86400, 2)},
                vote_id,
                dedupe=True,
            )


async def _account_created_at(session: AsyncSession, account_id: uuid.UUID) -> datetime | None:
    """Account creation time, through identity's public facts (module boundary)."""
    facts = await account_facts_many(session, [account_id])
    found = facts.get(account_id)
    return found.created_at if found is not None else None
