"""Operations: aggregates and requeue of failed work. Never lists people, tokens or texts."""

from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.notifications.domain.devices import DeviceStatus
from cupid_api.modules.notifications.infrastructure.models import (
    DeliveryModel,
    DeviceModel,
    NotificationEventModel,
)

_E = NotificationEventModel
_D = DeliveryModel


async def _by(session: AsyncSession, column: Any, *where: Any) -> dict[str, int]:
    rows = await session.execute(
        sa.select(column, sa.func.count()).where(*where).group_by(column).order_by(column)
    )
    return {str(code or "unknown"): int(n) for code, n in rows.all()}


async def events_by_status(session: AsyncSession) -> dict[str, int]:
    return await _by(session, _E.status)


async def deliveries_by_status(session: AsyncSession) -> dict[str, int]:
    return await _by(session, _D.status)


async def failures(session: AsyncSession, now: datetime, hours: int = 24) -> dict[str, int]:
    """Error codes of failed / invalid-token deliveries in the last `hours`."""
    return await _by(
        session,
        _D.outcome,
        _D.status.in_(("failed", "invalid_token")),
        _D.finished_at > now - timedelta(hours=hours),
    )


async def failed_events(session: AsyncSession) -> int:
    return int(await session.scalar(sa.select(sa.func.count()).where(_E.status == "failed")) or 0)


async def oldest_pending_seconds(session: AsyncSession, now: datetime) -> int | None:
    oldest = await session.scalar(
        sa.select(sa.func.min(_E.created_at)).where(_E.status == "pending")
    )
    return None if oldest is None else max(0, int((now - oldest).total_seconds()))


async def active_devices(session: AsyncSession) -> int:
    return int(
        await session.scalar(
            sa.select(sa.func.count()).where(DeviceModel.status == DeviceStatus.ACTIVE.value)
        )
        or 0
    )


async def retry_events(session: AsyncSession, now: datetime, *, confirm: bool) -> int:
    """Requeue `failed` events (dry run without `confirm`)."""
    condition = _E.status == "failed"
    if not confirm:
        return int(await session.scalar(sa.select(sa.func.count()).where(condition)) or 0)
    result = await session.execute(
        sa.update(_E)
        .where(condition)
        .values(status="pending", outcome=None, attempts=0, next_attempt_at=now, processed_at=None)
    )
    return int(result.rowcount)  # type: ignore[attr-defined]


async def retry_deliveries(session: AsyncSession, now: datetime, *, confirm: bool) -> int:
    """Requeue `failed` deliveries that are still in time. Never `sent` or `accepted` ones."""
    condition = sa.and_(_D.status == "failed", _D.expires_at > now)
    if not confirm:
        return int(await session.scalar(sa.select(sa.func.count()).where(condition)) or 0)
    result = await session.execute(
        sa.update(_D)
        .where(condition)
        .values(
            status="pending",
            outcome=None,
            attempts=0,
            not_before=now,
            group_key=None,  # cannot collide with a newer pending push of the group
            claimed_at=None,
            sent_at=None,
            finished_at=None,
            ticket_id=None,
            receipt_checked_at=None,
        )
    )
    return int(result.rowcount)  # type: ignore[attr-defined]
