"""Resolution of client handles into the person behind them (shared by blocks and reports)."""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.safety.application.context import SafetyContext
from cupid_api.modules.safety.application.ports import ResolvedTarget, TargetRef
from cupid_api.modules.safety.domain.errors import target_not_found
from cupid_api.modules.safety.domain.vocabulary import TargetKind

INTERACTION_KINDS = frozenset(
    {TargetKind.ASSIGNMENT_MEMBER, TargetKind.RECOMMENDATION, TargetKind.MATCH}
)


def interaction_ref(ref: TargetRef) -> TargetRef:
    """For photo/profile targets, the interaction handle they are reached through."""
    if ref.kind in (TargetKind.PHOTO, TargetKind.PROFILE):
        if ref.via is None or ref.via not in INTERACTION_KINDS:
            raise target_not_found()
        return TargetRef(kind=ref.via, id=ref.id, side=ref.side)
    return ref


async def resolve_target(
    session: AsyncSession, ctx: SafetyContext, actor_id: uuid.UUID, ref: TargetRef, now: datetime
) -> ResolvedTarget:
    """The person behind `ref` for `actor_id`, or the uniform 404 (unknown, not the actor's, too
    old, reserved kind, the actor themself)."""
    base = interaction_ref(ref)
    resolver = ctx.resolvers.get(base.kind)
    if resolver is None:
        raise target_not_found()
    if base.kind is TargetKind.ASSIGNMENT_MEMBER and base.side not in ("a", "b"):
        raise target_not_found()
    resolved = await resolver.resolve(session, actor_id, base, now)
    if resolved is None or resolved.account_id == actor_id:
        raise target_not_found()
    return resolved


async def release_target(
    session: AsyncSession, ctx: SafetyContext, actor_id: uuid.UUID, ref: TargetRef, now: datetime
) -> None:
    """Safety exit from the interaction (no vote, no decision). Idempotent."""
    base = interaction_ref(ref)
    resolver = ctx.resolvers.get(base.kind)
    if resolver is not None:
        await resolver.release(session, actor_id, base, now)
