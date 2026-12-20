"""Aggregate counts of the safety module (operations CLI). Numbers only: never an account id,
a name or any personal data."""

from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.safety.infrastructure.models import (
    AccountRestrictionModel,
    SafetyEventModel,
    UserBlockModel,
)

_B = UserBlockModel
_R = AccountRestrictionModel


def _pairs(result: Any) -> dict[str, int]:
    return {str(k): int(v) for k, v in result.all()}


async def collect_stats(session: AsyncSession, now: datetime) -> dict[str, Any]:
    blocks = _pairs(
        await session.execute(sa.select(_B.status, sa.func.count()).group_by(_B.status))
    )
    by_source = _pairs(
        await session.execute(
            sa.select(_B.source, sa.func.count()).where(_B.status == "active").group_by(_B.source)
        )
    )
    in_force = sa.and_(
        _R.status == "active", _R.starts_at <= now, sa.or_(_R.ends_at.is_(None), _R.ends_at > now)
    )
    active = _pairs(
        await session.execute(sa.select(_R.kind, sa.func.count()).where(in_force).group_by(_R.kind))
    )
    due = int(
        await session.scalar(
            sa.select(sa.func.count()).where(
                _R.status == "active", _R.ends_at.is_not(None), _R.ends_at <= now
            )
        )
        or 0
    )
    events = _pairs(
        await session.execute(
            sa.select(SafetyEventModel.kind, sa.func.count())
            .where(SafetyEventModel.occurred_at > now - timedelta(days=1))
            .group_by(SafetyEventModel.kind)
        )
    )
    return {
        "blocks": {
            "active": int(blocks.get("active", 0)),
            "lifted": int(blocks.get("lifted", 0)),
            "activeBySource": {k: int(v) for k, v in sorted(by_source.items())},
        },
        "restrictions": {
            "inForceByKind": {k: int(v) for k, v in sorted(active.items())},
            "expiredPendingReconcile": due,
        },
        "events24h": {k: int(v) for k, v in sorted(events.items())},
    }
