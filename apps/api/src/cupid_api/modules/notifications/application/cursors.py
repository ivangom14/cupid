"""Cursors of the capture sources and of the throttled chores (one locked row per source)."""

from datetime import datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.notifications.infrastructure.models import CursorModel


async def locked_cursor(
    session: AsyncSession,
    source: str,
    now: datetime,
    *,
    end_id: int | None = None,
) -> CursorModel:
    """The source's row, locked. A missing row (the migration creates them) starts at the END of
    the source (`end_id` / now): the past is never notified."""
    values: dict[str, object] = {"source": source, "floor_at": now, "position_at": now}
    if end_id is not None:
        values.update(position=end_id, floor_position=end_id)
    await session.execute(pg_insert(CursorModel).values(**values).on_conflict_do_nothing())
    return (
        await session.scalars(
            sa.select(CursorModel)
            .where(CursorModel.source == source)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()


async def due(session: AsyncSession, source: str, now: datetime, every: timedelta) -> bool:
    """True (and stamped) at most once every `every`, across instances."""
    created = await session.execute(
        pg_insert(CursorModel)
        .values(source=source, position_at=now)
        .on_conflict_do_nothing()
        .returning(CursorModel.source)
    )
    if created.first() is not None:
        return True
    cursor = (
        await session.scalars(
            sa.select(CursorModel)
            .where(CursorModel.source == source)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()
    if cursor.position_at is not None and now - cursor.position_at < every:
        return False
    cursor.position_at = now
    cursor.updated_at = now
    return True
