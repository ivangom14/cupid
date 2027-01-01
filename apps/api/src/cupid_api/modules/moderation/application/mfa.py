"""Administrative TOTP (ADR 0034). The secret is stored encrypted (AES-256-GCM, key outside the
database); enrolment and reset exist ONLY in the local CLI. Nothing here logs codes or secrets.

Every attempt locks the factor row (`FOR UPDATE`), so replay protection, the failure counter and
one-time recovery codes are safe under concurrency. These functions never commit: the caller
commits (also after a failed attempt, so the counter persists)."""

import base64
import hmac
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import sqlalchemy as sa
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.facts import account_facts
from cupid_api.modules.moderation.application import audit, grants
from cupid_api.modules.moderation.domain import mfa as rules
from cupid_api.modules.moderation.domain.errors import mfa_not_enrolled, mfa_unavailable
from cupid_api.modules.moderation.infrastructure.models import (
    AdminMfaFactorModel as F,
)
from cupid_api.modules.moderation.infrastructure.models import (
    AdminMfaRecoveryCodeModel as C,
)
from cupid_api.modules.moderation.infrastructure.models import (
    AdminMfaSessionModel as S,
)
from cupid_api.modules.moderation.infrastructure.models import AuditLogModel

logger = logging.getLogger("cupid_api.moderation.mfa")


@dataclass(frozen=True)
class MfaState:
    enrolled: bool
    active: bool
    elevated: bool
    elevated_until: datetime | None


@dataclass(frozen=True)
class Outcome:
    ok: bool
    locked_seconds: int | None = None


@dataclass(frozen=True)
class Enrolment:
    """Shown once by the CLI and never stored in clear."""

    uri: str
    secret_base32: str
    recovery_codes: list[str]


@dataclass(frozen=True)
class FactorInfo:
    account_id: uuid.UUID
    status: str
    locked: bool


# ---------------------------------------------------------------- secret at rest
def _aad(account_id: uuid.UUID, key_version: str) -> bytes:
    return account_id.bytes + key_version.encode()


def encrypt_secret(settings: Settings, account_id: uuid.UUID, secret: bytes) -> tuple[bytes, str]:
    version, keys = settings.admin_mfa_keys()
    nonce = secrets.token_bytes(rules.NONCE_BYTES)
    sealed = AESGCM(keys[version]).encrypt(nonce, secret, _aad(account_id, version))
    return nonce + sealed, version


def decrypt_secret(settings: Settings, factor: F) -> bytes:
    """Fail closed: a missing key version or a tampered ciphertext never verifies."""
    _, keys = settings.admin_mfa_keys()
    key = keys.get(factor.key_version)
    if key is None:
        logger.error("admin mfa key version unavailable")
        raise mfa_unavailable()
    nonce, sealed = (
        factor.secret_ciphertext[: rules.NONCE_BYTES],
        factor.secret_ciphertext[rules.NONCE_BYTES :],
    )
    try:
        return AESGCM(key).decrypt(nonce, sealed, _aad(factor.account_id, factor.key_version))
    except InvalidTag:
        logger.error("admin mfa secret could not be decrypted")
        raise mfa_unavailable() from None


def totp_for(secret: bytes) -> TOTP:
    return TOTP(secret, rules.DIGITS, SHA1(), rules.STEP_SECONDS)  # noqa: S303 (RFC 6238)


def _matching_step(secret: bytes, code: str, now: datetime) -> int | None:
    current = int(now.timestamp()) // rules.STEP_SECONDS
    totp = totp_for(secret)
    found: int | None = None
    for step in range(current - rules.STEP_WINDOW, current + rules.STEP_WINDOW + 1):
        expected = totp.generate(step * rules.STEP_SECONDS)
        if hmac.compare_digest(expected, code.encode()):
            found = step
    return found


# ---------------------------------------------------------------- state
async def factor_status(session: AsyncSession, account_id: uuid.UUID) -> str | None:
    """`None` (not enrolled), `pending` or `active`."""
    return await session.scalar(sa.select(F.status).where(F.account_id == account_id))


async def elevated_until(
    session: AsyncSession,
    settings: Settings,
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    now: datetime,
) -> datetime | None:
    """End of the elevation of THIS sign-in session, or None when it is not elevated."""
    verified = await session.scalar(
        sa.select(S.verified_at).where(S.session_id == session_id, S.account_id == account_id)
    )
    if verified is None:
        return None
    until = verified + timedelta(hours=settings.admin_mfa_session_hours)
    return until if until > now else None


async def status(
    session: AsyncSession,
    settings: Settings,
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    now: datetime,
) -> MfaState:
    state = await factor_status(session, account_id)
    until = (
        await elevated_until(session, settings, account_id, session_id, now)
        if state == "active"
        else None
    )
    return MfaState(state is not None, state == "active", until is not None, until)


# ---------------------------------------------------------------- verification
async def _audit(
    session: AsyncSession,
    action: str,
    account_id: uuid.UUID,
    now: datetime,
    correlation_id: str | None,
    *,
    result: str = "ok",
) -> None:
    await audit.append(
        session,
        now=now,
        action=action,
        resource_kind="admin_mfa",
        resource_id=account_id,
        actor_kind="moderator",
        actor_id=account_id,
        result=result,
        correlation_id=correlation_id,
    )


async def _locked_factor(session: AsyncSession, account_id: uuid.UUID) -> F:
    factor = await session.get(F, account_id, with_for_update=True, populate_existing=True)
    if factor is None:
        raise mfa_not_enrolled()
    return factor


def _lock_seconds(factor: F, now: datetime) -> int | None:
    if factor.locked_until is None or factor.locked_until <= now:
        return None
    return max(1, int((factor.locked_until - now).total_seconds()))


async def _fail(
    session: AsyncSession, factor: F, now: datetime, correlation_id: str | None
) -> Outcome:
    factor.failed_attempts += 1
    locked: int | None = None
    if factor.failed_attempts >= rules.MAX_FAILURES:
        factor.failed_attempts = 0  # a fresh budget once the lock ends
        previous = await session.scalar(
            sa.select(sa.func.count())
            .select_from(AuditLogModel)
            .where(
                AuditLogModel.action == "mfa_locked",
                AuditLogModel.resource_kind == "admin_mfa",
                AuditLogModel.resource_id == str(factor.account_id),
                AuditLogModel.occurred_at > now - rules.LOCK_ESCALATION_WINDOW,
            )
        )
        duration = rules.lock_duration(int(previous or 0))
        factor.locked_until = now + duration
        locked = int(duration.total_seconds())
    await session.flush()
    action = "mfa_locked" if locked else "mfa_failed"
    await _audit(session, action, factor.account_id, now, correlation_id, result="denied")
    return Outcome(False, locked)


async def _succeed(session: AsyncSession, factor: F, session_id: uuid.UUID, now: datetime) -> None:
    factor.failed_attempts = 0
    factor.locked_until = None
    await session.execute(
        pg_insert(S)
        .values(session_id=session_id, account_id=factor.account_id, verified_at=now)
        .on_conflict_do_update(
            index_elements=[S.session_id],
            set_={"verified_at": now, "account_id": factor.account_id},
        )
    )
    await session.flush()


async def verify_totp(
    session: AsyncSession,
    settings: Settings,
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    code: str,
    now: datetime,
    *,
    correlation_id: str | None = None,
) -> Outcome:
    factor = await _locked_factor(session, account_id)
    wait = _lock_seconds(factor, now)
    if wait is not None:
        return Outcome(False, wait)
    normalized = rules.normalize_totp(code)
    step = None
    if normalized is not None:
        step = _matching_step(decrypt_secret(settings, factor), normalized, now)
    if step is None or (factor.last_used_step is not None and step <= factor.last_used_step):
        return await _fail(session, factor, now, correlation_id)
    factor.last_used_step = step
    if factor.status == "pending":
        factor.status = "active"
        factor.activated_at = now
    await _succeed(session, factor, session_id, now)
    await _audit(session, "mfa_verified", account_id, now, correlation_id)
    return Outcome(True)


async def verify_recovery(
    session: AsyncSession,
    settings: Settings,
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    code: str,
    now: datetime,
    *,
    correlation_id: str | None = None,
) -> Outcome:
    factor = await _locked_factor(session, account_id)
    wait = _lock_seconds(factor, now)
    if wait is not None:
        return Outcome(False, wait)
    used = None
    if factor.status == "active":  # a pending factor is activated with the authenticator only
        used = await session.scalar(
            sa.update(C)
            .where(
                C.account_id == account_id,
                C.code_hash == rules.recovery_hash(code),
                C.used_at.is_(None),
            )
            .values(used_at=now)
            .returning(C.id)
        )
    if used is None:
        return await _fail(session, factor, now, correlation_id)
    await _succeed(session, factor, session_id, now)
    await _audit(session, "mfa_recovery_used", account_id, now, correlation_id)
    return Outcome(True)


# ---------------------------------------------------------------- CLI only
async def _remove(session: AsyncSession, account_id: uuid.UUID) -> bool:
    await session.execute(sa.delete(S).where(S.account_id == account_id))
    await session.execute(sa.delete(C).where(C.account_id == account_id))
    result = await session.execute(sa.delete(F).where(F.account_id == account_id))
    return bool(result.rowcount)  # type: ignore[attr-defined]


async def _audit_cli(
    session: AsyncSession, action: str, account_id: uuid.UUID | None, now: datetime
) -> None:
    await audit.append(
        session,
        now=now,
        action=action,
        resource_kind="admin_mfa",
        resource_id=account_id,
        actor_kind="cli",
    )


async def enroll(
    session: AsyncSession, settings: Settings, account_id: uuid.UUID, now: datetime
) -> Enrolment:
    """Create or replace a `pending` factor for an active account with a role in force."""
    facts = await account_facts(session, account_id)
    if facts is None or not facts.active or not await grants.roles_of(session, account_id):
        raise ValueError("the account needs an active administrative role")
    await _remove(session, account_id)
    secret = secrets.token_bytes(rules.SECRET_BYTES)
    ciphertext, version = encrypt_secret(settings, account_id, secret)
    session.add(
        F(
            account_id=account_id,
            secret_ciphertext=ciphertext,
            key_version=version,
            status="pending",
            created_at=now,
        )
    )
    codes = [rules.new_recovery_code() for _ in range(rules.RECOVERY_CODES)]
    session.add_all(
        C(account_id=account_id, code_hash=rules.recovery_hash(c), created_at=now) for c in codes
    )
    await session.flush()
    uri = totp_for(secret).get_provisioning_uri(
        f"cupii-admin-{account_id.hex[:8]}",
        rules.ISSUER,  # never an e-mail in the label
    )
    await _audit_cli(session, "mfa_enrolled", account_id, now)
    return Enrolment(uri, base64.b32encode(secret).decode().rstrip("="), codes)


async def reset(session: AsyncSession, account_id: uuid.UUID, now: datetime) -> bool:
    """Delete the factor, its recovery codes and every elevated session."""
    removed = await _remove(session, account_id)
    await _audit_cli(session, "mfa_reset", account_id, now)
    return removed


async def factors(
    session: AsyncSession, now: datetime, account_id: uuid.UUID | None = None
) -> list[FactorInfo]:
    stmt = sa.select(F.account_id, F.status, F.locked_until).order_by(F.created_at, F.account_id)
    if account_id is not None:
        stmt = stmt.where(F.account_id == account_id)
    rows = (await session.execute(stmt)).all()
    await _audit_cli(session, "mfa_status_read", account_id, now)
    return [FactorInfo(a, s, until is not None and until > now) for a, s, until in rows]
