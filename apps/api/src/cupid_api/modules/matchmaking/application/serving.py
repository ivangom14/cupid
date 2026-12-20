"""Serving of a pair member's photo through an assignment-bound signed URL (contract §4).

Every failure — bad/expired signature, unknown or closed or expired assignment, pair no longer
active, revision changed, inactive account, no ready photo at that position, missing file — is the
same `None` (the router answers the same 404), so nothing can be probed. This never serves a
photo of someone who is not a member of the assignment's pair.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import account_facts_many
from cupid_api.modules.matchmaking.application.assignment import slot_order
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.pairs import OPEN_STATUSES
from cupid_api.modules.matchmaking.infrastructure.models import AssignmentModel, PairModel
from cupid_api.modules.photos.application.ports import ObjectStorage
from cupid_api.modules.photos.application.queries import read_ready_variant, ready_photo_id_at
from cupid_api.modules.profiles.domain.catalog import PhotoVariant
from cupid_api.modules.safety.application.policy import authorize_cupid_members


@dataclass(frozen=True, slots=True)
class ServedPhoto:
    data: bytes
    max_age: int


async def serve_assignment_photo(
    session: AsyncSession,
    ctx: MatchmakingContext,
    storage: ObjectStorage,
    *,
    assignment_id: uuid.UUID,
    slot: str,
    position: int,
    variant: PhotoVariant,
    exp: int,
    sig: str,
    now: datetime,
) -> ServedPhoto | None:
    # Unauthenticated endpoint: reject what can never be valid BEFORE touching the database.
    if not _well_formed(sig, exp, now, ctx):
        return None
    row = (
        await session.execute(
            sa.select(
                AssignmentModel.status,
                AssignmentModel.expires_at,
                AssignmentModel.pair_revision,
                AssignmentModel.cupid_account_id,
                PairModel.status.label("pair_status"),
                PairModel.revision,
                PairModel.account_low,
                PairModel.account_high,
            )
            .join(PairModel, PairModel.id == AssignmentModel.pair_id)
            .where(AssignmentModel.id == assignment_id)
        )
    ).one_or_none()
    if (
        row is None
        or row.status not in OPEN_STATUSES
        or row.expires_at <= now
        or row.pair_status != "active"
        or row.revision != row.pair_revision
    ):
        return None
    first, second = slot_order(assignment_id, row.account_low, row.account_high)
    member = first if slot == "first" else second
    # Both the pair member whose photo is asked AND the Cupid it was assigned to must be active
    # (a disabled Cupid keeps no working URLs).
    facts_by_id = await account_facts_many(session, [member, row.cupid_account_id])
    for who in (member, row.cupid_account_id):
        facts = facts_by_id.get(who)
        if facts is None or not facts.active:
            return None
    # Phase 8: on EVERY request the Cupid must still be allowed to see this person (no block either
    # way, Cupid may evaluate, person discoverable): a URL signed before a block stops working.
    allowed = await authorize_cupid_members(session, row.cupid_account_id, [member], now)
    if not allowed.get(member):
        return None
    photo_id = await ready_photo_id_at(session, member, position)
    if photo_id is None:
        return None
    if not ctx.signer.verify(assignment_id, slot, position, variant, photo_id, exp, sig, now):
        return None
    found = await read_ready_variant(session, storage, member, position, variant)
    if found is None or found[0] != photo_id:
        return None
    return ServedPhoto(found[1], min(ctx.signer.max_age(exp, now), _remaining(row.expires_at, now)))


def _remaining(expires_at: datetime, now: datetime) -> int:
    return max(0, int((expires_at - now).total_seconds()))


_SIG_LENGTH = 64  # hex SHA-256


def _well_formed(sig: str, exp: int, now: datetime, ctx: MatchmakingContext) -> bool:
    """Cheap checks that need no database: signature shape and the expiry window."""
    if len(sig) != _SIG_LENGTH or not all(c in "0123456789abcdefABCDEF" for c in sig):
        return False
    return ctx.signer.in_window(exp, now)
