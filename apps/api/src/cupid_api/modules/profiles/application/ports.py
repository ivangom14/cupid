"""Ports of the profiles use cases."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class PhotoRef:
    """A ready photo as profiles needs it (Phase 4 contract §7)."""

    id: UUID
    position: int
    width: int
    height: int
    url: str
    crop: tuple[float, float, float, float] | None


class PhotoDirectory(Protocol):
    """Read-only view of the photos module (the only coupling profiles -> photos)."""

    async def count_ready(self, session: AsyncSession, account_id: UUID) -> int: ...

    async def summaries(
        self, session: AsyncSession, account_id: UUID, now: datetime
    ) -> list[PhotoRef]: ...
