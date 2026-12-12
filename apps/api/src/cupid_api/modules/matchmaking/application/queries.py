"""Read-only aggregates for operators (`cli stats`): counts only, never a person's data."""

from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.matchmaking.infrastructure.models import (
    AssignmentModel,
    CandidateModel,
    ExposureModel,
    PairModel,
)


async def _counts(session: AsyncSession, column: Any, where: Any = None) -> dict[str, int]:
    stmt = sa.select(column, sa.func.count()).group_by(column)
    if where is not None:
        stmt = stmt.where(where)
    return {str(k): int(v) for k, v in (await session.execute(stmt)).all()}


async def collect_stats(session: AsyncSession) -> dict[str, Any]:
    candidates = int(
        await session.scalar(sa.select(sa.func.count()).select_from(CandidateModel)) or 0
    )
    without_pairs = int(
        await session.scalar(
            sa.select(sa.func.count())
            .select_from(CandidateModel)
            .where(CandidateModel.active_pair_count == 0)
        )
        or 0
    )
    avg_active = await session.scalar(sa.select(sa.func.avg(CandidateModel.active_pair_count)))
    max_active = await session.scalar(sa.select(sa.func.max(CandidateModel.active_pair_count)))
    exposure = (
        await session.execute(
            sa.select(
                sa.func.count(),
                sa.func.coalesce(sa.func.sum(ExposureModel.assigned), 0),
                sa.func.coalesce(sa.func.sum(ExposureModel.viewed), 0),
                sa.func.coalesce(sa.func.max(ExposureModel.assigned), 0),
            )
        )
    ).one()
    return {
        "candidates": candidates,
        "candidatesWithoutActivePairs": without_pairs,
        "avgActivePairsPerCandidate": round(float(avg_active or 0), 2),
        "maxActivePairsPerCandidate": int(max_active or 0),
        "pairsByStatus": await _counts(session, PairModel.status),
        "activePairsByBucket": await _counts(
            session, PairModel.bucket, PairModel.status == "active"
        ),
        "invalidatedByReason": await _counts(
            session, PairModel.invalid_reason, PairModel.status == "invalidated"
        ),
        "assignmentsByStatus": await _counts(session, AssignmentModel.status),
        "exposure": {
            "rows": int(exposure[0]),
            "assigned": int(exposure[1]),
            "viewed": int(exposure[2]),
            "maxAssignedPerPersonPeriod": int(exposure[3]),
        },
    }
