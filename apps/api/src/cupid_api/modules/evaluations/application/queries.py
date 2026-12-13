"""Operator read-outs (`cli stats` / `cli policy`): counts only, never a person's data."""

from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.evaluations.infrastructure.models import (
    AuditModel,
    EvaluationModel,
    PairCycleModel,
    PolicyModel,
    SignalModel,
)
from cupid_api.modules.matchmaking.application import evaluation_hooks as hooks


async def _counts(session: AsyncSession, column: Any, where: Any = None) -> dict[str, int]:
    stmt = sa.select(column, sa.func.count()).group_by(column)
    if where is not None:
        stmt = stmt.where(where)
    return {str(k): int(v) for k, v in (await session.execute(stmt)).all()}


async def collect_stats(session: AsyncSession, now: datetime) -> dict[str, Any]:
    votes = EvaluationModel
    cupids = int(
        await session.scalar(sa.select(sa.func.count(sa.distinct(votes.cupid_account_id)))) or 0
    )
    last_day = int(
        await session.scalar(
            sa.select(sa.func.count()).where(votes.created_at > now - timedelta(hours=24))
        )
        or 0
    )
    open_cycles = (
        await session.execute(
            sa.select(
                sa.func.count(),
                sa.func.coalesce(sa.func.avg(PairCycleModel.valid_count), 0),
                sa.func.coalesce(sa.func.max(PairCycleModel.valid_count), 0),
            ).where(PairCycleModel.status == "open", PairCycleModel.valid_count > 0)
        )
    ).one()
    pairs = hooks.PAIRS_VIEW
    asking = await session.scalar(
        sa.select(sa.func.count())
        .select_from(pairs)
        .where(pairs.c.status == "active", pairs.c.evaluation_open)
    )
    return {
        "votes": {
            "total": int(await session.scalar(sa.select(sa.func.count()).select_from(votes)) or 0),
            "byStatus": await _counts(session, votes.status),
            "byDecision": await _counts(session, votes.decision, votes.status == "valid"),
            "invalidatedByReason": await _counts(
                session, votes.invalid_reason, votes.status == "invalidated"
            ),
            "detached": int(
                await session.scalar(sa.select(sa.func.count()).where(votes.pair_id.is_(None))) or 0
            ),
            "last24h": last_day,
            "distinctCupids": cupids,
        },
        "cycles": {
            "byStatus": await _counts(session, PairCycleModel.status),
            "openBySupportState": await _counts(
                session, PairCycleModel.support_state, PairCycleModel.status == "open"
            ),
            "openWithVotes": int(open_cycles[0]),
            "avgValidVotesOpen": round(float(open_cycles[1]), 2),
            "maxValidVotesOpen": int(open_cycles[2]),
            "withPendingMaterialChange": int(
                await session.scalar(
                    sa.select(sa.func.count()).where(
                        PairCycleModel.status == "open",
                        PairCycleModel.material_change_at.is_not(None),
                    )
                )
                or 0
            ),
        },
        "activePairsAskingForEvaluations": int(asking or 0),
        "signalsLast7Days": await _counts(
            session, SignalModel.kind, SignalModel.created_at > now - timedelta(days=7)
        ),
    }


async def policy_history(session: AsyncSession, limit: int = 20) -> dict[str, Any]:
    rows = (
        await session.execute(
            sa.select(
                PolicyModel.version,
                PolicyModel.kind,
                PolicyModel.sha256,
                PolicyModel.first_activated_at,
                PolicyModel.last_activated_at,
            ).order_by(PolicyModel.first_activated_at, PolicyModel.version)
        )
    ).all()
    audit = (
        await session.execute(
            sa.select(AuditModel.at, AuditModel.actor, AuditModel.action)
            .order_by(AuditModel.at.desc())
            .limit(limit)
        )
    ).all()
    return {
        "versions": [
            {
                "version": r.version,
                "kind": r.kind,
                "sha256": r.sha256,
                "firstActivatedAt": r.first_activated_at.isoformat(),
                "lastActivatedAt": r.last_activated_at.isoformat(),
            }
            for r in rows
        ],
        "recentAudit": [
            {"at": r.at.isoformat(), "actor": r.actor, "action": r.action} for r in audit
        ],
    }
