"""Helpers of the safety tests: driving blocks and restrictions the way the API does."""

import uuid
from datetime import datetime, timedelta
from typing import Any

from cupid_api.modules.safety.application import blocks
from cupid_api.modules.safety.application.context import SafetyContext
from cupid_api.modules.safety.application.ports import TargetRef
from cupid_api.modules.safety.application.restrictions import (
    apply_restriction,
    reconcile_expired,
    revoke_restriction,
)
from cupid_api.modules.safety.domain.vocabulary import BlockSource, RestrictionKind, TargetKind
from tests.matchmaking.helpers import Bed


def safety_ctx(bed: Bed) -> SafetyContext:
    ctx: SafetyContext = bed.h.app.state.safety
    return ctx


async def block_by_account(
    bed: Bed, blocker: uuid.UUID, blocked: uuid.UUID, source: BlockSource = BlockSource.PROFILE
) -> Any:
    """Block through the application service (what the endpoint does after resolving a handle)."""
    async with bed.sm() as s:
        result = await blocks.block_account(s, safety_ctx(bed), blocker, blocked, source, bed.now)
        await s.commit()
        return result


async def block_handle(bed: Bed, actor: uuid.UUID, ref: TargetRef) -> Any:
    async with bed.sm() as s:
        result = await blocks.block_target(s, safety_ctx(bed), actor, ref, bed.now)
        await s.commit()
        return result


async def unblock(bed: Bed, actor: uuid.UUID, block_id: uuid.UUID) -> None:
    async with bed.sm() as s:
        await blocks.unblock(s, safety_ctx(bed), actor, block_id, bed.now)
        await s.commit()


async def restrict(
    bed: Bed,
    account: uuid.UUID,
    kind: RestrictionKind,
    *,
    hours: int | None = None,
    now: datetime | None = None,
) -> uuid.UUID:
    moment = now or bed.now
    async with bed.sm() as s:
        row = await apply_restriction(
            s,
            safety_ctx(bed),
            account,
            kind,
            moment,
            ends_at=moment + timedelta(hours=hours) if hours else None,
            origin_ref=None,
        )
        await s.commit()
        return row.id


async def lift(bed: Bed, restriction_id: uuid.UUID) -> bool:
    async with bed.sm() as s:
        done = await revoke_restriction(s, safety_ctx(bed), restriction_id, bed.now)
        await s.commit()
        return done


async def reconcile(bed: Bed) -> int:
    async with bed.sm() as s:
        done = await reconcile_expired(s, safety_ctx(bed), bed.now)
        await s.commit()
        return done


def rec_ref(rec_id: uuid.UUID) -> TargetRef:
    return TargetRef(kind=TargetKind.RECOMMENDATION, id=rec_id)


def match_ref(match_id: uuid.UUID) -> TargetRef:
    return TargetRef(kind=TargetKind.MATCH, id=match_id)


def block_body(kind: str, handle: uuid.UUID, **extra: Any) -> dict[str, Any]:
    return {"target": {"kind": kind, "id": str(handle), **extra}, "operationId": str(uuid.uuid4())}
