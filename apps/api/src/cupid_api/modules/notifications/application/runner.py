"""One tick of the module: capture, processing, send, receipts and chores."""

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.notifications.application.capture import capture
from cupid_api.modules.notifications.application.context import NotificationsContext
from cupid_api.modules.notifications.application.cursors import due
from cupid_api.modules.notifications.application.dispatch import check_receipts, dispatch_due
from cupid_api.modules.notifications.application.maintenance import maintain
from cupid_api.modules.notifications.application.processing import process_events

RECEIPTS_EVERY = timedelta(minutes=1)
MAINTENANCE_EVERY = timedelta(minutes=10)


async def _due(
    sessionmaker: async_sessionmaker[AsyncSession], source: str, now: datetime, every: timedelta
) -> bool:
    async with sessionmaker() as session:
        result = await due(session, source, now, every)
        await session.commit()
    return result


async def run_once(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: NotificationsContext, now: datetime
) -> dict[str, int]:
    """Safe to run from several instances at once. Returns counts only."""
    counts = {f"captured.{k}": v for k, v in (await capture(sessionmaker, ctx, now)).items()}
    counts.update(await process_events(sessionmaker, ctx, now))
    counts.update({f"push.{k}": v for k, v in (await dispatch_due(sessionmaker, ctx, now)).items()})
    if await _due(sessionmaker, "receipts", now, RECEIPTS_EVERY):
        counts.update(
            {f"receipts.{k}": v for k, v in (await check_receipts(sessionmaker, ctx, now)).items()}
        )
    if await _due(sessionmaker, "maintenance", now, MAINTENANCE_EVERY):
        counts.update(
            {f"chores.{k}": v for k, v in (await maintain(sessionmaker, ctx, now)).items()}
        )
    return counts
