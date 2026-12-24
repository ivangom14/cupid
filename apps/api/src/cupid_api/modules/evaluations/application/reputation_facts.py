"""Read-only facts of evaluations for the reputation module (Phase 10, contract 10 §2.2)."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.evaluations.infrastructure.models import EvaluationModel

_V = EvaluationModel


async def cupids_invalidated_since(
    session: AsyncSession, at: datetime, limit: int
) -> list[tuple[uuid.UUID, datetime]]:
    """(Cupid, invalidation instant) of votes invalidated after `at`, oldest first. At most
    `limit`, plus the ties of the last instant so a timestamp cursor never skips rows."""
    stmt = sa.select(_V.cupid_account_id, _V.invalidated_at).where(_V.cupid_account_id.is_not(None))
    rows = [
        (r.cupid_account_id, r.invalidated_at)
        for r in (
            await session.execute(
                stmt.where(_V.invalidated_at > at).order_by(_V.invalidated_at, _V.id).limit(limit)
            )
        ).all()
    ]
    if len(rows) == limit:
        ties = await session.execute(stmt.where(_V.invalidated_at == rows[-1][1]))
        rows.extend((r.cupid_account_id, r.invalidated_at) for r in ties.all())
    return rows


async def fraud_invalidations(
    session: AsyncSession, cupid_id: uuid.UUID, *, since: datetime | None = None
) -> int:
    """Votes of the Cupid invalidated for confirmed fraud (at or after `since`, if given)."""
    stmt = (
        sa.select(sa.func.count())
        .select_from(_V)
        .where(_V.cupid_account_id == cupid_id, _V.invalid_reason == "fraud_confirmed")
    )
    if since is not None:
        stmt = stmt.where(_V.invalidated_at >= since)
    return int(await session.scalar(stmt) or 0)
