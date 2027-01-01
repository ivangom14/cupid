"""Administrative roles (ADR 0022 §9). Grants and revocations exist ONLY here, called by the
local CLI: there is no endpoint that grants anything, so nobody can self-grant from the panel.
Everything is audited (`actor_kind='cli'`) with ids and roles only (never e-mails or tokens)."""

import uuid
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import account_facts
from cupid_api.modules.moderation.application import audit
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from cupid_api.modules.moderation.infrastructure.models import AdminGrantModel as G
from cupid_api.modules.moderation.infrastructure.models import AdminMfaSessionModel


async def roles_of(session: AsyncSession, account_id: uuid.UUID) -> frozenset[str]:
    """Roles in force NOW (a query per request: a revocation cuts access immediately)."""
    rows = await session.scalars(
        sa.select(G.role).where(G.account_id == account_id, G.revoked_at.is_(None))
    )
    return frozenset(rows.all())


async def grant(
    session: AsyncSession,
    account_id: uuid.UUID,
    role: AdminRole,
    now: datetime,
    *,
    note: str | None = None,
) -> bool:
    """True if newly granted, False if the account already had the role. The account must exist
    and be active (never grants to a deleted or unknown account)."""
    facts = await account_facts(session, account_id)
    if facts is None or not facts.active:
        raise ValueError("unknown or inactive account")
    existing = await session.scalar(
        sa.select(G.id).where(
            G.account_id == account_id, G.role == role.value, G.revoked_at.is_(None)
        )
    )
    if existing is not None:
        return False
    session.add(
        G(account_id=account_id, role=role.value, granted_at=now, granted_via="cli", note=note)
    )
    await session.flush()
    await audit.append(
        session,
        now=now,
        action="grant.created",
        resource_kind="admin_grant",
        resource_id=account_id,
        actor_kind="cli",
        reason=(note or "")[:200] or None,
        after={"role": role.value},
    )
    return True


async def revoke(
    session: AsyncSession,
    account_id: uuid.UUID,
    role: AdminRole,
    now: datetime,
    *,
    note: str | None = None,
) -> bool:
    result = await session.execute(
        sa.update(G)
        .where(G.account_id == account_id, G.role == role.value, G.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    if not result.rowcount:  # type: ignore[attr-defined]
        return False
    await _drop_elevations(session, account_id)  # a role change ends every elevated session
    await audit.append(
        session,
        now=now,
        action="grant.revoked",
        resource_kind="admin_grant",
        resource_id=account_id,
        actor_kind="cli",
        reason=(note or "")[:200] or None,
        before={"role": role.value},
    )
    return True


async def revoke_all(session: AsyncSession, account_id: uuid.UUID, now: datetime) -> int:
    """Account deleted: every role ends with it (no audit lock here: identity's transaction)."""
    result = await session.execute(
        sa.update(G)
        .where(G.account_id == account_id, G.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await _drop_elevations(session, account_id)
    return int(result.rowcount)  # type: ignore[attr-defined]


async def _drop_elevations(session: AsyncSession, account_id: uuid.UUID) -> None:
    await session.execute(
        sa.delete(AdminMfaSessionModel).where(AdminMfaSessionModel.account_id == account_id)
    )


@dataclass(frozen=True)
class GrantRow:
    account_id: uuid.UUID
    role: str
    granted_at: datetime
    note: str | None


async def list_grants(session: AsyncSession) -> list[GrantRow]:
    rows = await session.execute(
        sa.select(G.account_id, G.role, G.granted_at, G.note)
        .where(G.revoked_at.is_(None))
        .order_by(G.granted_at, G.account_id)
    )
    return [GrantRow(*r) for r in rows.all()]


async def other_supervisors(session: AsyncSession, excluding: uuid.UUID) -> int:
    """Active supervisors other than `excluding` (appeal review needs a different person)."""
    return int(
        await session.scalar(
            sa.select(sa.func.count(sa.distinct(G.account_id))).where(
                G.role == AdminRole.SUPERVISOR.value,
                G.revoked_at.is_(None),
                G.account_id != excluding,
            )
        )
        or 0
    )
