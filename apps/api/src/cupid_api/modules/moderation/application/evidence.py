"""Evidence access (ADR 0022 §6): permission + audit on every read; photos are served with
`no-store` by the route and are never loaded automatically."""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.moderation.application import audit
from cupid_api.modules.moderation.application.actor import AdminActor
from cupid_api.modules.moderation.application.cases import load_case
from cupid_api.modules.moderation.application.context import ModerationContext
from cupid_api.modules.moderation.domain import permissions as perm
from cupid_api.modules.moderation.domain.errors import evidence_not_found, photo_not_found
from cupid_api.modules.moderation.domain.vocabulary import EvidenceKind
from cupid_api.modules.moderation.infrastructure.models import EvidenceModel
from cupid_api.modules.photos.application import moderation as photo_moderation
from cupid_api.modules.profiles.domain.catalog import PhotoVariant

# Only photos still waiting for a review decision are reachable through the queue (D-03, D-04):
# anything else (approved, or decided by a measure) is reached only as evidence of a case.
REVIEWABLE = frozenset({"not_reviewed", "needs_review"})


async def _load(session: AsyncSession, actor: AdminActor, evidence_id: uuid.UUID) -> EvidenceModel:
    actor.require(perm.EVIDENCE_VIEW)
    row = await session.get(EvidenceModel, evidence_id)
    if row is None or row.purged_at is not None:
        raise evidence_not_found()
    await load_case(session, actor, row.case_id)  # restricted cases: uniform 404
    return row


async def view_evidence(
    session: AsyncSession, actor: AdminActor, evidence_id: uuid.UUID, now: datetime
) -> EvidenceModel:
    row = await _load(session, actor, evidence_id)
    await audit.append(
        session,
        now=now,
        action="evidence.viewed",
        resource_kind="evidence",
        resource_id=row.id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=row.case_id,
        reason=row.kind,
        correlation_id=actor.request_id,
    )
    return row


async def evidence_photo(
    session: AsyncSession,
    ctx: ModerationContext,
    actor: AdminActor,
    evidence_id: uuid.UUID,
    variant: PhotoVariant,
    now: datetime,
) -> bytes:
    row = await _load(session, actor, evidence_id)
    if (
        row.kind != EvidenceKind.PHOTO_REFERENCE.value
        or row.photo_id is None
        or ctx.storage is None
    ):
        raise evidence_not_found()
    data = await photo_moderation.read_variant_for_moderation(
        session, ctx.storage, row.photo_id, variant
    )
    if data is None:
        raise photo_not_found()
    await audit.append(
        session,
        now=now,
        action="evidence.photo_viewed",
        resource_kind="evidence",
        resource_id=row.id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=row.case_id,
        reason=variant.value,
        correlation_id=actor.request_id,
    )
    return data


async def review_photo_bytes(
    session: AsyncSession,
    ctx: ModerationContext,
    actor: AdminActor,
    photo_id: uuid.UUID,
    variant: PhotoVariant,
    now: datetime,
) -> bytes:
    """A photo of the review queue (permission `photo.review`; audited like any view)."""
    actor.require(perm.PHOTO_REVIEW)
    ref = await photo_moderation.photo_owner(session, photo_id)
    if (
        ref is None
        or ctx.storage is None
        or ref.status != "ready"
        or ref.moderation_status not in REVIEWABLE
        or ref.account_id == actor.account_id
    ):
        raise photo_not_found()
    data = await photo_moderation.read_variant_for_moderation(
        session, ctx.storage, photo_id, variant
    )
    if data is None:
        raise photo_not_found()
    await audit.append(
        session,
        now=now,
        action="photo.viewed",
        resource_kind="photo",
        resource_id=photo_id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        reason=variant.value,
        correlation_id=actor.request_id,
    )
    return data


async def review_photo(
    session: AsyncSession,
    ctx: ModerationContext,
    actor: AdminActor,
    photo_id: uuid.UUID,
    status: str,
    now: datetime,
) -> str:
    """Review-queue decision on a photo (ADR 0023): approved | rejected | needs_review."""
    actor.require(perm.PHOTO_REVIEW)
    if status not in ("approved", "rejected", "needs_review"):
        from cupid_api.modules.moderation.domain.errors import invalid_action

        raise invalid_action("Unknown review status.")
    before = await photo_moderation.photo_owner(session, photo_id)
    demotion = (
        before is not None and before.moderation_status == "approved" and status != "approved"
    )
    if (
        before is None
        or before.status != "ready"
        or not (before.moderation_status in REVIEWABLE or demotion)
        or before.account_id == actor.account_id
    ):
        # Rejected, restricted or removed photos are never reinstated from the queue (D-04): that
        # takes revoking the measure. An approved photo can still be demoted.
        raise photo_not_found()
    await photo_moderation.set_moderation_status(
        session, photo_id, status, now, changes=ctx.changes
    )
    await audit.append(
        session,
        now=now,
        action="photo.reviewed",
        resource_kind="photo",
        resource_id=photo_id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        before={"moderation": before.moderation_status},
        after={"moderation": status},
        correlation_id=actor.request_id,
    )
    return status


async def review_queue(
    session: AsyncSession, actor: AdminActor, cursor: str | None, limit: int
) -> tuple[list[tuple[uuid.UUID, datetime, int | None]], str | None]:
    from cupid_api.modules.moderation.application.pagination import decode, encode

    actor.require(perm.PHOTO_REVIEW)
    limit = max(1, min(limit, 50))
    after = None
    decoded = decode(cursor, 2)
    if decoded is not None:
        try:
            after = (datetime.fromisoformat(decoded[0]), uuid.UUID(decoded[1]))
        except ValueError:
            after = None
    rows = await photo_moderation.review_queue(session, after, limit + 1)
    nxt = None
    if len(rows) > limit:
        nxt = encode([rows[limit - 1][1].isoformat(), str(rows[limit - 1][0])])
    return rows[:limit], nxt
