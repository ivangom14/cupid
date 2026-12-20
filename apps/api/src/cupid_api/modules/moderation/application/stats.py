"""Aggregated moderation statistics (counts and durations only; never people or reporters).

Distinguishes reports received, confirmed infractions (cases resolved with a measure) and
measures. Synthetic data is excluded unless asked for."""

from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.moderation.domain.vocabulary import OPEN_CASE_STATUSES
from cupid_api.modules.moderation.infrastructure.models import (
    ActionModel as A,
)
from cupid_api.modules.moderation.infrastructure.models import (
    AppealModel as P,
)
from cupid_api.modules.moderation.infrastructure.models import (
    CaseModel as C,
)
from cupid_api.modules.moderation.infrastructure.models import (
    ReportModel as R,
)
from cupid_api.modules.safety.infrastructure.models import AccountRestrictionModel as Z


async def collect(
    session: AsyncSession, now: datetime, *, days: int = 30, include_synthetic: bool = False
) -> dict[str, Any]:
    since = now - timedelta(days=days)
    open_statuses = [s.value for s in OPEN_CASE_STATUSES]

    def real(model: Any) -> list[Any]:
        return [] if include_synthetic else [model.synthetic.is_(False)]

    async def one(stmt: sa.Select[Any]) -> Any:
        return await session.scalar(stmt)

    reports_by_category = {
        k: int(v)
        for k, v in (
            await session.execute(
                sa.select(R.category, sa.func.count())
                .where(R.created_at >= since, *real(R))
                .group_by(R.category)
            )
        ).all()
    }
    reports_total = sum(reports_by_category.values())
    cases_open = await one(sa.select(sa.func.count()).where(C.status.in_(open_statuses), *real(C)))
    cases_resolved = await one(sa.select(sa.func.count()).where(C.resolved_at >= since, *real(C)))
    confirmed = await one(
        sa.select(sa.func.count()).where(
            C.resolved_at >= since,
            C.status.in_(("resolved_actioned", "closed")),
            C.decision.is_not(None),
            C.decision != "no_violation",
            *real(C),
        )
    )
    first_review = await one(
        sa.select(sa.func.avg(sa.func.extract("epoch", C.first_reviewed_at - C.created_at))).where(
            C.first_reviewed_at.is_not(None), C.created_at >= since, *real(C)
        )
    )
    resolution = await one(
        sa.select(sa.func.avg(sa.func.extract("epoch", C.resolved_at - C.created_at))).where(
            C.resolved_at.is_not(None), C.created_at >= since, *real(C)
        )
    )
    applied = {
        k: int(v)
        for k, v in (
            await session.execute(
                sa.select(A.kind, sa.func.count())
                .where(A.created_at >= since, A.kind != "no_violation", *real(A))
                .group_by(A.kind)
            )
        ).all()
    }
    revoked = await one(sa.select(sa.func.count()).where(A.revoked_at >= since, *real(A)))
    appeals_total = await one(sa.select(sa.func.count()).where(P.created_at >= since))
    appeals_upheld = await one(
        sa.select(sa.func.count()).where(P.created_at >= since, P.status == "upheld")
    )
    repeat = await one(
        sa.select(sa.func.count()).select_from(
            sa.select(A.account_id)
            .where(
                A.created_at >= since, A.kind != "no_violation", A.account_id.is_not(None), *real(A)
            )
            .group_by(A.account_id)
            .having(sa.func.count() >= 2)
            .subquery()
        )
    )
    photos_removed = await one(
        sa.select(sa.func.count()).where(
            A.created_at >= since, A.kind == "content_removal", A.target_ref.is_not(None), *real(A)
        )
    )
    active_restrictions = await one(
        sa.select(sa.func.count()).where(
            Z.status == "active", Z.starts_at <= now, sa.or_(Z.ends_at.is_(None), Z.ends_at > now)
        )
    )
    return {
        "windowDays": days,
        "includeSynthetic": include_synthetic,
        "reportsReceived": reports_total,
        "reportsByCategory": reports_by_category,
        "casesOpen": int(cases_open or 0),
        "casesResolved": int(cases_resolved or 0),
        "confirmedInfractions": int(confirmed or 0),
        "secondsToFirstReviewAvg": float(first_review) if first_review is not None else None,
        "secondsToResolutionAvg": float(resolution) if resolution is not None else None,
        "measuresApplied": applied,
        "measuresApplicationsTotal": sum(applied.values()),
        "measuresRevoked": int(revoked or 0),
        "appeals": int(appeals_total or 0),
        "appealsUpheld": int(appeals_upheld or 0),
        "accountsWithRepeatMeasures": int(repeat or 0),
        "photosRemoved": int(photos_removed or 0),
        "activeRestrictions": int(active_restrictions or 0),
    }
