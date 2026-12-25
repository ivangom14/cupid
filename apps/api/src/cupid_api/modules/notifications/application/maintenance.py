"""Periodic chores (contract 12 §2.5 and ADR 0027 §11): devices whose session ended or that
stopped refreshing, and retention. Batched and safe to repeat."""

import uuid
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.identity.application import notification_facts as identity_facts
from cupid_api.modules.notifications.application.context import NotificationsContext
from cupid_api.modules.notifications.domain.catalog import NotificationCategory, NotificationKind
from cupid_api.modules.notifications.domain.devices import DeviceStatus
from cupid_api.modules.notifications.domain.policy import retention_of
from cupid_api.modules.notifications.infrastructure.models import (
    DeliveryModel,
    DeviceModel,
    NotificationEventModel,
    NotificationModel,
)

_V = DeviceModel
_E = NotificationEventModel
_D = DeliveryModel
_N = NotificationModel

CHUNK = 1000
# Their dedupe key means «once in a lifetime»: purging them would allow notifying again if the
# level is lost and reached again.
KEPT_KINDS = (
    NotificationKind.REPUTATION_LEVEL_UP.value,
    NotificationKind.REPUTATION_BADGE.value,
)


async def sign_out_devices(session: AsyncSession, now: datetime, idle: timedelta) -> int:
    """Active devices whose session is no longer valid stop receiving."""
    total = 0
    last: uuid.UUID | None = None
    while True:
        stmt = (
            sa.select(_V.id, _V.session_id)
            .where(_V.status == DeviceStatus.ACTIVE.value)
            .order_by(_V.id)
            .limit(CHUNK)
        )
        if last is not None:
            stmt = stmt.where(_V.id > last)
        rows = (await session.execute(stmt)).all()
        if not rows:
            return total
        live = await identity_facts.active_session_ids(
            session, {r.session_id for r in rows if r.session_id}, now, idle=idle
        )
        gone = [r for r in rows if r.session_id not in live]
        for r in gone:
            # Conditional on the session read: a re-registration committed meanwhile (new
            # session) must not be signed out (review C-06).
            result = await session.execute(
                sa.update(_V)
                .where(
                    _V.id == r.id,
                    _V.session_id.is_not_distinct_from(r.session_id),
                    _V.status == DeviceStatus.ACTIVE.value,
                )
                .values(status=DeviceStatus.SIGNED_OUT.value, updated_at=now)
            )
            total += int(result.rowcount)  # type: ignore[attr-defined]
        last = rows[-1].id


async def _count(session: AsyncSession, statement: Any) -> int:
    result = await session.execute(statement)
    return int(result.rowcount)  # type: ignore[attr-defined]


async def purge(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: NotificationsContext, now: datetime
) -> dict[str, int]:
    """Retention: notifications 180 days (account 365), events and deliveries 30, dead devices
    30. Returns how many rows of each were removed."""
    policy = ctx.policy
    out = {"notifications": 0, "events": 0, "deliveries": 0, "devices": 0}
    async with sessionmaker() as session:
        for category in NotificationCategory:
            out["notifications"] += await _count(
                session,
                sa.delete(_N).where(
                    _N.category == category.value,
                    _N.created_at < now - retention_of(category, policy),
                ),
            )
        out["deliveries"] = await _count(
            session,
            sa.delete(_D).where(
                _D.created_at < now - policy.delivery_retention,
                _D.status.not_in(("pending", "processing")),
            ),
        )
        out["events"] = await _count(
            session,
            sa.delete(_E).where(
                _E.status != "pending",
                _E.processed_at < now - policy.event_retention,
                _E.kind.not_in(KEPT_KINDS),
            ),
        )
        out["devices"] = await _count(
            session,
            sa.delete(_V).where(
                _V.status != DeviceStatus.ACTIVE.value,
                _V.updated_at < now - policy.dead_device_retention,
            ),
        )
        await session.commit()
    return out


async def maintain(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: NotificationsContext, now: datetime
) -> dict[str, int]:
    async with sessionmaker() as session:
        signed_out = await sign_out_devices(
            session, now, timedelta(days=ctx.settings.refresh_idle_days)
        )
        stale = await _count(
            session,
            sa.update(_V)
            .where(
                _V.status == DeviceStatus.ACTIVE.value,
                _V.last_seen_at < now - ctx.policy.device_stale_after,
            )
            .values(status=DeviceStatus.STALE.value, updated_at=now),
        )
        await session.commit()
    return {"signedOut": signed_out, "stale": stale, **(await purge(sessionmaker, ctx, now))}
