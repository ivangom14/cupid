"""«Mi impacto» of a Cupid (ADR 0019 §7, ADR 0020 §10). OWNER: subagent B.

Aggregates of the caller's OWN rows only. Contributions are the `fit` votes referenced by
`connection_evidence` that are STILL `valid` (a vote invalidated for fraud stops counting, nothing
else is touched). A connection is a contribution whose opportunity ended in a match, whatever the
match's state now (never said). Nothing here returns lists, people, dates or states.
"""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.errors import cupid_role_required
from cupid_api.modules.connections.infrastructure.models import (
    EvidenceModel,
    MatchModel,
    OpportunityModel,
)
from cupid_api.modules.connections.presentation.schemas import CupidImpact
from cupid_api.modules.evaluations.application import activity
from cupid_api.modules.evaluations.application.support_queries import cupid_supported_pairs
from cupid_api.modules.evaluations.infrastructure.models import EvaluationModel
from cupid_api.modules.profiles.application.matchmaking_facts import cupid_enabled


def _positive(cupid_id: uuid.UUID) -> sa.Select[Any]:
    return (
        sa.select(EvidenceModel.opportunity_id)
        .join(EvaluationModel, EvaluationModel.id == EvidenceModel.evaluation_id)
        .where(
            EvidenceModel.cupid_account_id == cupid_id,
            EvidenceModel.decision == "fit",
            EvaluationModel.status == "valid",
            EvaluationModel.cupid_account_id == cupid_id,
        )
    )


async def cupid_impact(
    session: AsyncSession, ctx: ConnectionsContext, account_id: uuid.UUID, now: datetime
) -> CupidImpact:
    if not await cupid_enabled(session, account_id, now.date()):
        raise cupid_role_required()
    totals = await activity.totals(session, account_id)
    supported = await cupid_supported_pairs(session, account_id)
    positive = _positive(account_id).subquery()
    recommendations = int(
        await session.scalar(sa.select(sa.func.count()).select_from(positive)) or 0
    )
    connections = int(
        await session.scalar(
            sa.select(sa.func.count())
            .select_from(positive)
            .join(OpportunityModel, OpportunityModel.id == positive.c.opportunity_id)
            .join(MatchModel, MatchModel.opportunity_id == OpportunityModel.id)
            .where(OpportunityModel.status == "matched")
        )
        or 0
    )
    return CupidImpact(
        evaluated=totals.evaluated,
        fits=totals.fits,
        supported_pairs=supported,
        recommendations=recommendations,
        connections=connections,
        attribution_version=ctx.policy.attribution_version,
    )
