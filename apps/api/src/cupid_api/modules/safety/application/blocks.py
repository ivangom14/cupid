"""Personal blocks (ADR 0021 §6): unilateral decision, bilateral protection.

- Only the authenticated account blocks/unblocks (identity from the token; target resolved from a
  handle the caller legitimately holds). No match is needed; a Cupido can block a pair member.
- Idempotent: an existing active block is returned as is (`created=False`). Concurrent requests
  are serialised by the exclusive pair lock and guarded by `uq_user_blocks_active`.
- Effects (listeners) run in the same transaction: pairs, assignments, opportunities and matches
  between the two accounts stop at commit. Historic votes are kept.
- Unblocking never restores anything and never touches the other person's block.
- Nothing is ever sent to the blocked person.
"""

import base64
import uuid
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.safety.application import locks
from cupid_api.modules.safety.application.context import SafetyContext
from cupid_api.modules.safety.application.events import emit
from cupid_api.modules.safety.application.ports import TargetRef
from cupid_api.modules.safety.application.targets import release_target, resolve_target
from cupid_api.modules.safety.domain.errors import block_not_found
from cupid_api.modules.safety.domain.vocabulary import (
    SAFETY_POLICY_VERSION,
    BlockSource,
    BlockStatus,
    SafetyEventKind,
)
from cupid_api.modules.safety.infrastructure.models import UserBlockModel

_B = UserBlockModel


@dataclass(frozen=True)
class BlockResult:
    block: UserBlockModel
    created: bool


async def block_account(
    session: AsyncSession,
    ctx: SafetyContext,
    blocker: uuid.UUID,
    blocked: uuid.UUID,
    source: BlockSource,
    now: datetime,
) -> BlockResult:
    """Block `blocked` (already resolved and authorised by the caller). Does not commit."""
    await locks.lock_interaction(session, blocker, blocked, shared=False)
    existing = (
        await session.execute(
            sa.select(_B).where(
                _B.blocker_id == blocker, _B.blocked_id == blocked, _B.status == "active"
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return BlockResult(existing, created=False)
    row = UserBlockModel(
        blocker_id=blocker,
        blocked_id=blocked,
        status=BlockStatus.ACTIVE.value,
        source=source.value,
        created_at=now,
        policy_version=SAFETY_POLICY_VERSION,
    )
    session.add(row)
    await session.flush()
    for listener in ctx.listeners:
        await listener.on_block(session, blocker, blocked, now)
    emit(session, SafetyEventKind.USER_BLOCKED, now, account_id=blocker, other_account_id=blocked)
    return BlockResult(row, created=True)


async def block_target(
    session: AsyncSession, ctx: SafetyContext, actor_id: uuid.UUID, ref: TargetRef, now: datetime
) -> BlockResult:
    """Resolve the handle, block, and leave the interaction (safety exit for Cupido pairs)."""
    target = await resolve_target(session, ctx, actor_id, ref, now)
    result = await block_account(session, ctx, actor_id, target.account_id, target.source, now)
    await release_target(session, ctx, actor_id, ref, now)
    return result


async def unblock(
    session: AsyncSession,
    ctx: SafetyContext,
    actor_id: uuid.UUID,
    block_id: uuid.UUID,
    now: datetime,
) -> None:
    """Lift one of MY active blocks. Unknown / not mine / already lifted ⇒ the same 404 except the
    idempotent replay of my own lifted block (204)."""
    row = await session.get(_B, block_id)
    if row is None or row.blocker_id != actor_id:
        raise block_not_found()
    if row.status == BlockStatus.LIFTED.value:
        return
    await locks.lock_interaction(session, row.blocker_id, row.blocked_id, shared=False)
    await session.refresh(row, with_for_update=True)
    if row.status == BlockStatus.LIFTED.value:
        return
    row.status = BlockStatus.LIFTED.value
    row.lifted_at = now
    for listener in ctx.listeners:
        await listener.on_unblock(session, row.blocker_id, row.blocked_id, now)
    emit(
        session,
        SafetyEventKind.USER_UNBLOCKED,
        now,
        account_id=row.blocker_id,
        other_account_id=row.blocked_id,
    )


def encode_cursor(at: datetime, block_id: uuid.UUID) -> str:
    raw = f"{at.isoformat()}|{block_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID] | None:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, block_id = raw.split("|", 1)
        return datetime.fromisoformat(at), uuid.UUID(block_id)
    except (ValueError, UnicodeDecodeError):
        return None


async def my_active_blocks(
    session: AsyncSession, actor_id: uuid.UUID, *, cursor: str | None, limit: int
) -> tuple[list[UserBlockModel], str | None]:
    """My ACTIVE blocks, newest first (cursor pagination). Never lists who blocked me."""
    stmt = sa.select(_B).where(_B.blocker_id == actor_id, _B.status == "active")
    if cursor:
        decoded = decode_cursor(cursor)
        if decoded is not None:
            at, last = decoded
            stmt = stmt.where(sa.tuple_(_B.created_at, _B.id) < sa.tuple_(at, last))
    rows = list(
        (await session.execute(stmt.order_by(_B.created_at.desc(), _B.id.desc()).limit(limit + 1)))
        .scalars()
        .all()
    )
    nxt = (
        encode_cursor(rows[limit - 1].created_at, rows[limit - 1].id) if len(rows) > limit else None
    )
    return rows[:limit], nxt
