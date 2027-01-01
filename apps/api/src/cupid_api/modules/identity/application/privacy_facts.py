"""What identity holds about one account, for the data export (Phase 15, `privacy` module), plus
the confirmation gate of the export and the shared row cap of every `privacy_facts`.

Only the requester's own data. Never: password hash, token or code hashes, external subjects,
receipt hashes or the details of security events.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.application.service import REAUTH_WINDOW, AuthenticatedAccount
from cupid_api.modules.identity.domain.errors import AuthError, invalid_credentials, rate_limited
from cupid_api.modules.identity.domain.passwords import normalize_password
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode
from cupid_api.modules.identity.infrastructure.models import (
    AccountModel,
    AuthIdentityModel,
    AuthSessionModel,
    ConsentRecordModel,
    PasswordCredentialModel,
    SecurityEventModel,
)
from cupid_api.modules.identity.infrastructure.repository import IdentityRepository

# Most rows any single list of the export carries; beyond it the section says `truncated`.
SECTION_LIMIT = 10_000

SECURITY_EVENTS_WINDOW = timedelta(days=180)
EXPORTED_EVENT = "data_exported"
EXPORTS_PER_WINDOW = 3
EXPORT_WINDOW = timedelta(hours=24)
# Attempts (right or wrong) per account: a stolen access token must not allow password guessing.
_ATTEMPTS = 5
_ATTEMPTS_WINDOW_SECONDS = 900


async def capped(
    session: AsyncSession, stmt: sa.Select[*tuple[Any, ...]]
) -> tuple[list[Any], bool]:
    """Rows of `stmt` (ORM entities or tuples), at most `SECTION_LIMIT`, and whether more exist."""
    result = await session.execute(stmt.limit(SECTION_LIMIT + 1))
    single = len(stmt.column_descriptions) == 1
    rows = list(result.scalars().all() if single else result.all())
    return rows[:SECTION_LIMIT], len(rows) > SECTION_LIMIT


async def confirm_data_export(
    session: AsyncSession,
    container: IdentityContainer,
    auth: AuthenticatedAccount,
    password: str | None,
) -> None:
    """Same confirmation as account deletion, then at most 3 exports in 24 h (persistent).

    Holds a transaction-scoped advisory lock until the caller commits `record_data_export`, so
    concurrent requests cannot exceed the cap. Commits itself only when it refuses.
    """
    now = container.clock.now()
    account_id = auth.account.id
    retry = container.limiter.hit(
        f"data_export_attempt:{account_id}", _ATTEMPTS, _ATTEMPTS_WINDOW_SECONDS, now
    )
    if retry is not None:
        raise rate_limited(retry)
    await session.execute(
        sa.select(sa.func.pg_advisory_xact_lock(sa.func.hashtext(f"data-export:{account_id}")))
    )
    recent = (
        await session.scalars(
            sa.select(SecurityEventModel.created_at)
            .where(
                SecurityEventModel.account_id == account_id,
                SecurityEventModel.event_type == EXPORTED_EVENT,
                SecurityEventModel.created_at > now - EXPORT_WINDOW,
            )
            .order_by(SecurityEventModel.created_at.desc())
            .limit(EXPORTS_PER_WINDOW)
        )
    ).all()
    if len(recent) >= EXPORTS_PER_WINDOW:
        raise rate_limited(max(1, int((recent[-1] + EXPORT_WINDOW - now).total_seconds())))
    repo = IdentityRepository(session)
    credential = await repo.credential(account_id)
    if credential is not None:
        ok = password is not None and await container.hasher.verify(
            credential.password_hash, normalize_password(password)
        )
        if not ok:
            repo.add_event("data_export_failed", account_id, now)
            await session.commit()
            raise invalid_credentials()
    elif now - auth.session.created_at > REAUTH_WINDOW:
        raise AuthError(
            403,
            AuthErrorCode.REAUTHENTICATION_REQUIRED,
            "Sign in again before exporting your data.",
        )


def record_data_export(session: AsyncSession, account_id: uuid.UUID, now: datetime) -> None:
    """Security event without any content (the caller commits)."""
    IdentityRepository(session).add_event(EXPORTED_EVENT, account_id, now)


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    account = await session.get(AccountModel, account_id)
    assert account is not None  # noqa: S101 - the caller is authenticated
    has_password = await session.get(PasswordCredentialModel, account_id) is not None
    identities, cut_identities = await capped(
        session,
        sa.select(AuthIdentityModel)
        .where(AuthIdentityModel.account_id == account_id)
        .order_by(AuthIdentityModel.created_at),
    )
    sessions, cut_sessions = await capped(
        session,
        sa.select(AuthSessionModel)
        .where(AuthSessionModel.account_id == account_id)
        .order_by(AuthSessionModel.created_at.desc()),
    )
    consents, cut_consents = await capped(
        session,
        sa.select(ConsentRecordModel)
        .where(ConsentRecordModel.account_id == account_id)
        .order_by(ConsentRecordModel.id),
    )
    events, cut_events = await capped(
        session,
        sa.select(SecurityEventModel)
        .where(
            SecurityEventModel.account_id == account_id,
            SecurityEventModel.created_at > now - SECURITY_EVENTS_WINDOW,
        )
        .order_by(SecurityEventModel.id.desc()),
    )
    return {
        "account": {
            "id": account.id,
            "email": account.email,
            "emailVerifiedAt": account.email_verified_at,
            "phone": account.phone,
            "phoneVerifiedAt": account.phone_verified_at,
            "status": account.status,
            "birthDate": account.birth_date,
            "ageStatus": account.age_status,
            "ageDeclaredAt": account.age_declared_at,
            "ageRejectedAt": account.age_rejected_at,
            "createdAt": account.created_at,
            "updatedAt": account.updated_at,
        },
        "signInMethods": {
            "password": has_password,
            "providers": [{"provider": i.provider, "linkedAt": i.created_at} for i in identities],
        },
        "sessions": [
            {
                "clientType": s.client_type,
                "deviceLabel": s.device_label,
                "createdAt": s.created_at,
                "lastSeenAt": s.last_seen_at,
                "revokedAt": s.revoked_at,
            }
            for s in sessions
        ],
        "consents": [
            {
                "kind": c.kind,
                "version": c.version,
                "status": c.status,
                "recordedAt": c.recorded_at,
                "context": c.context,
            }
            for c in consents
        ],
        "securityEvents": [{"type": e.event_type, "createdAt": e.created_at} for e in events],
        "truncated": cut_identities or cut_sessions or cut_consents or cut_events,
    }
