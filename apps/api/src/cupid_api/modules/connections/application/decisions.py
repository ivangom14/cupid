"""Individual decisions, reversals and the match condition (ADR 0020 §1-§4). OWNER: subagent B.

Every use case runs in ONE transaction: (1) the operation id is looked up (replay / reuse),
(2) the opportunity row is locked `FOR UPDATE`, then both participation rows, (3) the operation is
looked up again (a concurrent twin may have finished), (4) the opportunity is revalidated live
(failure ⇒ it is closed, committed and the caller gets 410), (5) the rule is applied and, when both
people are `interested`, the match is created (`INSERT ... ON CONFLICT DO NOTHING` + re-read; the
`UNIQUE (account_low, account_high)` is the safety net) and the opportunity and the pair lock move
to `matched`. Lock order: opportunity -> participants -> match -> pair row.

Nothing here reads the other person's decision except `both_interested` (the match condition), and
no error or response depends on it.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application import errors as err
from cupid_api.modules.connections.application import operations
from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.events import EventKind, emit
from cupid_api.modules.connections.application.revalidation import (
    check_opportunities,
    close_failed,
    close_opportunity,
    lock_opportunities,
    participants_of,
)
from cupid_api.modules.connections.application.views import OperationResult
from cupid_api.modules.connections.domain.rules import (
    CloseReason,
    DecideOutcome,
    Decision,
    OpportunityStatus,
    PairLock,
    ParticipantState,
    ParticipationView,
    RevertKind,
    both_interested,
    can_revert,
)
from cupid_api.modules.connections.domain.rules import (
    decide as decide_rule,
)
from cupid_api.modules.connections.infrastructure.models import (
    MatchModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.matchmaking.application import connection_hooks as hooks
from cupid_api.modules.safety.application.locks import lock_interaction
from cupid_api.modules.safety.domain.vocabulary import InteractionContext

# A decision (or its reversal) needs the recommendation to be deliverable AND both people able to
# contact; the match is born under the same requirements (contract 08 §A3).
DECISION_CONTEXTS = (
    InteractionContext.RECOMMENDATION,
    InteractionContext.DECISION,
    InteractionContext.MATCH,
)


async def receipt_of_operation(
    session: AsyncSession, account_id: uuid.UUID, operation_id: uuid.UUID
) -> OperationResult:
    """Scoped to the caller: someone else's id is the same 404 as an unknown one."""
    op = await operations.find(session, account_id, operation_id)
    if op is None:
        raise err.operation_not_found()
    return await operations.live_result(session, op)


# ------------------------------------------------------------------------------ shared steps
class _Locked:
    """The caller's participation and its opportunity, both locked (and refreshed)."""

    def __init__(
        self,
        opportunity: OpportunityModel,
        own: ParticipantModel,
        parts: list[ParticipantModel],
    ) -> None:
        self.opportunity = opportunity
        self.own = own
        self.parts = parts


async def _lock(
    session: AsyncSession,
    account_id: uuid.UUID,
    recommendation_id: uuid.UUID,
    replay: tuple[uuid.UUID, str, str],
) -> tuple[_Locked | None, OperationResult | None]:
    """Resolve and lock the caller's recommendation (404 for foreign/unknown ones, identically).

    Returns `(locked, None)` or `(None, stored_result)` when, after waiting for the lock, a twin
    request with the same operation id turned out to have finished already.
    """
    op_id, kind, key = replay
    row = (
        await session.execute(
            sa.select(
                ParticipantModel.opportunity_id,
                ParticipantModel.other_account_id,
            ).where(
                ParticipantModel.id == recommendation_id, ParticipantModel.account_id == account_id
            )
        )
    ).one_or_none()
    if row is None:
        raise err.recommendation_not_found()
    opportunity_id = row.opportunity_id
    # Safety first (ADR 0021 §5): the shared account/pair locks BEFORE any row lock. A concurrent
    # block either commits before this decision (and is seen by the revalidation below) or after
    # it commits (and then closes the opportunity / ends the match).
    await lock_interaction(session, account_id, row.other_account_id)
    locked = await lock_opportunities(session, [opportunity_id])
    opportunity = locked.get(opportunity_id)
    if opportunity is None:
        raise err.recommendation_not_found()
    parts = (await participants_of(session, [opportunity_id], lock=True))[opportunity_id]
    own = next((p for p in parts if p.id == recommendation_id and p.account_id == account_id), None)
    if own is None:
        raise err.recommendation_not_found()
    again = await operations.replay_of(session, account_id, op_id, kind, recommendation_id, key)
    if again is not None:
        await session.rollback()
        return None, again
    return _Locked(opportunity, own, parts), None


async def _match_of(session: AsyncSession, opportunity_id: uuid.UUID) -> MatchModel | None:
    return await session.scalar(
        sa.select(MatchModel)
        .where(MatchModel.opportunity_id == opportunity_id)
        .execution_options(populate_existing=True)
    )


async def _revalidate(
    session: AsyncSession, ctx: ConnectionsContext, opportunity: OpportunityModel, now: datetime
) -> None:
    """Live revalidation (ADR 0019 §3). On failure the opportunity is closed and committed, then
    410. A closed opportunity is 410 as well (expired if its time is up, otherwise unavailable)."""
    if opportunity.status == OpportunityStatus.CLOSED.value:
        raise (
            err.recommendation_expired()
            if opportunity.expires_at <= now
            else (err.recommendation_unavailable())
        )
    checks = await check_opportunities(session, ctx, [opportunity], now, DECISION_CONTEXTS)
    check = checks[opportunity.id]
    if check.ok:
        return
    await close_failed(session, checks, {opportunity.id: opportunity}, now)
    await session.commit()
    raise err.recommendation_expired() if check.expired else err.recommendation_unavailable()


async def _is_latest_decision(
    session: AsyncSession, account_id: uuid.UUID, participant: ParticipantModel
) -> bool:
    """Is this the caller's most recent decision among their OPEN opportunities?"""
    latest = await session.scalar(
        sa.select(ParticipantModel.id)
        .join(OpportunityModel, OpportunityModel.id == ParticipantModel.opportunity_id)
        .where(
            ParticipantModel.account_id == account_id,
            ParticipantModel.state != ParticipantState.PENDING.value,
            OpportunityModel.status == OpportunityStatus.OPEN.value,
        )
        .order_by(ParticipantModel.decided_at.desc(), ParticipantModel.id.desc())
        .limit(1)
    )
    return latest == participant.id


# ------------------------------------------------------------------------------ decide
async def decide(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    recommendation_id: uuid.UUID,
    decision: Decision,
    operation_id: uuid.UUID,
    now: datetime,
) -> OperationResult:
    """«Me interesa» / «Descartar». A match needs the OTHER person to be interested already."""

    async def attempt() -> OperationResult:
        kind, key = "decide", decision.value
        replay = await operations.replay_of(
            session, account_id, operation_id, kind, recommendation_id, key
        )
        if replay is not None:
            await session.rollback()
            return replay
        locked, twin = await _lock(
            session, account_id, recommendation_id, (operation_id, kind, key)
        )
        if twin is not None:
            return twin
        assert locked is not None  # noqa: S101
        opp, own = locked.opportunity, locked.own

        if opp.status == OpportunityStatus.MATCHED.value:
            # Already a connection: the same «Me interesa» is a replay, anything else cannot apply.
            match = await _match_of(session, opp.id)
            if (
                match is None
                or match.status != "active"  # ended (finalised, blocked...): never «active» (D-05)
                or own.state != ParticipantState.INTERESTED.value
            ):
                raise err.recommendation_unavailable()
            if decision != Decision.INTERESTED:
                raise err.already_matched(match.id)
            result = operations.store(
                session, account_id, operation_id, kind, own.id, key, own.state, match.id, now
            )
            await session.commit()
            return _as_replay(result)

        await _revalidate(session, ctx, opp, now)

        outcome = decide_rule(ParticipantState(own.state), decision)
        if outcome == DecideOutcome.CONFLICT:
            raise err.decision_conflict()
        if outcome == DecideOutcome.REPLAYED:
            result = operations.store(
                session, account_id, operation_id, kind, own.id, key, own.state, None, now
            )
            await session.commit()
            return _as_replay(result)

        own.state = ParticipantState(decision.value).value
        own.decided_at = now
        own.updated_at = now
        emit(session, EventKind.DECISION_RECORDED, now, opportunity_id=opp.id)
        await session.flush()

        match_id: uuid.UUID | None = None
        if both_interested(ParticipantState(p.state) for p in locked.parts):
            # `check_opportunities` already verified both accounts active and `can_connect`
            # moments ago in this same transaction.
            match_id = await _create_match(session, ctx, opp, now)
            if match_id is None:  # a match between these two already exists (safety net)
                await close_opportunity(
                    session, opp, CloseReason.INVALIDATED, now, invalid_reason="match_exists"
                )
                await session.commit()
                raise err.recommendation_unavailable()
        result = operations.store(
            session, account_id, operation_id, kind, own.id, key, own.state, match_id, now
        )
        await session.commit()
        return result

    return await operations.run_idempotent(session, attempt)


def _as_replay(result: OperationResult) -> OperationResult:
    """«Same decision already in force»: a 200 without changes (not a new recording)."""
    return OperationResult(
        operation_id=result.operation_id,
        kind=result.kind,
        recommendation_id=result.recommendation_id,
        state=result.state,
        match_id=result.match_id,
        match_status=result.match_status,
        recorded_at=result.recorded_at,
        replayed=True,
    )


async def _create_match(
    session: AsyncSession, ctx: ConnectionsContext, opp: OpportunityModel, now: datetime
) -> uuid.UUID | None:
    """The ONLY place a match is born (ADR 0020 §3). Returns the match id, or None when the pair
    of people already had one for ANOTHER opportunity (never recreated)."""
    inserted = await session.scalar(
        pg_insert(MatchModel)
        .values(
            id=uuid.uuid4(),
            account_low=opp.account_low,
            account_high=opp.account_high,
            pair_id=opp.pair_id,
            opportunity_id=opp.id,
            status="active",
            created_at=now,
            rules_version=ctx.policy.version,
        )
        .on_conflict_do_nothing()
        .returning(MatchModel.id)
    )
    if inserted is None:
        existing = await session.scalar(
            sa.select(MatchModel)
            .where(
                MatchModel.account_low == opp.account_low,
                MatchModel.account_high == opp.account_high,
            )
            .execution_options(populate_existing=True)
        )
        if existing is None or existing.opportunity_id != opp.id:
            return None
        inserted = existing.id
    else:
        emit(session, EventKind.MATCH_CREATED, now, opportunity_id=opp.id, match_id=inserted)
    opp.status = OpportunityStatus.MATCHED.value
    opp.matched_at = now
    if opp.pair_id is not None:
        await hooks.set_recommendation_lock(session, {opp.pair_id: PairLock.MATCHED.value})
    await session.flush()
    return inserted


# ------------------------------------------------------------------------------ revert
async def revert(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    recommendation_id: uuid.UUID,
    kind: RevertKind,
    operation_id: uuid.UUID,
    now: datetime,
) -> OperationResult:
    """undo / withdraw / recover: back to `pending` when `can_revert` allows (own state only)."""

    async def attempt() -> OperationResult:
        replay = await operations.replay_of(
            session, account_id, operation_id, kind.value, recommendation_id, kind.value
        )
        if replay is not None:
            await session.rollback()
            return replay
        locked, twin = await _lock(
            session,
            account_id,
            recommendation_id,
            (operation_id, kind.value, kind.value),
        )
        if twin is not None:
            return twin
        assert locked is not None  # noqa: S101
        opp, own = locked.opportunity, locked.own

        if opp.status == OpportunityStatus.MATCHED.value:
            match = await _match_of(session, opp.id)
            if match is None:
                raise err.recommendation_unavailable()
            raise err.already_matched(match.id)  # the connection is ended with «Finalizar»

        await _revalidate(session, ctx, opp, now)

        view = ParticipationView(
            state=ParticipantState(own.state),
            decided_at=own.decided_at,
            reversals=own.reversals,
            recoveries=own.recoveries,
            is_latest_decision=await _is_latest_decision(session, account_id, own),
        )
        verdict = can_revert(kind, view, now, ctx.policy)
        if not verdict.allowed:
            raise err.undo_not_allowed()

        own.state = ParticipantState.PENDING.value
        own.decided_at = None
        own.reversals += 1
        if verdict.counts_as_recovery:
            own.recoveries += 1
        own.updated_at = now
        await session.flush()
        result = operations.store(
            session,
            account_id,
            operation_id,
            kind.value,
            own.id,
            kind.value,
            own.state,
            None,
            now,
        )
        await session.commit()
        return result

    return await operations.run_idempotent(session, attempt)
