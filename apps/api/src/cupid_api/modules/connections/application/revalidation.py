"""Live revalidation and closing of shared opportunities (ADR 0019 §3-§4; contract 07 §3.3).

Run before generating, delivering, recording a decision, creating a match and serving photos.
The verdict NEVER depends on either participant's decision, so a refusal reveals nothing about
the other person's choice. Lock order: opportunity rows (sorted by id) -> participant rows ->
matchmaking pair rows. None of these functions commits.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.events import EventKind, emit
from cupid_api.modules.connections.application.safety import (
    DEFAULT_CONTEXT,
    ConnectVerdict,
    connect_verdicts,
)
from cupid_api.modules.connections.domain.rules import (
    CloseReason,
    OpportunityStatus,
    ParticipantState,
    close_reason,
    lock_after_close,
)
from cupid_api.modules.connections.infrastructure.models import (
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.evaluations.application.support_queries import cycle_support
from cupid_api.modules.matchmaking.application import connection_hooks as hooks
from cupid_api.modules.safety.domain.vocabulary import InteractionContext

# Transient: never closes the opportunity (D-01). Covers a disabled account AND a person under a
# `discover`/`contact`/suspension measure (Phase 8: the opportunity is paused, not closed).
ACCOUNT_INACTIVE = "account_inactive"


@dataclass(frozen=True, slots=True)
class OpportunityCheck:
    ok: bool
    # None when ok; otherwise `expired`, `not_open`, `pair_missing`, `pair_invalidated`,
    # `not_visible`, an incompatibility reason, `support_withdrawn` or `safety`.
    reason: str | None
    verdict: hooks.PairVerdict | None = None

    @property
    def expired(self) -> bool:
        return self.reason == "expired"


async def lock_opportunities(
    session: AsyncSession, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, OpportunityModel]:
    """`SELECT ... FOR UPDATE` of opportunity rows sorted by id (the module's first lock)."""
    wanted = sorted(set(ids))
    if not wanted:
        return {}
    rows = await session.scalars(
        sa.select(OpportunityModel)
        .where(OpportunityModel.id.in_(wanted))
        .order_by(OpportunityModel.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return {r.id: r for r in rows.all()}


async def participants_of(
    session: AsyncSession, opportunity_ids: Sequence[uuid.UUID], *, lock: bool = False
) -> dict[uuid.UUID, list[ParticipantModel]]:
    wanted = sorted(set(opportunity_ids))
    if not wanted:
        return {}
    stmt = (
        sa.select(ParticipantModel)
        .where(ParticipantModel.opportunity_id.in_(wanted))
        .order_by(ParticipantModel.opportunity_id, ParticipantModel.account_id)
        .execution_options(populate_existing=True)
    )
    if lock:
        stmt = stmt.with_for_update()
    out: dict[uuid.UUID, list[ParticipantModel]] = {oid: [] for oid in wanted}
    for row in (await session.scalars(stmt)).all():
        out[row.opportunity_id].append(row)
    return out


async def check_opportunities(
    session: AsyncSession,
    ctx: ConnectionsContext,
    opportunities: Sequence[OpportunityModel],
    now: datetime,
    contexts: Sequence[InteractionContext] = (DEFAULT_CONTEXT,),
) -> dict[uuid.UUID, OpportunityCheck]:
    """Verdict per opportunity, in a fixed number of queries (no N+1). `contexts` are the safety
    contexts that must ALL allow the pair (deliveries: recommendation; decisions: also decision)."""
    out: dict[uuid.UUID, OpportunityCheck] = {}
    live: list[OpportunityModel] = []
    for opp in opportunities:
        if opp.status != OpportunityStatus.OPEN.value:
            out[opp.id] = OpportunityCheck(False, "not_open")
        elif opp.expires_at <= now:
            out[opp.id] = OpportunityCheck(False, "expired")
        elif opp.pair_id is None:
            out[opp.id] = OpportunityCheck(False, "pair_missing")
        else:
            live.append(opp)
    if not live:
        return out
    pair_ids = [o.pair_id for o in live if o.pair_id is not None]
    verdicts = await hooks.validate_pairs(session, pair_ids, now.date(), now)
    support = await cycle_support(session, [(o.pair_id, o.cycle) for o in live if o.pair_id])
    safety = await connect_verdicts(
        session, [(o.account_low, o.account_high) for o in live], now, contexts
    )
    for opp in live:
        assert opp.pair_id is not None  # noqa: S101 - filtered above
        verdict = verdicts[opp.pair_id]
        cycle = support.get((opp.pair_id, opp.cycle))
        refusal = safety[(opp.account_low, opp.account_high)]
        if refusal is ConnectVerdict.BLOCKED:
            out[opp.id] = OpportunityCheck(False, "safety")  # permanent: the caller closes it
        elif refusal is not ConnectVerdict.OK:
            out[opp.id] = OpportunityCheck(False, ACCOUNT_INACTIVE)  # transient: paused
        elif not verdict.ok:
            out[opp.id] = OpportunityCheck(False, verdict.reason)
        elif cycle is None or cycle.support_state != "supported":
            out[opp.id] = OpportunityCheck(False, "support_withdrawn")
        else:
            out[opp.id] = OpportunityCheck(True, None, verdict)
    return out


async def close_opportunity(
    session: AsyncSession,
    opportunity: OpportunityModel,
    base: CloseReason,
    now: datetime,
    *,
    invalid_reason: str | None = None,
) -> CloseReason | None:
    """Close an OPEN opportunity the caller has LOCKED. `expired`/`invalidated` become `declined`
    when a decline is in force; the pair lock keeps only the decline memory. Pending interests
    are discarded (never reused). Returns the final reason, or None if it was not open."""
    if opportunity.status != OpportunityStatus.OPEN.value:
        return None
    parts = (await participants_of(session, [opportunity.id], lock=True))[opportunity.id]
    reason = close_reason(base, [ParticipantState(p.state) for p in parts])
    opportunity.status = OpportunityStatus.CLOSED.value
    opportunity.close_reason = reason.value
    opportunity.invalid_reason = invalid_reason[:60] if invalid_reason else None
    opportunity.closed_at = now
    if opportunity.pair_id is not None:
        lock = lock_after_close(reason)
        await hooks.set_recommendation_lock(
            session, {opportunity.pair_id: lock.value if lock else None}
        )
    emit(
        session,
        EventKind.RECOMMENDATION_EXPIRED
        if base == CloseReason.EXPIRED
        else EventKind.RECOMMENDATION_INVALIDATED,
        now,
        opportunity_id=opportunity.id,
    )
    await session.flush()
    return reason


async def close_failed(
    session: AsyncSession,
    checks: dict[uuid.UUID, OpportunityCheck],
    locked: dict[uuid.UUID, OpportunityModel],
    now: datetime,
) -> int:
    """Close every LOCKED open opportunity whose check failed (expired or invalidated)."""
    closed = 0
    for opp_id in sorted(checks):
        check = checks[opp_id]
        opp = locked.get(opp_id)
        if check.ok or opp is None or check.reason in ("not_open", ACCOUNT_INACTIVE):
            continue
        base = CloseReason.EXPIRED if check.expired else CloseReason.INVALIDATED
        if await close_opportunity(session, opp, base, now, invalid_reason=check.reason):
            closed += 1
    return closed
