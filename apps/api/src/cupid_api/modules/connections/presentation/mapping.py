"""Application results -> wire schemas (contract 07 §5). OWNER: subagent B.

The other person is projected LIVE (`public_views_many`), photos only through
`ConnectionMediaSigner` URLs. Never ids of accounts/photos/opportunities, distance, counters,
Cupids or the other person's decision.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.errors import recommendation_unavailable
from cupid_api.modules.connections.application.media import MediaKind, MediaSide
from cupid_api.modules.connections.application.views import (
    AuthorizedMatch,
    DeliveredRecommendation,
    Feed,
    OperationResult,
)
from cupid_api.modules.connections.presentation import schemas as s
from cupid_api.modules.matchmaking.domain.model import Spark
from cupid_api.modules.photos.application.queries import PhotoRefLite, ready_photo_refs_many
from cupid_api.modules.profiles.application.matchmaking_facts import public_views_many
from cupid_api.modules.profiles.domain.catalog import PhotoVariant
from cupid_api.modules.profiles.domain.models import PublicProfile
from cupid_api.modules.profiles.presentation.schemas import PhotoCrop

# Shown to BOTH people, so the wording is the plural «Vivís cerca» (not the Cupids' «Viven cerca»).
NEARBY_LABEL = "Vivís cerca"


def _sparks(sparks: list[Spark]) -> list[s.ConnectionSpark]:
    return [
        s.ConnectionSpark(
            kind=s.ConnectionSparkKind(sp.kind.value),
            id=sp.id,
            label=NEARBY_LABEL if sp.kind.value == "nearby" else sp.label,
        )
        for sp in sparks
    ]


def _photo(
    ctx: ConnectionsContext,
    kind: MediaKind,
    handle: UUID,
    side: MediaSide,
    ref: PhotoRefLite,
    exp: datetime,
) -> s.ConnectionPhoto:
    def url(variant: PhotoVariant) -> str:
        return ctx.signer.sign(kind, handle, side, ref.position, variant, ref.id, exp)

    return s.ConnectionPhoto(
        position=ref.position,
        width=ref.width,
        height=ref.height,
        crop=PhotoCrop(x=ref.crop[0], y=ref.crop[1], width=ref.crop[2], height=ref.crop[3])
        if ref.crop is not None
        else None,
        urls=s.MediaUrls(full=url(PhotoVariant.FULL), thumb=url(PhotoVariant.THUMB)),
    )


def _profile(
    ctx: ConnectionsContext,
    kind: MediaKind,
    handle: UUID,
    side: MediaSide,
    profile: PublicProfile,
    photos: list[PhotoRefLite],
    exp: datetime,
) -> s.PersonProfile:
    return s.PersonProfile(
        first_name=profile.first_name,
        age=profile.age,
        city=profile.city,
        occupation=profile.occupation,
        bio=profile.bio,
        interests=list(profile.interests),
        lifestyle=list(profile.lifestyle),
        traits=list(profile.traits),
        prompts=[
            s.PersonPrompt(question_id=p.question_id, answer=p.answer) for p in profile.prompts
        ],
        photos=[_photo(ctx, kind, handle, side, ref, exp) for ref in photos],
    )


async def to_recommendations(
    session: AsyncSession,
    ctx: ConnectionsContext,
    items: list[DeliveredRecommendation],
    now: datetime,
) -> list[s.Recommendation]:
    """Live projection of the other person; an item whose person is no longer visible is left out
    (a single requested recommendation then answers 410 instead)."""
    if not items:
        return []
    others = {i.other_id for i in items}
    profiles = await public_views_many(session, others, now.date())
    photos = await ready_photo_refs_many(session, others)
    out: list[s.Recommendation] = []
    for item in items:
        profile = profiles.get(item.other_id)
        if profile is None:
            continue
        opp, own = item.opportunity, item.participant
        exp = ctx.signer.expires_at(now, opp.expires_at)
        out.append(
            s.Recommendation(
                id=own.id,
                state=s.RecommendationState(own.state),
                origin=s.RecommendationOrigin.COMMUNITY,
                available_at=opp.available_at,
                expires_at=opp.expires_at,
                decided_at=own.decided_at,
                viewed_at=own.viewed_at,
                person=_profile(
                    ctx,
                    MediaKind.RECOMMENDATIONS,
                    own.id,
                    MediaSide.OTHER,
                    profile,
                    photos.get(item.other_id, []),
                    exp,
                ),
                sparks=_sparks(item.sparks),
                can_undo=item.can_undo,
                can_withdraw=item.can_withdraw,
                can_recover=item.can_recover,
                media_expires_at=exp,
            )
        )
    if not out and len(items) == 1:
        raise recommendation_unavailable()
    return out


async def to_feed(
    session: AsyncSession, ctx: ConnectionsContext, feed: Feed, now: datetime
) -> s.RecommendationFeed:
    return s.RecommendationFeed(
        eligibility=feed.eligibility,
        items=await to_recommendations(session, ctx, feed.items, now),
        reviewed=await to_recommendations(session, ctx, feed.reviewed, now),
        has_more=feed.has_more,
        pending_celebrations=feed.pending_celebrations,
    )


def _side_of(item: AuthorizedMatch) -> MediaSide:
    return MediaSide.LOW if item.match.account_low == item.other_id else MediaSide.HIGH


async def to_match_summaries(
    session: AsyncSession, ctx: ConnectionsContext, items: list[AuthorizedMatch], now: datetime
) -> list[s.MatchSummary]:
    if not items:
        return []
    others = {i.other_id for i in items if i.accessible}
    profiles = await public_views_many(session, others, now.date())
    photos = await ready_photo_refs_many(session, others)
    exp = ctx.signer.expires_at(now)
    out: list[s.MatchSummary] = []
    for item in items:
        profile = profiles.get(item.other_id) if item.accessible else None
        if profile is None:
            continue
        refs = photos.get(item.other_id, [])
        out.append(
            s.MatchSummary(
                id=item.match.id,
                status=s.MatchStatus(item.public_status),
                created_at=item.match.created_at,
                person=s.PersonCard(
                    first_name=profile.first_name,
                    age=profile.age,
                    city=profile.city,
                    photo=_photo(
                        ctx, MediaKind.MATCHES, item.match.id, _side_of(item), refs[0], exp
                    )
                    if refs
                    else None,
                ),
                celebrate=item.celebrate,
                media_expires_at=exp,
            )
        )
    return out


async def to_match_detail(
    session: AsyncSession, ctx: ConnectionsContext, item: AuthorizedMatch, now: datetime
) -> s.MatchDetail:
    """`person` only while the connection is active and authorised; otherwise just the status."""
    status = s.MatchStatus(item.public_status)
    base = {
        "id": item.match.id,
        "status": status,
        "created_at": item.match.created_at,
        "chat": s.ChatCapability(available=item.accessible),  # Phase 9: same id as the conversation
    }
    profile: PublicProfile | None = None
    if item.accessible:
        profile = (await public_views_many(session, [item.other_id], now.date())).get(item.other_id)
    if profile is None:
        return s.MatchDetail(**base, person=None, sparks=[], media_expires_at=None)
    exp = ctx.signer.expires_at(now)
    photos = (await ready_photo_refs_many(session, [item.other_id])).get(item.other_id, [])
    return s.MatchDetail(
        **base,
        person=_profile(
            ctx, MediaKind.MATCHES, item.match.id, _side_of(item), profile, photos, exp
        ),
        sparks=_sparks(item.sparks),
        media_expires_at=exp,
    )


def to_receipt(result: OperationResult) -> s.ConnectionReceipt:
    return s.ConnectionReceipt(
        operation_id=result.operation_id,
        kind=s.OperationKind(result.kind),
        recommendation_id=result.recommendation_id,
        state=s.RecommendationState(result.state) if result.state else None,
        match_id=result.match_id,
        match_status=s.MatchStatus(result.match_status) if result.match_status else None,
        recorded_at=result.recorded_at,
        replayed=result.replayed,
    )
