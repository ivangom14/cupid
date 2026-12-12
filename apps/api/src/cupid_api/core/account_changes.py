"""Hub of account changes (Phase 5, contract §3.3): decouples producers from consumers.

`ProfileService` and `PhotoService` publish AFTER writing and BEFORE committing, inside the caller's
transaction; consumers (matchmaking's candidate index) register as listeners at start-up. The hub
lives in `app.state.account_changes`. Core has no knowledge of any module (no circular imports).

A listener runs in the producer's transaction: it must not commit and must be idempotent. If it
raises, the producer's transaction fails with it (the index never silently diverges).
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

AccountChangeListener = Callable[[AsyncSession, UUID, str], Awaitable[None]]


@dataclass
class AccountChangeHub:
    listeners: list[AccountChangeListener] = field(default_factory=list)

    async def publish(self, session: AsyncSession, account_id: UUID, reason: str) -> None:
        """`reason`: a short, non-personal tag («profile», «roles», «preferences», «photos»)."""
        for listener in self.listeners:
            await listener(session, account_id, reason)
