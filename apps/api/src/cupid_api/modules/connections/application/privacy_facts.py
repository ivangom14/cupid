"""The requester's recommendations, decisions and matches (Phase 15).

No name or account id of the other person, and nothing that reveals what they did (ADR 0019/0020):
no opportunity status, close reason or end reason.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.domain.rules import MatchStatus
from cupid_api.modules.connections.infrastructure.models import (
    MatchModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.identity.application.privacy_facts import capped


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    recommendations, cut_recommendations = await capped(
        session,
        sa.select(ParticipantModel, OpportunityModel.available_at)
        .join(OpportunityModel, OpportunityModel.id == ParticipantModel.opportunity_id)
        .where(ParticipantModel.account_id == account_id)
        .order_by(ParticipantModel.created_at, ParticipantModel.id),
    )
    matches, cut_matches = await capped(
        session,
        sa.select(MatchModel)
        .where(sa.or_(MatchModel.account_low == account_id, MatchModel.account_high == account_id))
        .order_by(MatchModel.created_at, MatchModel.id),
    )
    return {
        "recommendations": [
            {
                "id": p.id,  # the requester's own participation id
                "availableAt": available_at,
                "deliveredAt": p.delivered_at,
                "viewedAt": p.viewed_at,
                "decision": p.state,
                "decidedAt": p.decided_at,
            }
            for p, available_at in recommendations
        ],
        "matches": [
            {
                "id": m.id,
                "createdAt": m.created_at,
                "status": "active" if m.status == MatchStatus.ACTIVE.value else "inactive",
                # Only the requester's own ending is dated: the date of an ending by the other
                # person (block, unmatch, deletion) could reveal what they did (ADR 0020).
                "endedAt": m.ended_at if m.ended_by == account_id else None,
                "endedByMe": m.ended_by == account_id,
            }
            for m in matches
        ],
        "truncated": cut_recommendations or cut_matches,
    }
