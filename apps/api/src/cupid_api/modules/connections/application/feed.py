"""Delivery of recommendations to their candidates (ADR 0019 §5). OWNER: subagent A.

Privacy: nothing here reads the OTHER participant's decision. The order, the pages, the revalidation
verdicts and the errors depend only on the caller's own rows, the shared opportunity and live
eligibility, so no answer can reveal what the other person did.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application import matches as matches_app
from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.errors import (
    ConnectionError_,
    recommendation_expired,
    recommendation_not_found,
    recommendation_unavailable,
)
from cupid_api.modules.connections.application.expiry import expire_due
from cupid_api.modules.connections.application.generation import generate_for_account
from cupid_api.modules.connections.application.revalidation import (
    ACCOUNT_INACTIVE,
    OpportunityCheck,
    check_opportunities,
    close_failed,
    lock_opportunities,
)
from cupid_api.modules.connections.application.views import DeliveredRecommendation, Feed
from cupid_api.modules.connections.domain.rules import (
    OpportunityStatus,
    ParticipantState,
    ParticipationView,
    RankInput,
    RevertKind,
    can_revert,
    rank_key,
)
from cupid_api.modules.connections.infrastructure.models import (
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.connections.presentation.schemas import RecommendationEligibility
from cupid_api.modules.identity.application.facts import account_facts_many
from cupid_api.modules.matchmaking.application import connection_hooks as hooks
from cupid_api.modules.matchmaking.domain.model import Spark
from cupid_api.modules.profiles.application.matchmaking_facts import load_profiles
from cupid_api.modules.profiles.application.service import account_state
from cupid_api.modules.profiles.domain.rules import compute_completeness, compute_eligibility
from cupid_api.modules.safety.application.policy import safety_of
from cupid_api.modules.safety.domain.vocabulary import Capability


async def recommendation_eligibility(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> RecommendationEligibility:
    """Why the caller does (not) receive recommendations, from the SAME rules as the engine
    (`compute_eligibility`): «Busco pareja» on, sensitive-data consent, complete visible profile."""
    today = now.date()
    state = await safety_of(session, account_id, now)
    if not (state.allows(Capability.CONTACT) and state.allows(Capability.DISCOVER)):
        # Under a `discover`/`contact` measure or suspended: the person themself may know it.
        return RecommendationEligibility.RESTRICTED
    profile = (await load_profiles(session, [account_id])).get(account_id)
    facts = (await account_facts_many(session, [account_id])).get(account_id)
    if profile is None or facts is None:
        return RecommendationEligibility.PROFILE_INCOMPLETE
    profile.basics.birth_date = facts.birth_date
    eligibility = compute_eligibility(
        profile, compute_completeness(profile, today), account_state(facts), today
    )
    if not eligibility.seeking_requested:
        return RecommendationEligibility.NOT_SEEKING
    if not eligibility.consent_granted:
        return RecommendationEligibility.CONSENT_REQUIRED
    if not eligibility.visible:
        return RecommendationEligibility.PROFILE_INCOMPLETE
    return RecommendationEligibility.READY


# ----------------------------------------------------------------------------- revalidation
async def revalidate_open(
    session: AsyncSession,
    ctx: ConnectionsContext,
    opportunities: list[OpportunityModel],
    now: datetime,
) -> dict[uuid.UUID, OpportunityCheck]:
    """Live verdict of OPEN opportunities. The ones that fail are locked (opportunity rows first,
    in id order), rechecked under the lock and closed (expired / invalidated). Does not commit."""
    checks = await check_opportunities(session, ctx, opportunities, now)
    failed = [
        i for i, c in checks.items() if not c.ok and c.reason not in ("not_open", ACCOUNT_INACTIVE)
    ]
    if failed:
        locked = await lock_opportunities(session, failed)
        again = await check_opportunities(session, ctx, list(locked.values()), now)
        await close_failed(session, again, locked, now)
        checks.update(again)
    return checks


def _flags(
    participant: ParticipantModel, latest: uuid.UUID | None, now: datetime, ctx: ConnectionsContext
) -> tuple[bool, bool, bool]:
    view = ParticipationView(
        state=ParticipantState(participant.state),
        decided_at=participant.decided_at,
        reversals=participant.reversals,
        recoveries=participant.recoveries,
        is_latest_decision=participant.id == latest,
    )
    policy = ctx.policy
    return (
        can_revert(RevertKind.UNDO, view, now, policy).allowed,
        can_revert(RevertKind.WITHDRAW, view, now, policy).allowed,
        can_revert(RevertKind.RECOVER, view, now, policy).allowed,
    )


async def _latest_decided(session: AsyncSession, account_id: uuid.UUID) -> uuid.UUID | None:
    """The caller's most recent decision among their OPEN opportunities (own rows only)."""
    return await session.scalar(
        sa.select(ParticipantModel.id)
        .join(OpportunityModel, OpportunityModel.id == ParticipantModel.opportunity_id)
        .where(
            ParticipantModel.account_id == account_id,
            ParticipantModel.state != ParticipantState.PENDING.value,
            OpportunityModel.status == OpportunityStatus.OPEN.value,
        )
        .order_by(ParticipantModel.decided_at.desc(), ParticipantModel.id.desc())
        .limit(1)
    )


def _delivered(
    ctx: ConnectionsContext,
    participant: ParticipantModel,
    opportunity: OpportunityModel,
    check: OpportunityCheck,
    latest: uuid.UUID | None,
    now: datetime,
) -> DeliveredRecommendation:
    sparks: list[Spark] = (
        hooks.shared_sparks(ctx.matchmaking, check.verdict) if check.verdict is not None else []
    )
    can_undo, can_withdraw, can_recover = _flags(participant, latest, now, ctx)
    return DeliveredRecommendation(
        participant=participant,
        opportunity=opportunity,
        other_id=participant.other_account_id,
        sparks=sparks,
        can_undo=can_undo,
        can_withdraw=can_withdraw,
        can_recover=can_recover,
    )


# ----------------------------------------------------------------------------- the feed
@dataclass(frozen=True, slots=True)
class _Row:
    participant: ParticipantModel
    opportunity: OpportunityModel
    check: OpportunityCheck


async def build_feed(
    session: AsyncSession, ctx: ConnectionsContext, account_id: uuid.UUID, limit: int, now: datetime
) -> Feed:
    """Eligibility of the caller, lazy generation, expiry and live revalidation of the caller's
    open opportunities, ranking, first `limit` pending items + reviewed ones. Commits."""
    policy = ctx.policy
    limit = max(1, min(limit, policy.max_page_size))
    eligibility = await recommendation_eligibility(session, account_id, now)
    celebrations = await matches_app.pending_celebrations(session, account_id, now)
    if eligibility is not RecommendationEligibility.READY:
        await session.commit()
        return Feed(eligibility=eligibility, pending_celebrations=celebrations)

    await generate_for_account(session, ctx, account_id, now)  # commits what it creates
    await expire_due(session, ctx, now, account_id=account_id)
    await session.commit()

    found = (
        await session.execute(
            sa.select(ParticipantModel, OpportunityModel)
            .join(OpportunityModel, OpportunityModel.id == ParticipantModel.opportunity_id)
            .where(
                ParticipantModel.account_id == account_id,
                OpportunityModel.status == OpportunityStatus.OPEN.value,
            )
            .execution_options(populate_existing=True)
        )
    ).all()
    checks = await revalidate_open(session, ctx, [opp for _p, opp in found], now)
    await session.commit()  # releases the locks of whatever was closed

    rows = [_Row(p, opp, checks[opp.id]) for p, opp in found if checks[opp.id].ok]
    latest = await _latest_decided(session, account_id)

    def order(row: _Row) -> tuple[tuple[int, int, int, float], uuid.UUID]:
        sparks = (
            len(hooks.shared_sparks(ctx.matchmaking, row.check.verdict)) if row.check.verdict else 0
        )
        opp = row.opportunity
        key = rank_key(
            RankInput(
                opp.support_fits, opp.support_valid_count, sparks, opp.available_at, opp.expires_at
            ),
            now,
            policy,
        )
        return key, row.participant.id  # id: stable tie-break, unrelated to the other person

    pending = sorted(
        (r for r in rows if r.participant.state == ParticipantState.PENDING.value), key=order
    )
    decided = sorted(
        (r for r in rows if r.participant.state != ParticipantState.PENDING.value),
        key=lambda r: (r.participant.decided_at or now, r.participant.id),
        reverse=True,
    )
    page = pending[:limit]
    for row in page:
        if row.participant.delivered_at is None:
            row.participant.delivered_at = now
    items = [_delivered(ctx, r.participant, r.opportunity, r.check, latest, now) for r in page]
    reviewed = [
        _delivered(ctx, r.participant, r.opportunity, r.check, latest, now) for r in decided
    ]
    await session.commit()
    return Feed(
        eligibility=eligibility,
        items=items,
        reviewed=reviewed,
        has_more=len(pending) > limit,
        pending_celebrations=celebrations,
    )


# ----------------------------------------------------------------------------- one recommendation
async def _own(
    session: AsyncSession, account_id: uuid.UUID, recommendation_id: uuid.UUID
) -> tuple[ParticipantModel, OpportunityModel]:
    """The caller's OWN participation (somebody else's or unknown ⇒ the same 404)."""
    row = (
        await session.execute(
            sa.select(ParticipantModel, OpportunityModel)
            .join(OpportunityModel, OpportunityModel.id == ParticipantModel.opportunity_id)
            .where(
                ParticipantModel.id == recommendation_id, ParticipantModel.account_id == account_id
            )
            .execution_options(populate_existing=True)
        )
    ).first()
    if row is None:
        raise recommendation_not_found()
    return row[0], row[1]


def _gone(opportunity: OpportunityModel, check: OpportunityCheck | None) -> ConnectionError_:
    """410 for a recommendation that is no longer live. `expired` only for a plain expiry: a
    closure caused by a decline or by an invalidation is `unavailable`, so the answer never
    depends on what the other person did."""
    if check is not None and check.reason == "expired":
        return recommendation_expired()
    if (
        check is None
        and opportunity.status == OpportunityStatus.CLOSED.value
        and opportunity.invalid_reason in (None, "expired")
    ):
        return recommendation_expired()
    return recommendation_unavailable()


async def _live(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    recommendation_id: uuid.UUID,
    now: datetime,
) -> DeliveredRecommendation:
    participant, opportunity = await _own(session, account_id, recommendation_id)
    check: OpportunityCheck | None = None
    if opportunity.status == OpportunityStatus.OPEN.value:
        check = (await revalidate_open(session, ctx, [opportunity], now))[opportunity.id]
        await session.commit()  # persists a closure before the 410 is raised
    if check is None or not check.ok:
        raise _gone(opportunity, check)
    latest = await _latest_decided(session, account_id)
    return _delivered(ctx, participant, opportunity, check, latest, now)


async def get_recommendation(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    recommendation_id: uuid.UUID,
    now: datetime,
) -> DeliveredRecommendation:
    """One recommendation of the caller, revalidated (404 / 410 errors). Commits."""
    return await _live(session, ctx, account_id, recommendation_id, now)


async def confirm_view(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    recommendation_id: uuid.UUID,
    now: datetime,
) -> DeliveredRecommendation:
    """Idempotent `viewed_at` (metrics only; never revealed to the other person). Commits."""
    delivered = await _live(session, ctx, account_id, recommendation_id, now)
    participant = delivered.participant
    if participant.viewed_at is None:
        participant.viewed_at = now
        if participant.delivered_at is None:
            participant.delivered_at = now
    await session.commit()
    return delivered
