"""Suspension-evasion guard (Phase 13, B-01; ADR 0028).

Problem: a suspended person could delete the account and sign up again with the same email (or
the same Apple/Google identity), getting a clean account without the suspension and without the
blocks other people had made.

Design (bound to the existing restriction model, no parallel moderation system):
- On account deletion, for every SUSPENSION in force on the account, store an irreversible
  identifier per sign-up identifier: HMAC-SHA-256 under a dedicated, versioned key of
  `cupii-evasion-v1|<kind>|<value>` (normalized email, or `provider:subject`). Never the value.
- Each guard references its restriction (FK `ON DELETE CASCADE` to `account_restrictions`, never to
  the account): the account stays a tombstone without personal data.
- Sign-up is refused while a guard matches AND its restriction is in force (status active,
  started, not ended). An expired or revoked suspension never blocks, whatever rows remain.
- Retention: temporary → `ends_at` + `evasion_retention_days` (PROVISIONAL 180 days, PENDING LEGAL
  REVIEW); permanent → no artificial date: kept while in force, released when revoked. Revocation
  releases at once (digest erased); the purge deletes released and expired rows.
- Key rotation: lookups try every configured version; new guards use the active one. A guard in
  force written with a version that is no longer configured makes start-up fail (never a silent
  loss of protection): keep old versions until their guards are released or expired.
- Ordinary blocks between users are NOT kept (they are erased on deletion as before): this is not
  a watch list, only the trace of a measure in force.
"""

import hashlib
import hmac
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, cast

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.facts import sign_up_identifiers
from cupid_api.modules.safety.application import locks
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind, RestrictionStatus
from cupid_api.modules.safety.infrastructure.models import (
    AccountRestrictionModel,
    EvasionGuardModel,
    EvasionKeyVersionModel,
)

logger = logging.getLogger("cupid_api.safety.evasion")

_R = AccountRestrictionModel
_G = EvasionGuardModel
_LABEL = "cupii-evasion-v1"


class EvasionKeyError(RuntimeError):
    """A guard still in force uses a key version that is not configured (refuse to start)."""


def digest(key: bytes, kind: str, value: str) -> bytes:
    """HMAC-SHA-256 of the canonical identifier (32 bytes). `value` is already normalized."""
    return hmac.new(key, f"{_LABEL}|{kind}|{value}".encode(), hashlib.sha256).digest()


def key_check_value(key: bytes) -> bytes:
    """Non-secret fingerprint of a key version (detects a reused name with another secret)."""
    return hmac.new(key, f"{_LABEL}|key-check".encode(), hashlib.sha256).digest()


def _in_force(now: datetime) -> sa.ColumnElement[bool]:
    return sa.and_(
        _R.kind == RestrictionKind.SUSPENSION.value,
        _R.status == RestrictionStatus.ACTIVE.value,
        _R.starts_at <= now,
        sa.or_(_R.ends_at.is_(None), _R.ends_at > now),
    )


async def guard_deleted_account(
    session: AsyncSession, settings: Settings, account_id: uuid.UUID, now: datetime
) -> int:
    """Store guards for the suspensions in force on an account being deleted (no commit).

    Runs inside identity's deletion transaction, BEFORE identity erases the email/identities. The
    safety advisory lock serialises with a suspension being applied or revoked concurrently.
    Accounts without a suspension in force get nothing.
    """
    await locks.lock_accounts(session, [account_id], shared=False)
    suspensions = (
        await session.execute(
            sa.select(_R.id, _R.ends_at).where(_R.account_id == account_id, _in_force(now))
        )
    ).all()
    if not suspensions:
        return 0
    identifiers = await sign_up_identifiers(session, account_id)
    if not identifiers:
        return 0
    version, keys = settings.evasion_keys()
    key = keys[version]
    await session.execute(
        postgresql.insert(EvasionKeyVersionModel)
        .values(version=version, check_value=key_check_value(key), created_at=now)
        .on_conflict_do_nothing(index_elements=["version"])
    )
    retention = timedelta(days=settings.evasion_retention_days)
    stored = 0
    for restriction_id, ends_at in suspensions:
        for kind, value in identifiers:
            stmt = (
                postgresql.insert(_G)
                .values(
                    id=uuid.uuid4(),
                    restriction_id=restriction_id,
                    identifier_kind=kind,
                    digest=digest(key, kind, value),
                    key_version=version,
                    status="active",
                    created_at=now,
                    expires_at=None if ends_at is None else ends_at + retention,
                )
                .on_conflict_do_nothing(constraint="uq_evasion_guards")
                .returning(_G.id)
            )
            stored += len((await session.execute(stmt)).scalars().all())
    logger.info("evasion guards stored", extra={"count": stored})
    return stored


async def refuses_sign_up(
    session: AsyncSession, settings: Settings, identifiers: list[tuple[str, str]], now: datetime
) -> bool:
    """True if any identifier matches a guard whose suspension is in force (every key version)."""
    if not identifiers:
        return False
    _, keys = settings.evasion_keys()
    pairs = [
        (version, digest(key, kind, value))
        for version, key in keys.items()
        for kind, value in identifiers
    ]
    stmt = (
        sa.select(sa.literal(1))
        .select_from(_G)
        .join(_R, _R.id == _G.restriction_id)
        .where(
            _G.status == "active",
            sa.tuple_(_G.key_version, _G.digest).in_(pairs),
            _in_force(now),
        )
        .limit(1)
    )
    return (await session.execute(stmt)).first() is not None


async def release_for_restriction(
    session: AsyncSession, restriction_id: uuid.UUID, now: datetime
) -> int:
    """A revoked suspension justifies nothing: erase the digests at once (keep the trace)."""
    result = await session.execute(
        sa.update(_G)
        .where(_G.restriction_id == restriction_id, _G.status == "active")
        .values(status="released", digest=None, released_at=now)
    )
    return int(cast(CursorResult[Any], result).rowcount or 0)


async def purge(session: AsyncSession, now: datetime, *, limit: int = 1000) -> int:
    """Delete released guards and those past their retention (no commit)."""
    ids = (
        sa.select(_G.id)
        .where(
            sa.or_(
                _G.status == "released",
                sa.and_(_G.expires_at.is_not(None), _G.expires_at <= now),
            )
        )
        .limit(limit)
        .scalar_subquery()
    )
    result = await session.execute(sa.delete(_G).where(_G.id.in_(ids)))
    return int(cast(CursorResult[Any], result).rowcount or 0)


async def check_key_versions(session: AsyncSession, settings: Settings, now: datetime) -> None:
    """Refuse to run if a guard still blocking uses a key version that is not configured, or if a
    configured version carries a different secret than the one it was first used with."""
    _, keys = settings.evasion_keys()
    rows = await session.execute(
        sa.select(_G.key_version)
        .join(_R, _R.id == _G.restriction_id)
        .where(_G.status == "active", _in_force(now))
        .distinct()
    )
    recorded: dict[str, bytes] = {
        version: check
        for version, check in (
            await session.execute(
                sa.select(EvasionKeyVersionModel.version, EvasionKeyVersionModel.check_value)
            )
        ).all()
    }
    wrong = sorted(
        v for v, key in keys.items() if v in recorded and recorded[v] != key_check_value(key)
    )
    if wrong:
        msg = "EVASION_HMAC_KEYS has a different secret for key versions: " + ", ".join(wrong)
        raise EvasionKeyError(msg)
    missing = sorted(set(rows.scalars().all()) - set(keys))
    if missing:
        msg = (
            "EVASION_HMAC_KEYS lacks key versions still needed by suspensions in force: "
            + ", ".join(missing)
        )
        raise EvasionKeyError(msg)


class SuspensionEvasionGuard:
    """Identity's `RegistrationGuard` adapter (registered by `install_safety`)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def refuses(
        self, session: AsyncSession, identifiers: list[tuple[str, str]], now: datetime
    ) -> bool:
        return await refuses_sign_up(session, self._settings, identifiers, now)
