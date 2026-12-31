"""Read-only account facts for other modules (profiles, photos). Contract §3.

The only way other modules learn about an account: no access to identity tables or models.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, exists, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain import documents
from cupid_api.modules.identity.domain.vocabulary import (
    AccountStatus,
    AgeStatus,
    ConsentKind,
    ConsentStatus,
)
from cupid_api.modules.identity.infrastructure.models import AccountModel, ConsentRecordModel
from cupid_api.modules.identity.infrastructure.repository import IdentityRepository


@dataclass(frozen=True)
class AccountFacts:
    account_id: uuid.UUID
    birth_date: date | None  # PRIVATE: the single source of truth for age
    age_status: AgeStatus
    status: AccountStatus
    # `sensitive_profile_data` accepted in its current document version and not withdrawn.
    sensitive_consent_granted: bool
    created_at: datetime | None = None  # account creation (Phase 6: `new_account` abuse signal)
    # Phase 14 (ADR 0032): controlled test account. Cohorts never mix (pairs, Cupido, ranking).
    test_account: bool = False

    @property
    def active(self) -> bool:
        return self.status == AccountStatus.ACTIVE


async def account_facts(session: AsyncSession, account_id: uuid.UUID) -> AccountFacts | None:
    repo = IdentityRepository(session)
    account = await repo.account(account_id)
    if account is None:
        return None
    granted = False
    current = documents.BY_KIND[ConsentKind.SENSITIVE_PROFILE_DATA].version
    for record in await repo.latest_consents(account_id):
        if record.kind == ConsentKind.SENSITIVE_PROFILE_DATA.value:
            granted = record.status == ConsentStatus.ACCEPTED.value and record.version == current
    return AccountFacts(
        account_id=account.id,
        birth_date=account.birth_date,
        age_status=AgeStatus(account.age_status),
        status=AccountStatus(account.status),
        sensitive_consent_granted=granted,
        created_at=account.created_at,
        test_account=account.is_test_account,
    )


async def account_facts_many(
    session: AsyncSession, account_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, AccountFacts]:
    """Batch form of `account_facts` (two queries for any number of accounts)."""
    ids = list(set(account_ids))
    if not ids:
        return {}
    accounts = (
        await session.execute(select(AccountModel).where(AccountModel.id.in_(ids)))
    ).scalars()
    by_id = {a.id: a for a in accounts}
    current = documents.BY_KIND[ConsentKind.SENSITIVE_PROFILE_DATA].version
    latest = (
        select(ConsentRecordModel.account_id, ConsentRecordModel.status, ConsentRecordModel.version)
        .where(
            ConsentRecordModel.account_id.in_(list(by_id)),
            ConsentRecordModel.kind == ConsentKind.SENSITIVE_PROFILE_DATA.value,
        )
        .ext(distinct_on(ConsentRecordModel.account_id))
        .order_by(ConsentRecordModel.account_id, ConsentRecordModel.id.desc())
    )
    granted = {
        row.account_id: row.status == ConsentStatus.ACCEPTED.value and row.version == current
        for row in (await session.execute(latest)).all()
    }
    return {
        account_id: AccountFacts(
            account_id=account.id,
            birth_date=account.birth_date,
            age_status=AgeStatus(account.age_status),
            status=AccountStatus(account.status),
            sensitive_consent_granted=granted.get(account_id, False),
            created_at=account.created_at,
            test_account=account.is_test_account,
        )
        for account_id, account in by_id.items()
    }


async def sign_up_identifiers(
    session: AsyncSession, account_id: uuid.UUID
) -> list[tuple[str, str]]:
    """Phase 13 (B-01): the identifiers a person could re-register with, for the safety module's
    suspension-evasion guard, read BEFORE identity erases them on deletion.

    `("email", <normalized email>)`, `("phone", <E.164>)` and
    `("oidc", "<provider>:<subject>")`. The safety module only
    keeps an HMAC of them (never the values) and only while a suspension justifies it.
    """
    from cupid_api.modules.identity.infrastructure.models import AuthIdentityModel

    out: list[tuple[str, str]] = []
    row = (
        await session.execute(
            select(AccountModel.email, AccountModel.phone).where(AccountModel.id == account_id)
        )
    ).one_or_none()
    email, phone = row if row is not None else (None, None)
    if email:
        out.append(("email", email))
    if phone:  # Phase 14B: a phone-only account re-registers with its number
        out.append(("phone", phone))
    rows = await session.execute(
        select(AuthIdentityModel.provider, AuthIdentityModel.subject).where(
            AuthIdentityModel.account_id == account_id
        )
    )
    out.extend(("oidc", oidc_identifier(provider, subject)) for provider, subject in rows.all())
    return out


def oidc_identifier(provider: str, subject: str) -> str:
    """Canonical form of an external identity for the evasion guard."""
    return f"{provider}:{subject}"


def test_account_ids() -> Select[Any]:
    """Ids of controlled test accounts, for set-based cohort filters (ADR 0032). Partial index
    `ix_accounts_test_accounts` keeps it small; embed with `IN` / `NOT IN`."""
    return select(AccountModel.id).where(AccountModel.is_test_account.is_(True))


def same_cohort(column: ColumnElement[uuid.UUID], account_id: uuid.UUID) -> ColumnElement[bool]:
    """SQL: the account in `column` belongs to the same cohort (test / real) as `account_id`."""
    return column.in_(test_account_ids()) == account_id_in_test_cohort(account_id)


def account_id_in_test_cohort(account_id: uuid.UUID) -> ColumnElement[bool]:
    return exists().where(AccountModel.id == account_id, AccountModel.is_test_account.is_(True))


def is_test_cohort_column(column: ColumnElement[uuid.UUID]) -> ColumnElement[bool]:
    """SQL: the account in `column` is a controlled test account."""
    return column.in_(test_account_ids())
