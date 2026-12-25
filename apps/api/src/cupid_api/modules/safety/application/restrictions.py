"""Account restrictions (ADR 0021 §5). Written only by moderation (through these functions) and
by reconcile. Several restrictions coexist; the effective state is their union.

- `apply_restriction` / `revoke_restriction` take the EXCLUSIVE account lock, write, run the
  listeners (same transaction) and emit an event. A suspension revokes every session.
- Expiry needs no job: readers compare `ends_at` with `now`. `reconcile_expired` only does the
  bookkeeping (`status='expired'`) and re-runs the listeners so other modules restore what is
  restorable (e.g. the candidate index); it never reactivates anything another measure still
  blocks, and it never restores removed content.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.sessions import revoke_account_sessions
from cupid_api.modules.safety.application import locks
from cupid_api.modules.safety.application.context import SafetyContext
from cupid_api.modules.safety.application.evasion import release_for_restriction
from cupid_api.modules.safety.application.events import emit
from cupid_api.modules.safety.application.policy import safety_of
from cupid_api.modules.safety.domain.vocabulary import (
    SAFETY_POLICY_VERSION,
    RestrictionKind,
    RestrictionStatus,
    SafetyEventKind,
)
from cupid_api.modules.safety.infrastructure.models import AccountRestrictionModel

_R = AccountRestrictionModel


async def _notify(
    session: AsyncSession, ctx: SafetyContext, account_id: uuid.UUID, now: datetime
) -> None:
    state = await safety_of(session, account_id, now)
    for listener in ctx.listeners:
        await listener.on_restriction_changed(session, account_id, state, now)


async def apply_restriction(
    session: AsyncSession,
    ctx: SafetyContext,
    account_id: uuid.UUID,
    kind: RestrictionKind,
    now: datetime,
    *,
    ends_at: datetime | None,
    origin_ref: uuid.UUID | None,
    preventive: bool = False,
) -> AccountRestrictionModel:
    """Start a restriction now (does not commit)."""
    await locks.lock_accounts(session, [account_id], shared=False)
    row = AccountRestrictionModel(
        account_id=account_id,
        kind=kind.value,
        status=RestrictionStatus.ACTIVE.value,
        starts_at=now,
        ends_at=ends_at,
        origin_ref=origin_ref,
        preventive=preventive,
        policy_version=SAFETY_POLICY_VERSION,
        created_at=now,
        settled_at=now,
    )
    session.add(row)
    await session.flush()
    if kind is RestrictionKind.SUSPENSION:
        await revoke_account_sessions(session, account_id, "account_suspended", now)
    await _notify(session, ctx, account_id, now)
    emit(
        session, SafetyEventKind.RESTRICTION_APPLIED, now, account_id=account_id, subject_id=row.id
    )
    return row


async def revoke_restriction(
    session: AsyncSession, ctx: SafetyContext, restriction_id: uuid.UUID, now: datetime
) -> bool:
    """Lift a restriction early (authorised moderator / upheld appeal). False if already gone."""
    row = await session.get(_R, restriction_id)
    if row is None:
        return False
    await locks.lock_accounts(session, [row.account_id], shared=False)
    await session.refresh(row, with_for_update=True)
    if row.status != RestrictionStatus.ACTIVE.value:
        return False
    row.status = RestrictionStatus.REVOKED.value
    row.revoked_at = now
    row.settled_at = now
    # B-01: a revoked suspension no longer justifies keeping the evasion identifier.
    await release_for_restriction(session, row.id, now)
    await _notify(session, ctx, row.account_id, now)
    emit(
        session,
        SafetyEventKind.RESTRICTION_REVOKED,
        now,
        account_id=row.account_id,
        subject_id=row.id,
    )
    return True


async def reconcile_expired(
    session: AsyncSession, ctx: SafetyContext, now: datetime, *, limit: int = 200
) -> int:
    """Mark due restrictions `expired` and re-run effects, one account at a time (no commit)."""
    due = (
        await session.execute(
            sa.select(_R.id, _R.account_id)
            .where(_R.status == "active", _R.ends_at.is_not(None), _R.ends_at <= now)
            .order_by(_R.ends_at)
            .limit(limit)
        )
    ).all()
    done = 0
    for restriction_id, account_id in due:
        await locks.lock_accounts(session, [account_id], shared=False)
        row = await session.get(_R, restriction_id, with_for_update=True)
        if row is None or row.status != "active" or row.ends_at is None or row.ends_at > now:
            continue
        row.status = RestrictionStatus.EXPIRED.value
        row.settled_at = now
        await _notify(session, ctx, account_id, now)
        emit(
            session,
            SafetyEventKind.RESTRICTION_EXPIRED,
            now,
            account_id=account_id,
            subject_id=row.id,
        )
        done += 1
    return done


async def restrictions_of(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> list[AccountRestrictionModel]:
    """Restrictions in force on the account (its own measures view)."""
    rows = await session.execute(
        sa.select(_R)
        .where(
            _R.account_id == account_id,
            _R.status == "active",
            _R.starts_at <= now,
            sa.or_(_R.ends_at.is_(None), _R.ends_at > now),
        )
        .order_by(_R.starts_at)
    )
    return list(rows.scalars().all())
