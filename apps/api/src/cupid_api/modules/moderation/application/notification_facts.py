"""Read-only facts of moderation for the notifications module (Phase 12, contract 12 §2.2).

Ids, the measure kind, the appeal result and instants. Never reasons, statements, notes, report
contents, moderators or case data.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.moderation.infrastructure.models import ActionModel, AppealModel

_A = ActionModel
_P = AppealModel


@dataclass(frozen=True, slots=True)
class MeasureRow:
    action_id: uuid.UUID
    account_id: uuid.UUID
    kind: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AppealRow:
    appeal_id: uuid.UUID
    account_id: uuid.UUID
    status: str
    resolved_at: datetime


async def measures_after(
    session: AsyncSession,
    since: datetime,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
) -> list[MeasureRow]:
    """Measures created after `since`, keyset `(created_at, id)`."""
    stmt = (
        sa.select(_A.id, _A.account_id, _A.kind, _A.created_at)
        .where(_A.created_at > since, _A.account_id.is_not(None))
        .order_by(_A.created_at, _A.id)
        .limit(limit)
    )
    if after is not None:
        stmt = stmt.where(sa.tuple_(_A.created_at, _A.id) > sa.tuple_(*after))
    rows = (await session.execute(stmt)).all()
    return [MeasureRow(r.id, r.account_id, r.kind, r.created_at) for r in rows]


async def appeals_resolved_after(
    session: AsyncSession,
    since: datetime,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
) -> list[AppealRow]:
    """Appeals upheld or rejected after `since`, keyset `(resolved_at, id)`."""
    stmt = (
        sa.select(_P.id, _P.account_id, _P.status, _P.resolved_at)
        .where(
            _P.resolved_at > since,
            _P.status.in_(("upheld", "rejected")),
            _P.account_id.is_not(None),
        )
        .order_by(_P.resolved_at, _P.id)
        .limit(limit)
    )
    if after is not None:
        stmt = stmt.where(sa.tuple_(_P.resolved_at, _P.id) > sa.tuple_(*after))
    rows = (await session.execute(stmt)).all()
    return [AppealRow(r.id, r.account_id, r.status, r.resolved_at) for r in rows]
