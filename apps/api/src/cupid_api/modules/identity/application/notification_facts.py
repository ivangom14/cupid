"""Read-only facts of identity for the notifications module (Phase 12, contract 12 §2.2).

Only ids, event type codes and instants: never emails, IPs, user agents, labels or tokens.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.sessions import live_session_ids
from cupid_api.modules.identity.domain.vocabulary import AccountStatus
from cupid_api.modules.identity.infrastructure.models import (
    AccountModel,
    AuthSessionModel,
    SecurityEventModel,
)

_E = SecurityEventModel


@dataclass(frozen=True, slots=True)
class SecurityEventRow:
    id: int
    account_id: uuid.UUID
    event_type: str
    created_at: datetime


async def security_events_after(
    session: AsyncSession,
    types: Collection[str],
    *,
    page_after: int,
    position: int,
    since: datetime,
    floor: int,
    limit: int,
) -> list[SecurityEventRow]:
    """Events of `types` with `id > position` OR `created_at > since`, never `id <= floor`,
    after `page_after`, ascending by id."""
    rows = await session.execute(
        sa.select(_E.id, _E.account_id, _E.event_type, _E.created_at)
        .where(
            _E.id > max(page_after, floor),
            sa.or_(_E.id > position, _E.created_at > since),
            _E.account_id.is_not(None),
            _E.event_type.in_(list(types)),
        )
        .order_by(_E.id)
        .limit(limit)
    )
    return [SecurityEventRow(r.id, r.account_id, r.event_type, r.created_at) for r in rows.all()]


async def latest_security_event_id(session: AsyncSession) -> int:
    return int(await session.scalar(sa.select(sa.func.coalesce(sa.func.max(_E.id), 0))) or 0)


async def had_session_before(session: AsyncSession, account_id: uuid.UUID, at: datetime) -> bool:
    """Whether the account already had ANOTHER session when the sign-in at `at` happened (the
    sign-in's own session is created at or just before `at`, hence two)."""
    rows = await session.scalars(
        sa.select(AuthSessionModel.id)
        .where(AuthSessionModel.account_id == account_id, AuthSessionModel.created_at <= at)
        .limit(2)
    )
    return len(rows.all()) >= 2


async def active_accounts(session: AsyncSession, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    wanted = list(set(ids))
    if not wanted:
        return set()
    rows = await session.scalars(
        sa.select(AccountModel.id).where(
            AccountModel.id.in_(wanted), AccountModel.status == AccountStatus.ACTIVE
        )
    )
    return set(rows.all())


async def lock_active_account(session: AsyncSession, account_id: uuid.UUID) -> bool:
    """`FOR SHARE` on the account row: a concurrent deletion waits until the caller commits (so
    it also erases what the caller creates). False if the account is not active."""
    status = await session.scalar(
        sa.select(AccountModel.status)
        .where(AccountModel.id == account_id)
        .with_for_update(read=True)
    )
    return bool(status == AccountStatus.ACTIVE)


async def active_session_ids(
    session: AsyncSession, ids: Collection[uuid.UUID], now: datetime, *, idle: timedelta
) -> set[uuid.UUID]:
    """Which sessions are valid right now: not revoked, not past their absolute expiry, account
    active AND seen within the idle limit (`refresh_idle_days`, as `list_sessions` and refresh
    do): an abandoned session can no longer refresh, so its device must stop receiving."""
    live = await live_session_ids(session, set(ids), now)
    if not live:
        return set()
    rows = await session.scalars(
        sa.select(AuthSessionModel.id).where(
            AuthSessionModel.id.in_(list(live)), AuthSessionModel.last_seen_at > now - idle
        )
    )
    return set(rows.all())
