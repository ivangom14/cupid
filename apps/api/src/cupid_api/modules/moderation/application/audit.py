"""Administrative audit trail (ADR 0022 §10): append-only and SHA-256 hash-chained.

Appends are serialised with a transaction-level advisory lock so the chain has no forks, and they
must be the LAST database operation of a transaction (the lock is held until it ends: taking row
locks afterwards could deadlock). Entries hold ids and codes only: never passwords, tokens,
codes, secrets, photos, reporter identities or free private text. The chain protects against the
application and its operators, NOT against a database superuser.
"""

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.moderation.infrastructure.models import AuditLogModel as A

_LOCK = (40_008, 1)  # advisory lock key of the audit chain
MAX_REASON = 500


def _canonical(values: dict[str, Any]) -> bytes:
    return json.dumps(values, sort_keys=True, separators=(",", ":"), default=str).encode()


def compute_hash(prev_hash: str | None, body: dict[str, Any]) -> str:
    digest = hashlib.sha256()
    digest.update((prev_hash or "").encode())
    digest.update(b"\x00")
    digest.update(_canonical(body))
    return digest.hexdigest()


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def _body(row: A) -> dict[str, Any]:
    return {
        "occurredAt": _iso(row.occurred_at),
        "operationId": str(row.operation_id),
        "actorId": str(row.actor_id) if row.actor_id else None,
        "actorKind": row.actor_kind,
        "action": row.action,
        "resourceKind": row.resource_kind,
        "resourceId": row.resource_id,
        "caseId": str(row.case_id) if row.case_id else None,
        "reason": row.reason,
        "before": row.before,
        "after": row.after,
        "result": row.result,
        "correlationId": row.correlation_id,
    }


async def append(
    session: AsyncSession,
    *,
    now: datetime,
    action: str,
    resource_kind: str,
    actor_kind: str,
    actor_id: uuid.UUID | None = None,
    resource_id: str | uuid.UUID | None = None,
    case_id: uuid.UUID | None = None,
    reason: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    result: str = "ok",
    correlation_id: str | None = None,
    operation_id: uuid.UUID | None = None,
) -> int:
    """Add one entry to the chain (does not commit). Returns its id."""
    await session.execute(
        sa.text("SELECT pg_advisory_xact_lock(:a, :b)"), {"a": _LOCK[0], "b": _LOCK[1]}
    )
    prev = await session.scalar(sa.select(A.entry_hash).order_by(A.id.desc()).limit(1))
    row = A(
        occurred_at=now,
        operation_id=operation_id or uuid.uuid4(),
        actor_id=actor_id,
        actor_kind=actor_kind,
        action=action,
        resource_kind=resource_kind,
        resource_id=str(resource_id) if resource_id is not None else None,
        case_id=case_id,
        reason=reason[:MAX_REASON] if reason else None,
        before=before,
        after=after,
        result=result,
        correlation_id=correlation_id,
        prev_hash=prev,
        entry_hash="",
    )
    row.entry_hash = compute_hash(prev, _body(row))
    session.add(row)
    await session.flush()
    return row.id


@dataclass(frozen=True)
class ChainReport:
    entries: int
    ok: bool
    first_bad_id: int | None = None
    detail: str = ""


async def verify_chain(session: AsyncSession, *, batch: int = 1000) -> ChainReport:
    """Recompute every hash. The first remaining entry is the anchor (older ones may have been
    purged by the retention job): only its own hash and the links after it are verified."""
    last_id = 0
    prev: str | None = None
    count = 0
    first = True
    while True:
        rows = (
            (await session.execute(sa.select(A).where(A.id > last_id).order_by(A.id).limit(batch)))
            .scalars()
            .all()
        )
        if not rows:
            return ChainReport(count, True)
        for row in rows:
            if not first and row.prev_hash != prev:
                return ChainReport(count, False, row.id, "broken link")
            if compute_hash(row.prev_hash, _body(row)) != row.entry_hash:
                return ChainReport(count, False, row.id, "altered entry")
            prev = row.entry_hash
            first = False
            count += 1
            last_id = row.id


async def purge_expired(session: AsyncSession, before: datetime) -> int:
    """Retention purge of OLD entries (the only DELETE the trigger allows)."""
    await session.execute(sa.text("SET LOCAL cupid.audit_retention = 'on'"))
    result = await session.execute(sa.delete(A).where(A.occurred_at < before))
    return int(result.rowcount)  # type: ignore[attr-defined]
