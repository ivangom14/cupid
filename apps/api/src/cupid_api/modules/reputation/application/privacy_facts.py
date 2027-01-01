"""The requester's reputation as the app shows it to them (Phase 15).

Never the internal score, bands, counters, anomalies or ledger (ADR 0025).
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.reputation_facts import matches_of
from cupid_api.modules.identity.application.privacy_facts import capped
from cupid_api.modules.reputation.domain.rewards import RewardRevokeReason, public_reason
from cupid_api.modules.reputation.infrastructure.models import (
    BadgeModel,
    CupidReputationModel,
    FeedbackModel,
    RewardModel,
)


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    row = await session.get(CupidReputationModel, account_id)
    badges, cut_badges = await capped(
        session,
        sa.select(BadgeModel)
        .where(BadgeModel.account_id == account_id)
        .order_by(BadgeModel.granted_at, BadgeModel.badge_id),
    )
    rewards, cut_rewards = await capped(
        session,
        sa.select(RewardModel)
        .where(RewardModel.account_id == account_id)
        .order_by(RewardModel.unlocked_at, RewardModel.reward_id),
    )
    own_sides = await matches_of(session, account_id)
    feedback: dict[str, int] = {}
    if own_sides:
        counts = await session.execute(
            sa.select(FeedbackModel.value, sa.func.count())
            .where(sa.tuple_(FeedbackModel.match_id, FeedbackModel.side).in_(own_sides))
            .group_by(FeedbackModel.value)
        )
        feedback = {value: int(total) for value, total in counts.all()}
    return {
        "cupid": None
        if row is None
        else {
            "level": row.level,
            "levelSince": row.level_since,
            "rankingOptIn": row.ranking_opt_in,
            "rankingHandle": row.handle,
            "discoverOptIn": row.spotlight_opt_in,
        },
        "badges": [
            {"id": b.badge_id, "grantedAt": b.granted_at, "revokedAt": b.revoked_at} for b in badges
        ],
        "rewards": [
            {
                "id": r.reward_id,
                "unlockedAt": r.unlocked_at,
                "startsAt": r.starts_at,
                "endsAt": r.ends_at,
                "expiredAt": r.expired_at,
                "revokedAt": r.revoked_at,
                "revokeReason": None  # only the general reason the app already shows
                if r.revoke_reason is None
                else public_reason(RewardRevokeReason(r.revoke_reason)).value,
            }
            for r in rewards
        ],
        "feedbackGiven": feedback,
        "truncated": cut_badges or cut_rewards,
    }
