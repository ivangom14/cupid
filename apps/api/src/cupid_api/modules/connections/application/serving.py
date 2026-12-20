"""Serving of recommendation/match photos through signed URLs (ADR 0020 §7). OWNER: subagent B.

The endpoint has no authentication, so the signature shape and the time window are checked FIRST,
without the database. Then, on EVERY request, the database decides: the recommendation must still
be open and unexpired (or the match `active`), both accounts active, and the photo `ready` at that
position; the HMAC (bound to the photo id) is verified last. Every failure is the same `None`.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.media import MediaKind, MediaSide
from cupid_api.modules.connections.application.safety import can_connect
from cupid_api.modules.connections.domain.rules import MatchStatus, OpportunityStatus
from cupid_api.modules.connections.infrastructure.models import (
    MatchModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.photos.application.ports import ObjectStorage
from cupid_api.modules.photos.application.queries import read_ready_variant, ready_photo_id_at
from cupid_api.modules.profiles.domain.catalog import PhotoVariant
from cupid_api.modules.safety.domain.vocabulary import InteractionContext

_SIG_LENGTH = 64  # hex SHA-256


@dataclass(frozen=True, slots=True)
class ServedPhoto:
    data: bytes
    max_age: int


def _well_formed(ctx: ConnectionsContext, sig: str, exp: int, now: datetime) -> bool:
    if len(sig) != _SIG_LENGTH or not all(c in "0123456789abcdefABCDEF" for c in sig):
        return False
    return ctx.signer.in_window(exp, now)


async def _recommendation_target(
    session: AsyncSession, handle: uuid.UUID, now: datetime
) -> tuple[uuid.UUID, int | None] | None:
    """`(member whose photo is served, seconds until the opportunity expires)`, or None."""
    row = (
        await session.execute(
            sa.select(
                ParticipantModel.account_id,
                ParticipantModel.other_account_id,
                OpportunityModel.status,
                OpportunityModel.expires_at,
            )
            .join(OpportunityModel, OpportunityModel.id == ParticipantModel.opportunity_id)
            .where(ParticipantModel.id == handle)
        )
    ).one_or_none()
    if row is None or row.status != OpportunityStatus.OPEN.value or row.expires_at <= now:
        return None
    # Phase 8, on EVERY request: both accounts active, no block either way (a lifted block still
    # counts during its cool-down) and `discover` held by both. A URL signed before a block, a
    # restriction or a suspension stops serving at once.
    if not await can_connect(
        session, row.account_id, row.other_account_id, now, InteractionContext.RECOMMENDATION
    ):
        return None
    return row.other_account_id, max(0, int((row.expires_at - now).total_seconds()))


async def _match_target(
    session: AsyncSession, handle: uuid.UUID, side: MediaSide, now: datetime
) -> tuple[uuid.UUID, int | None] | None:
    row = (
        await session.execute(
            sa.select(MatchModel.account_low, MatchModel.account_high, MatchModel.status).where(
                MatchModel.id == handle
            )
        )
    ).one_or_none()
    if row is None or row.status != MatchStatus.ACTIVE.value:
        return None
    if not await can_connect(
        session, row.account_low, row.account_high, now, InteractionContext.MATCH_PHOTO
    ):
        return None
    return (row.account_low if side == MediaSide.LOW else row.account_high), None


async def serve_connection_photo(
    session: AsyncSession,
    ctx: ConnectionsContext,
    storage: ObjectStorage,
    *,
    kind: MediaKind,
    handle: uuid.UUID,
    side: MediaSide,
    position: int,
    variant: PhotoVariant,
    exp: int,
    sig: str,
    now: datetime,
) -> ServedPhoto | None:
    """Every failure is the same None (the router answers the same 404)."""
    if not _well_formed(ctx, sig, exp, now):
        return None
    if kind == MediaKind.RECOMMENDATIONS:
        if side != MediaSide.OTHER:
            return None
        target = await _recommendation_target(session, handle, now)
    else:
        if side == MediaSide.OTHER:
            return None
        target = await _match_target(session, handle, side, now)
    if target is None:
        return None
    member, remaining = target
    photo_id = await ready_photo_id_at(session, member, position)
    if photo_id is None:
        return None
    if not ctx.signer.verify(kind, handle, side, position, variant, photo_id, exp, sig, now):
        return None
    found = await read_ready_variant(session, storage, member, position, variant)
    if found is None or found[0] != photo_id:
        return None
    max_age = ctx.signer.max_age(exp, now)
    return ServedPhoto(found[1], max_age if remaining is None else min(max_age, remaining))
