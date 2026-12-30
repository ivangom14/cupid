"""Read-only aggregates for operators (`cli stats`): counts only, never a person's data."""

from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import test_account_ids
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
    """Phase 14 (ADR 0032): controlled test accounts are excluded (their cohort never mixes with
    real people, so filtering by one member of a pair is exact); `testAccountsExcluded` says how
    many candidates were left out."""
    c, p, a, e = CandidateModel, PairModel, AssignmentModel, ExposureModel
    real_c = c.account_id.notin_(test_account_ids())
    real_p = p.account_low.notin_(test_account_ids())
    real_a = a.cupid_account_id.notin_(test_account_ids())
    candidates = int(
        await session.scalar(sa.select(sa.func.count()).select_from(c).where(real_c)) or 0
    )
    excluded = int(
        await session.scalar(sa.select(sa.func.count()).select_from(c).where(~real_c)) or 0
    )
    without_pairs = int(
        await session.scalar(
            sa.select(sa.func.count()).select_from(c).where(real_c, c.active_pair_count == 0)
        )
        or 0
    )
    avg_active = await session.scalar(sa.select(sa.func.avg(c.active_pair_count)).where(real_c))
    max_active = await session.scalar(sa.select(sa.func.max(c.active_pair_count)).where(real_c))
    exposure = (
        await session.execute(
            sa.select(
                sa.func.count(),
                sa.func.coalesce(sa.func.sum(e.assigned), 0),
                sa.func.coalesce(sa.func.sum(e.viewed), 0),
                sa.func.coalesce(sa.func.max(e.assigned), 0),
            ).where(e.account_id.notin_(test_account_ids()))
        )
    ).one()
    return {
        "candidates": candidates,
        "testAccountsExcluded": excluded,
        "candidatesWithoutActivePairs": without_pairs,
        "avgActivePairsPerCandidate": round(float(avg_active or 0), 2),
        "maxActivePairsPerCandidate": int(max_active or 0),
        "pairsByStatus": await _counts(session, p.status, real_p),
        "activePairsByBucket": await _counts(
            session, p.bucket, sa.and_(real_p, p.status == "active")
        ),
        "invalidatedByReason": await _counts(
            session, p.invalid_reason, sa.and_(real_p, p.status == "invalidated")
        ),
        "assignmentsByStatus": await _counts(session, a.status, real_a),
        "exposure": {
            "rows": int(exposure[0]),
            "assigned": int(exposure[1]),
            "viewed": int(exposure[2]),
            "maxAssignedPerPersonPeriod": int(exposure[3]),
        },
    }
