"""Session operations other modules may trigger (Phase 8): never exposes tokens or emails."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import AccountStatus
from cupid_api.modules.identity.infrastructure.models import AccountModel, AuthSessionModel
from cupid_api.modules.identity.infrastructure.repository import IdentityRepository


async def revoke_account_sessions(
    session: AsyncSession, account_id: uuid.UUID, reason: str, now: datetime
) -> int:
    """Revoke every live session of the account in the caller's transaction (no commit).

    Used by safety when a suspension starts: the next refresh fails and the person signs in
    again into a session whose permissions match the measure (ADR 0021 §5)."""
    return await IdentityRepository(session).revoke_sessions(account_id, reason, now)


async def session_started_at(session: AsyncSession, session_id: uuid.UUID) -> datetime | None:
    """When the sign-in behind this session happened (recent-authentication checks)."""
    row = await session.get(AuthSessionModel, session_id)
    return None if row is None else row.created_at


async def live_session_ids(
    session: AsyncSession, session_ids: set[uuid.UUID], now: datetime
) -> set[uuid.UUID]:
    """Which of these sessions are valid RIGHT NOW (not revoked, not past their absolute expiry,
    account active): one query. Used by the chat to check every destination before delivering."""
    if not session_ids:
        return set()
    rows = await session.execute(
        select(AuthSessionModel.id)
        .join(AccountModel, AccountModel.id == AuthSessionModel.account_id)
        .where(
            AuthSessionModel.id.in_(session_ids),
            AuthSessionModel.revoked_at.is_(None),
            AuthSessionModel.absolute_expires_at > now,
            AccountModel.status == AccountStatus.ACTIVE,
        )
    )
    return {row[0] for row in rows}
