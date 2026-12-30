"""Management of controlled test accounts (Phase 14, ADR 0032). Operator use only (CLI/seed).

The ONLY way to create or take over a `*full@example.com` account. Same storage and hasher as any
other account (Argon2id credential, consents, sessions): there is no authentication bypass. The
account is verified on creation (its mailbox cannot receive mail) and flagged `is_test_account`,
which isolates its cohort. Refused wherever `Settings.test_accounts_allowed` is false (production
always; staging unless explicitly enabled).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.ports import PasswordHasher
from cupid_api.modules.identity.domain.email import parse_email
from cupid_api.modules.identity.domain.passwords import normalize_password, validate_password
from cupid_api.modules.identity.domain.test_accounts import is_test_account_email
from cupid_api.modules.identity.domain.vocabulary import AccountStatus
from cupid_api.modules.identity.infrastructure.models import (
    AccountModel,
    PasswordCredentialModel,
)
from cupid_api.modules.identity.infrastructure.repository import IdentityRepository


class TestAccountError(Exception):
    """Refused operation (environment, address outside the pattern, unknown account)."""


@dataclass(frozen=True)
class TestAccountRow:
    account_id: uuid.UUID
    email: str | None
    status: str
    verified: bool
    has_password: bool
    created_at: datetime


def _check_allowed(settings: Settings) -> None:
    if not settings.test_accounts_allowed:
        msg = (
            "controlled test accounts are disabled here (never in production; staging needs "
            "TEST_ACCOUNTS_ENABLED=true and its own TEST_ACCOUNT_PASSWORD)"
        )
        raise TestAccountError(msg)


def _check_address(raw: str) -> str:
    email = parse_email(raw)
    if not is_test_account_email(email):
        msg = "only addresses ending in 'full@example.com' can be controlled test accounts"
        raise TestAccountError(msg)
    return email


async def _hash(hasher: PasswordHasher, password: str, email: str) -> str:
    validate_password(password, email)
    return await hasher.hash(normalize_password(password))


async def ensure_test_account(
    session: AsyncSession,
    settings: Settings,
    hasher: PasswordHasher,
    raw_email: str,
    now: datetime,
    *,
    password: str | None = None,
) -> tuple[uuid.UUID, bool]:
    """Create (or adopt) the test account of `raw_email`. Returns (id, created).

    An existing account with that address keeps its id and data (no duplicates): it is flagged,
    verified and given the test password, and its sessions are revoked (an earlier unverified
    look-alike sign-up must not keep a session into the controlled account). Commits.
    """
    _check_allowed(settings)
    email = _check_address(raw_email)
    password_hash = await _hash(hasher, password or settings.test_accounts_password(), email)
    repo = IdentityRepository(session)
    account = await repo.account_by_email(email, lock=True)
    created = account is None
    if account is None:
        account = AccountModel(
            id=uuid.uuid4(),
            email=email,
            email_verified_at=now,
            is_test_account=True,
            created_at=now,
            updated_at=now,
        )
        session.add(account)
        await session.flush()
    else:
        if account.status == AccountStatus.DELETED:
            msg = "that account was deleted"
            raise TestAccountError(msg)
        account.is_test_account = True
        account.email_verified_at = account.email_verified_at or now
        account.updated_at = now
        await repo.revoke_sessions(account.id, "test_account_reset", now)
    await _set_password(session, account.id, password_hash, now)
    repo.add_event("test_account_ensured", account.id, now, by="operator")
    await session.commit()
    return account.id, created


async def reset_test_account_password(
    session: AsyncSession,
    settings: Settings,
    hasher: PasswordHasher,
    raw_email: str,
    now: datetime,
    *,
    password: str | None = None,
) -> uuid.UUID:
    """Set the test password again and close every session (the account must be flagged)."""
    _check_allowed(settings)
    email = _check_address(raw_email)
    repo = IdentityRepository(session)
    account = await repo.account_by_email(email, lock=True)
    if account is None or not account.is_test_account:
        msg = "no controlled test account with that address"
        raise TestAccountError(msg)
    password_hash = await _hash(hasher, password or settings.test_accounts_password(), email)
    await _set_password(session, account.id, password_hash, now)
    await repo.revoke_sessions(account.id, "test_account_reset", now)
    account.updated_at = now
    repo.add_event("test_account_password_reset", account.id, now, by="operator")
    await session.commit()
    return account.id


async def list_test_accounts(session: AsyncSession) -> list[TestAccountRow]:
    rows = await session.execute(
        select(AccountModel, PasswordCredentialModel.account_id)
        .outerjoin(PasswordCredentialModel, PasswordCredentialModel.account_id == AccountModel.id)
        .where(AccountModel.is_test_account.is_(True))
        .order_by(AccountModel.email)
    )
    return [
        TestAccountRow(
            account_id=a.id,
            email=a.email,
            status=a.status,
            verified=a.email_verified_at is not None,
            has_password=cred is not None,
            created_at=a.created_at,
        )
        for a, cred in rows.all()
    ]


async def _set_password(
    session: AsyncSession, account_id: uuid.UUID, password_hash: str, now: datetime
) -> None:
    credential = await session.get(PasswordCredentialModel, account_id)
    if credential is None:
        session.add(
            PasswordCredentialModel(
                account_id=account_id, password_hash=password_hash, created_at=now, updated_at=now
            )
        )
    else:
        credential.password_hash = password_hash
        credential.updated_at = now
    await session.flush()
