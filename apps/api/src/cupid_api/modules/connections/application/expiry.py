"""Expiry of open opportunities (ADR 0019 §6). OWNER: subagent A."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.revalidation import close_opportunity
from cupid_api.modules.connections.domain.rules import CloseReason
from cupid_api.modules.connections.infrastructure.models import OpportunityModel


async def expire_due(
    session: AsyncSession,
    ctx: ConnectionsContext,
    now: datetime,
    *,
    account_id: uuid.UUID | None = None,
    limit: int | None = None,
) -> int:
    """Close open opportunities with `expires_at <= now` (of one person, or a batch). Does not
    commit. Returns how many were closed.

    Rows another transaction holds (a decision in flight) are skipped, never waited for: they are
    closed by the next pass, or by the revalidation of that very request. `close_opportunity`
    turns `expired` into `declined` when a decline is in force (decline memory) and discards any
    pending interest."""
    stmt = (
        sa.select(OpportunityModel)
        .where(OpportunityModel.status == "open", OpportunityModel.expires_at <= now)
        .order_by(OpportunityModel.expires_at, OpportunityModel.id)
        .limit(limit if limit is not None else ctx.policy.expiry_batch)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if account_id is not None:
        stmt = stmt.where(
            sa.or_(
                OpportunityModel.account_low == account_id,
                OpportunityModel.account_high == account_id,
            )
        )
    closed = 0
    for opportunity in (await session.scalars(stmt)).all():
        if await close_opportunity(session, opportunity, CloseReason.EXPIRED, now) is not None:
            closed += 1
    return closed
