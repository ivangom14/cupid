"""Shared safety locks of the assignment/vote flow (Phase 8, ADR 0021 §5).

Taken BEFORE any row lock of the transaction (safety locks always go first)."""

import uuid

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.matchmaking.infrastructure.models import AssignmentModel, PairModel
from cupid_api.modules.safety.application import locks


async def lock_assignment_scope(
    session: AsyncSession, cupid_id: uuid.UUID, assignment_id: uuid.UUID
) -> None:
    """Shared safety locks of a vote/evaluation: Cupid, both members and every pairing among them,
    in one sorted pass (a concurrent block holds the exclusive ones: either it commits first and
    the vote sees it, or the vote commits first). Unknown/foreign assignment: only the Cupid."""
    row = (
        await session.execute(
            sa.select(PairModel.account_low, PairModel.account_high)
            .join(AssignmentModel, AssignmentModel.pair_id == PairModel.id)
            .where(
                AssignmentModel.id == assignment_id, AssignmentModel.cupid_account_id == cupid_id
            )
        )
    ).one_or_none()
    if row is None:
        await locks.lock_accounts(session, [cupid_id])
        return
    await locks.lock_scope(
        session,
        accounts=[cupid_id, row.account_low, row.account_high],
        pairs=[
            (cupid_id, row.account_low),
            (cupid_id, row.account_high),
            (row.account_low, row.account_high),
        ],
    )
