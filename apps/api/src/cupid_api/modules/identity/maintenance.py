"""Operational use cases (CLI): disable/enable accounts and purge expired data."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import AccountStatus
from cupid_api.modules.identity.infrastructure.models import (
    AccountDeletionReceiptModel,
    AccountModel,
    AuthIdentityModel,
    AuthRefreshTokenModel,
    AuthSessionModel,
    EmailChallengeModel,
    OidcNonceModel,
    PhoneChallengeModel,
    SecurityEventModel,
)
from cupid_api.modules.identity.infrastructure.repository import IdentityRepository

UNVERIFIED_ACCOUNT_DAYS = 7
EVENT_RETENTION_DAYS = 180
REVOKED_SESSION_RETENTION_DAYS = 30


async def disable_account(session: AsyncSession, account_id: uuid.UUID, now: datetime) -> bool:
    """Disable and revoke every session. False if the account does not exist / is deleted."""
    if not await disable_in_transaction(session, account_id, now):
        return False
    await session.commit()
    return True


async def disable_in_transaction(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> bool:
    """`disable_account` inside the caller's transaction (no commit)."""
    repo = IdentityRepository(session)
    account = await repo.account(account_id, lock=True)
    if account is None or account.status == AccountStatus.DELETED:
        return False
    account.status = AccountStatus.DISABLED.value
    account.disabled_at = now
    account.updated_at = now
    await repo.revoke_sessions(account.id, "account_disabled", now)
    repo.add_event("account_disabled", account.id, now, by="operator")
    return True


async def enable_account(session: AsyncSession, account_id: uuid.UUID, now: datetime) -> bool:
    repo = IdentityRepository(session)
    account = await repo.account(account_id, lock=True)
    if account is None or account.status != AccountStatus.DISABLED:
        return False
    account.status = AccountStatus.ACTIVE.value
    account.disabled_at = None
    account.updated_at = now
    repo.add_event("account_enabled", account.id, now, by="operator")
    await session.commit()
    return True


async def purge(session: AsyncSession, now: datetime) -> dict[str, int]:
    """Delete expired challenges/nonces/tokens, stale unverified accounts and old events."""
    day_ago = now - timedelta(days=1)
    counts: dict[str, int] = {}

    async def run(name: str, stmt: object) -> None:
        result = await session.execute(stmt)  # type: ignore[call-overload]
        counts[name] = int(result.rowcount)

    await run(
        "email_challenges",
        delete(EmailChallengeModel).where(
            (EmailChallengeModel.expires_at < day_ago) | (EmailChallengeModel.consumed_at < day_ago)
        ),
    )
    await run(
        "phone_challenges",
        delete(PhoneChallengeModel).where(
            # Kept one day past expiry: the per-number daily caps are counted from these rows.
            (PhoneChallengeModel.expires_at < day_ago) | (PhoneChallengeModel.consumed_at < day_ago)
        ),
    )
    await run(
        "oidc_nonces",
        delete(OidcNonceModel).where(
            (OidcNonceModel.expires_at < day_ago) | (OidcNonceModel.consumed_at < day_ago)
        ),
    )
    await run(
        "refresh_tokens",
        delete(AuthRefreshTokenModel).where(AuthRefreshTokenModel.expires_at < day_ago),
    )
    await run(
        "sessions",
        delete(AuthSessionModel).where(
            (AuthSessionModel.absolute_expires_at < day_ago)
            | (AuthSessionModel.revoked_at < now - timedelta(days=REVOKED_SESSION_RETENTION_DAYS))
        ),
    )
    has_identity = select(AuthIdentityModel.id).where(
        AuthIdentityModel.account_id == AccountModel.id
    )
    await run(
        "unverified_accounts",
        delete(AccountModel).where(
            AccountModel.email_verified_at.is_(None),
            AccountModel.email.is_not(None),
            AccountModel.phone.is_(None),  # Phase 14B: a verified phone is a real way in
            AccountModel.status == AccountStatus.ACTIVE.value,
            AccountModel.created_at < now - timedelta(days=UNVERIFIED_ACCOUNT_DAYS),
            ~has_identity.exists(),
        ),
    )
    await run(
        "deletion_receipts",
        delete(AccountDeletionReceiptModel).where(AccountDeletionReceiptModel.expires_at <= now),
    )
    await run(
        "security_events",
        delete(SecurityEventModel).where(
            SecurityEventModel.created_at < now - timedelta(days=EVENT_RETENTION_DAYS)
        ),
    )
    await session.commit()
    return counts
