"""Queries of the identity module (SQLAlchemy 2.0 async). Locks are explicit (`lock=True`)."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.signals import sessions_revoked_after_commit
from cupid_api.modules.identity.infrastructure.models import (
    AccountDeletionReceiptModel,
    AccountModel,
    AuthIdentityModel,
    AuthRefreshTokenModel,
    AuthSessionModel,
    ConsentRecordModel,
    EmailChallengeModel,
    OidcNonceModel,
    PasswordCredentialModel,
    PhoneChallengeModel,
    SecurityEventModel,
)


def _deletion_purpose(deletion: bool) -> ColumnElement[bool]:
    column = PhoneChallengeModel.purpose
    return column == "delete_account" if deletion else column != "delete_account"


class IdentityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    # ---- accounts
    async def account(self, account_id: uuid.UUID, *, lock: bool = False) -> AccountModel | None:
        stmt = select(AccountModel).where(AccountModel.id == account_id)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def account_by_email(self, email: str, *, lock: bool = False) -> AccountModel | None:
        stmt = select(AccountModel).where(
            AccountModel.email == email, AccountModel.deleted_at.is_(None)
        )
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def credential(self, account_id: uuid.UUID) -> PasswordCredentialModel | None:
        return await self.s.get(PasswordCredentialModel, account_id)

    async def identities(self, account_id: uuid.UUID) -> Sequence[AuthIdentityModel]:
        stmt = (
            select(AuthIdentityModel)
            .where(AuthIdentityModel.account_id == account_id)
            .order_by(AuthIdentityModel.created_at, AuthIdentityModel.provider)
        )
        return (await self.s.execute(stmt)).scalars().all()

    async def identity_by_subject(self, provider: str, subject: str) -> AuthIdentityModel | None:
        stmt = select(AuthIdentityModel).where(
            AuthIdentityModel.provider == provider, AuthIdentityModel.subject == subject
        )
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def identity_of(self, account_id: uuid.UUID, provider: str) -> AuthIdentityModel | None:
        stmt = select(AuthIdentityModel).where(
            AuthIdentityModel.account_id == account_id, AuthIdentityModel.provider == provider
        )
        return (await self.s.execute(stmt)).scalar_one_or_none()

    # ---- sessions and refresh tokens
    async def session(
        self, session_id: uuid.UUID, *, lock: bool = False
    ) -> AuthSessionModel | None:
        stmt = select(AuthSessionModel).where(AuthSessionModel.id == session_id)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def session_with_account(
        self, session_id: uuid.UUID
    ) -> tuple[AuthSessionModel, AccountModel] | None:
        stmt = (
            select(AuthSessionModel, AccountModel)
            .join(AccountModel, AccountModel.id == AuthSessionModel.account_id)
            .where(AuthSessionModel.id == session_id)
        )
        row = (await self.s.execute(stmt)).first()
        return None if row is None else (row[0], row[1])

    async def refresh_token(
        self, token_hash: bytes, *, fresh: bool = False
    ) -> AuthRefreshTokenModel | None:
        stmt = select(AuthRefreshTokenModel).where(AuthRefreshTokenModel.token_hash == token_hash)
        if fresh:
            stmt = stmt.execution_options(populate_existing=True)
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def active_sessions(
        self, account_id: uuid.UUID, now: datetime
    ) -> Sequence[AuthSessionModel]:
        stmt = (
            select(AuthSessionModel)
            .where(
                AuthSessionModel.account_id == account_id,
                AuthSessionModel.revoked_at.is_(None),
                AuthSessionModel.absolute_expires_at > now,
            )
            .order_by(AuthSessionModel.last_seen_at.desc(), AuthSessionModel.id)
        )
        return (await self.s.execute(stmt)).scalars().all()

    async def revoke_sessions(
        self,
        account_id: uuid.UUID,
        reason: str,
        now: datetime,
        *,
        except_session: uuid.UUID | None = None,
        only_session: uuid.UUID | None = None,
    ) -> int:
        stmt = (
            update(AuthSessionModel)
            .where(AuthSessionModel.account_id == account_id, AuthSessionModel.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason=reason)
        )
        if except_session is not None:
            stmt = stmt.where(AuthSessionModel.id != except_session)
        if only_session is not None:
            stmt = stmt.where(AuthSessionModel.id == only_session)
        result: Any = await self.s.execute(stmt)
        revoked = int(result.rowcount)
        if revoked:
            # Phase 9: live sockets of this account are revalidated right after the commit.
            sessions_revoked_after_commit(self.s, account_id)
        return revoked

    # ---- email challenges
    async def active_challenge(
        self, account_id: uuid.UUID, purpose: str, *, lock: bool = False
    ) -> EmailChallengeModel | None:
        stmt = select(EmailChallengeModel).where(
            EmailChallengeModel.account_id == account_id,
            EmailChallengeModel.purpose == purpose,
            EmailChallengeModel.consumed_at.is_(None),
        )
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def supersede_challenges(
        self, account_id: uuid.UUID, purpose: str, now: datetime
    ) -> None:
        await self.s.execute(
            update(EmailChallengeModel)
            .where(
                EmailChallengeModel.account_id == account_id,
                EmailChallengeModel.purpose == purpose,
                EmailChallengeModel.consumed_at.is_(None),
            )
            .values(consumed_at=now)
        )

    async def failed_code_window(
        self, account_id: uuid.UUID, purpose: str, since: datetime, source: str
    ) -> tuple[int, int]:
        """(failures from `source`, failures from any source) of `code_failed` events for the
        account/purpose since `since` (B-02: the owner is judged by their own source)."""
        from_source = SecurityEventModel.details["src"].astext == source
        stmt = select(func.count().filter(from_source), func.count()).where(
            SecurityEventModel.account_id == account_id,
            SecurityEventModel.event_type == "code_failed",
            SecurityEventModel.details["purpose"].astext == purpose,
            SecurityEventModel.created_at > since,
        )
        mine, total = (await self.s.execute(stmt)).one()
        return int(mine), int(total)

    # ---- phone (Phase 14B)
    async def account_by_phone(self, phone: str, *, lock: bool = False) -> AccountModel | None:
        stmt = select(AccountModel).where(
            AccountModel.phone == phone, AccountModel.deleted_at.is_(None)
        )
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def active_phone_challenge(
        self,
        purpose: str,
        phone_hash: bytes,
        account_id: uuid.UUID | None,
        *,
        lock: bool = False,
    ) -> PhoneChallengeModel | None:
        stmt = select(PhoneChallengeModel).where(
            PhoneChallengeModel.purpose == purpose,
            PhoneChallengeModel.consumed_at.is_(None),
        )
        if account_id is None:
            stmt = stmt.where(
                PhoneChallengeModel.phone_hash == phone_hash,
                PhoneChallengeModel.account_id.is_(None),
            )
        else:
            stmt = stmt.where(PhoneChallengeModel.account_id == account_id)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def supersede_phone_challenges(
        self, purpose: str, phone_hash: bytes, account_id: uuid.UUID | None, now: datetime
    ) -> None:
        stmt = update(PhoneChallengeModel).where(
            PhoneChallengeModel.purpose == purpose, PhoneChallengeModel.consumed_at.is_(None)
        )
        if account_id is None:
            stmt = stmt.where(
                PhoneChallengeModel.phone_hash == phone_hash,
                PhoneChallengeModel.account_id.is_(None),
            )
        else:
            stmt = stmt.where(PhoneChallengeModel.account_id == account_id)
        await self.s.execute(stmt.values(consumed_at=now))

    async def phone_sends_since(
        self, phone_hash: bytes, since: datetime, *, deletion: bool = False
    ) -> tuple[int, datetime | None]:
        """(codes sent to this number since `since`, time of the latest one).

        Deletion codes (Phase 15) are budgeted apart: they exist only for real accounts, so
        counting them in the sign-in budget would reveal which numbers have one."""
        stmt = select(func.count(), func.max(PhoneChallengeModel.created_at)).where(
            PhoneChallengeModel.phone_hash == phone_hash,
            PhoneChallengeModel.created_at > since,
            _deletion_purpose(deletion),
        )
        count, latest = (await self.s.execute(stmt)).one()
        return int(count), latest

    async def phone_sends_total_since(self, since: datetime) -> int:
        stmt = select(func.count()).where(PhoneChallengeModel.created_at > since)
        return int((await self.s.execute(stmt)).scalar_one())

    async def phone_failures_since(
        self, phone_hash: bytes, since: datetime, *, deletion: bool = False
    ) -> int:
        stmt = select(func.coalesce(func.sum(PhoneChallengeModel.attempts), 0)).where(
            PhoneChallengeModel.phone_hash == phone_hash,
            PhoneChallengeModel.created_at > since,
            _deletion_purpose(deletion),
        )
        return int((await self.s.execute(stmt)).scalar_one())

    # ---- nonces
    async def nonce_is_open(self, nonce_hash: bytes, now: datetime) -> bool:
        stmt = select(OidcNonceModel.id).where(
            OidcNonceModel.nonce_hash == nonce_hash,
            OidcNonceModel.consumed_at.is_(None),
            OidcNonceModel.expires_at > now,
        )
        return (await self.s.execute(stmt)).first() is not None

    async def consume_nonce(self, nonce_hash: bytes, now: datetime) -> bool:
        """Atomic single use: exactly one caller gets True."""
        stmt = (
            update(OidcNonceModel)
            .where(
                OidcNonceModel.nonce_hash == nonce_hash,
                OidcNonceModel.consumed_at.is_(None),
                OidcNonceModel.expires_at > now,
            )
            .values(consumed_at=now)
            .returning(OidcNonceModel.id)
        )
        return (await self.s.execute(stmt)).first() is not None

    # ---- consents
    async def latest_consents(self, account_id: uuid.UUID) -> Sequence[ConsentRecordModel]:
        stmt = (
            select(ConsentRecordModel)
            .where(ConsentRecordModel.account_id == account_id)
            .ext(distinct_on(ConsentRecordModel.kind))
            .order_by(ConsentRecordModel.kind, ConsentRecordModel.id.desc())
        )
        return (await self.s.execute(stmt)).scalars().all()

    async def consent_history(
        self, account_id: uuid.UUID, before_id: int | None, limit: int
    ) -> Sequence[ConsentRecordModel]:
        stmt = select(ConsentRecordModel).where(ConsentRecordModel.account_id == account_id)
        if before_id is not None:
            stmt = stmt.where(ConsentRecordModel.id < before_id)
        stmt = stmt.order_by(ConsentRecordModel.id.desc()).limit(limit)
        return (await self.s.execute(stmt)).scalars().all()

    # ---- deletion receipts (Phase 15)
    async def deletion_receipt(
        self, token_hash: bytes, now: datetime
    ) -> AccountDeletionReceiptModel | None:
        stmt = select(AccountDeletionReceiptModel).where(
            AccountDeletionReceiptModel.token_hash == token_hash,
            AccountDeletionReceiptModel.expires_at > now,
        )
        return (await self.s.execute(stmt)).scalar_one_or_none()

    # ---- events
    def add_event(
        self, event_type: str, account_id: uuid.UUID | None, now: datetime, **details: str | int
    ) -> None:
        self.s.add(
            SecurityEventModel(
                account_id=account_id, event_type=event_type, created_at=now, details=dict(details)
            )
        )

    # ---- erasure helpers
    async def delete_account_secrets(self, account_id: uuid.UUID) -> None:
        for model in (
            EmailChallengeModel,
            AuthIdentityModel,
            PasswordCredentialModel,
            PhoneChallengeModel,
        ):
            await self.s.execute(delete(model).where(model.account_id == account_id))
        await self.s.execute(
            delete(AuthRefreshTokenModel).where(
                AuthRefreshTokenModel.session_id.in_(
                    select(AuthSessionModel.id).where(AuthSessionModel.account_id == account_id)
                )
            )
        )
