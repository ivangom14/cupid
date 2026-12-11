"""Read-only account facts for other modules (profiles, photos). Contract §3.

The only way other modules learn about an account: no access to identity tables or models.
"""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain import documents
from cupid_api.modules.identity.domain.vocabulary import (
    AccountStatus,
    AgeStatus,
    ConsentKind,
    ConsentStatus,
)
from cupid_api.modules.identity.infrastructure.repository import IdentityRepository


@dataclass(frozen=True)
class AccountFacts:
    account_id: uuid.UUID
    birth_date: date | None  # PRIVATE: the single source of truth for age
    age_status: AgeStatus
    status: AccountStatus
    # `sensitive_profile_data` accepted in its current document version and not withdrawn.
    sensitive_consent_granted: bool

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
    )
