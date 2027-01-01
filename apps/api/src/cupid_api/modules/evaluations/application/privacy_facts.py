"""The requester's own votes as Cupid (Phase 15): verdict, date and cycle, never who the pair was.

Votes other Cupids cast about the requester are those Cupids' data and stay out (ADR 0017).
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.evaluations.infrastructure.models import EvaluationModel
from cupid_api.modules.identity.application.privacy_facts import capped


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    rows, truncated = await capped(
        session,
        sa.select(EvaluationModel.decision, EvaluationModel.created_at, EvaluationModel.cycle)
        .where(EvaluationModel.cupid_account_id == account_id)
        .order_by(EvaluationModel.created_at, EvaluationModel.id),
    )
    return {
        "votes": [
            {"decision": r.decision, "createdAt": r.created_at, "cycle": r.cycle} for r in rows
        ],
        "truncated": truncated,
    }
