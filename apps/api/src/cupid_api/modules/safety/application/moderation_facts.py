"""Read-only facts for the administrative account view (ADR 0035): counts only, never the
other people involved."""

import uuid
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.safety.infrastructure.models import UserBlockModel as B


@dataclass(frozen=True)
class BlockCounts:
    made: int  # blocks in force decided by the account
    received: int  # blocks in force against the account


async def block_counts(session: AsyncSession, account_id: uuid.UUID) -> BlockCounts:
    made = await session.scalar(
        sa.select(sa.func.count()).where(B.blocker_id == account_id, B.status == "active")
    )
    received = await session.scalar(
        sa.select(sa.func.count()).where(B.blocked_id == account_id, B.status == "active")
    )
    return BlockCounts(int(made or 0), int(received or 0))
