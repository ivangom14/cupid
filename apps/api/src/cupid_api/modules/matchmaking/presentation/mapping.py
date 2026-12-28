"""Authorised assignments -> wire schemas (contract §6: public projection only).

A pair member carries first name, age, city, occupation, bio, interests and photos reachable
only through assignment-bound signed URLs. Never: account/photo ids, e-mail, birth date, gender,
preferences, coordinates, distance, scores, buckets, exposure or other Cupids.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.matchmaking.application.assignment import OpenAssignment
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.quips import (
    QuipResult,
    QuipSource,
    stored_quips_many,
)
from cupid_api.modules.matchmaking.domain.quips import build_context, fingerprint
from cupid_api.modules.matchmaking.presentation import schemas as s
from cupid_api.modules.photos.application.queries import PhotoRefLite, ready_photo_refs_many
from cupid_api.modules.profiles.application.matchmaking_facts import public_views_many
from cupid_api.modules.profiles.domain.catalog import PhotoVariant
from cupid_api.modules.profiles.domain.models import PublicProfile
from cupid_api.modules.profiles.presentation.schemas import PhotoCrop


def _member(
    ctx: MatchmakingContext,
    item: OpenAssignment,
    slot: s.PairSlot,
    profile: PublicProfile,
    photos: list[PhotoRefLite],
    member_id: UUID,
    exp: datetime,
) -> s.PairMember:
    assignment_id = item.assignment.id
    return s.PairMember(
        slot=slot,
        first_name=profile.first_name,
        age=profile.age,
        city=profile.city,
        occupation=profile.occupation,
        bio=profile.bio,
        interests=list(profile.interests),
        photos=[
            s.AssignmentPhoto(
                position=ph.position,
                width=ph.width,
                height=ph.height,
                crop=PhotoCrop(x=ph.crop[0], y=ph.crop[1], width=ph.crop[2], height=ph.crop[3])
                if ph.crop is not None
                else None,
                urls=s.AssignmentPhotoUrls(
                    full=ctx.signer.sign(
                        assignment_id, slot.value, ph.position, PhotoVariant.FULL, ph.id, exp
                    ),
                    thumb=ctx.signer.sign(
                        assignment_id, slot.value, ph.position, PhotoVariant.THUMB, ph.id, exp
                    ),
                ),
            )
            for ph in photos
        ],
    )


async def to_assignments(
    session: AsyncSession, ctx: MatchmakingContext, items: list[OpenAssignment], now: datetime
) -> list[s.CupidAssignment]:
    if not items:
        return []
    members = {m for i in items for m in (i.first_id, i.second_id)}
    profiles = await public_views_many(session, members, now.date())
    photos = await ready_photo_refs_many(session, members)
    # Stored quips of the CURRENT profiles only, in one query (nothing is generated here).
    digests = {
        item.pair.id: fingerprint(
            build_context(profiles[item.pair.account_low], profiles[item.pair.account_high])
        )
        for item in items
        if item.pair.account_low in profiles and item.pair.account_high in profiles
    }
    quips = await stored_quips_many(session, list(digests), digests)
    out: list[s.CupidAssignment] = []
    for item in items:
        first, second = profiles.get(item.first_id), profiles.get(item.second_id)
        if first is None or second is None:
            continue
        exp = ctx.signer.expires_at(now, item.assignment.expires_at)
        out.append(
            s.CupidAssignment(
                id=item.assignment.id,
                status=s.AssignmentStatus(item.assignment.status),
                assigned_at=item.assignment.assigned_at,
                expires_at=item.assignment.expires_at,
                viewed_at=item.assignment.viewed_at,
                first=_member(
                    ctx,
                    item,
                    s.PairSlot.FIRST,
                    first,
                    photos.get(item.first_id, []),
                    item.first_id,
                    exp,
                ),
                second=_member(
                    ctx,
                    item,
                    s.PairSlot.SECOND,
                    second,
                    photos.get(item.second_id, []),
                    item.second_id,
                    exp,
                ),
                quip=s.PairQuip(text=text, source=QuipSource.GENERATED, retry_after_seconds=None)
                if (text := quips.get(item.pair.id)) is not None
                else None,
                media_expires_at=exp,
            )
        )
    return out


def to_quip(result: QuipResult) -> s.PairQuip:
    return s.PairQuip(
        text=result.text, source=result.source, retry_after_seconds=result.retry_after_seconds
    )
