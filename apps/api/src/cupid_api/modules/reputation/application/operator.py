"""Operator actions of the CLI (no HTTP route): reprocess, anomalies, badge and reward revocation,
stats.
Every change is written to the ledger with the operator's text as actor; output holds ids and
aggregates only, never names or personal data."""

import uuid
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.connections.application import reputation_facts as connection_facts
from cupid_api.modules.reputation.application import store
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.application.ranking import latest_run
from cupid_api.modules.reputation.application.recompute import recompute_cupid
from cupid_api.modules.reputation.application.rewards import revoke, revoke_dependent
from cupid_api.modules.reputation.domain import rewards
from cupid_api.modules.reputation.domain.badges import BY_ID
from cupid_api.modules.reputation.domain.vocabulary import LedgerKind, RevokeReason
from cupid_api.modules.reputation.infrastructure.models import (
    AnomalyModel,
    BadgeModel,
    CupidReputationModel,
    DirtyModel,
    RewardModel,
    SpotlightEntryModel,
    SpotlightRunModel,
)

REWARD_REASONS = (
    rewards.RewardRevokeReason.FRAUD_CONFIRMED,
    rewards.RewardRevokeReason.TECHNICAL_ERROR,
)
OPERATOR_REASONS = (RevokeReason.FRAUD_CONFIRMED, RevokeReason.TECHNICAL_ERROR)


def _actor(actor: str) -> str:
    if not actor.strip():
        raise ValueError("actor is required")
    return f"cli:{actor.strip()}"[:120]


async def reprocess(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    now: datetime,
    *,
    account_id: uuid.UUID | None = None,
    everyone: bool = False,
    actor: str = "cli",
) -> int:
    """Recalculate one Cupid or all of them, leaving a `reprocessed` entry per Cupid."""
    if (account_id is None) != everyone:
        raise ValueError("give a Cupid id or ALL=yes")
    async with sessionmaker() as session:
        if account_id is not None:
            ids = [account_id]
        else:
            found = await connection_facts.cupids_with_evidence(session)
            found |= set((await session.scalars(sa.select(CupidReputationModel.account_id))).all())
            ids = sorted(found)
    done = 0
    for cupid_id in ids:
        async with sessionmaker() as session:
            await recompute_cupid(session, ctx, cupid_id, now)
            if await store.reputation_row(session, cupid_id) is not None:
                store.ledger(
                    session,
                    cupid_id,
                    LedgerKind.REPROCESSED,
                    now,
                    ctx.policy.version,
                    actor=_actor(actor),
                )
                done += 1
            await session.commit()
    return done


async def open_anomalies(session: AsyncSession) -> list[dict[str, Any]]:
    rows = await session.execute(
        sa.select(
            AnomalyModel.id,
            AnomalyModel.account_id,
            AnomalyModel.kind,
            AnomalyModel.opportunity_id,
            AnomalyModel.detected_at,
        )
        .where(AnomalyModel.status == "open")
        .order_by(AnomalyModel.id)
    )
    return [
        {
            "id": r.id,
            "cupidId": str(r.account_id),
            "kind": r.kind,
            "opportunityId": str(r.opportunity_id),
            "detectedAt": r.detected_at.isoformat(),
        }
        for r in rows.all()
    ]


async def dismiss_anomaly(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    anomaly_id: int,
    actor: str,
    now: datetime,
) -> bool:
    """Close an anomaly (it stops counting towards the hold; the contribution stays neutral)."""
    who = _actor(actor)
    async with sessionmaker() as session:
        row = await session.scalar(
            sa.select(AnomalyModel).where(AnomalyModel.id == anomaly_id).with_for_update()
        )
        if row is None or row.status != "open":
            return False
        row.status, row.dismissed_at, row.dismissed_by = "dismissed", now, who
        store.ledger(
            session,
            row.account_id,
            LedgerKind.ANOMALY_DISMISSED,
            now,
            ctx.policy.version,
            detail={"kind": row.kind},
            actor=who,
        )
        await session.flush()
        await recompute_cupid(session, ctx, row.account_id, now)
        await session.commit()
    return True


async def revoke_badge(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    cupid_id: uuid.UUID,
    badge_id: str,
    reason: str,
    actor: str,
    now: datetime,
    *,
    confirm: bool = False,
) -> bool:
    """Traceable revocation. Dry run without `confirm`; True if there is (was) a badge to take."""
    if badge_id not in BY_ID:
        raise ValueError("unknown badge")
    if reason not in {r.value for r in OPERATOR_REASONS}:
        raise ValueError(f"reason must be one of {[r.value for r in OPERATOR_REASONS]}")
    who = _actor(actor)
    async with sessionmaker() as session:
        await store.lock_cupid(session, cupid_id)
        row = await session.scalar(
            sa.select(BadgeModel)
            .where(BadgeModel.account_id == cupid_id, BadgeModel.badge_id == badge_id)
            .with_for_update()
        )
        if row is None or row.revoked_at is not None:
            return False
        if not confirm:
            return True
        row.revoked_at, row.revoke_reason, row.revoked_by = now, reason, who
        store.ledger(
            session,
            cupid_id,
            LedgerKind.BADGE_REVOKED,
            now,
            ctx.policy.version,
            detail={"badge": badge_id, "reason": reason},
            actor=who,
        )
        # Rewards that rest on a badge revoked for fraud go with it (same transaction).
        await revoke_dependent(session, ctx, cupid_id, now, who)
        await session.commit()
    return True


async def revoke_reward(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ReputationContext,
    cupid_id: uuid.UUID,
    reward_id: str,
    occurrence: str | None,
    reason: str,
    actor: str,
    now: datetime,
    *,
    confirm: bool = False,
) -> int:
    """Traceable revocation of one reward (one occurrence or all). Dry run without `confirm`;
    returns how many grants are (were) affected. A revoked grant is never granted again."""
    if reward_id not in rewards.BY_ID:
        raise ValueError("unknown reward")
    if reason not in {r.value for r in REWARD_REASONS}:
        raise ValueError(f"reason must be one of {[r.value for r in REWARD_REASONS]}")
    who = _actor(actor)
    async with sessionmaker() as session:
        await store.lock_cupid(session, cupid_id)
        stmt = sa.select(RewardModel).where(
            RewardModel.account_id == cupid_id,
            RewardModel.reward_id == reward_id,
            RewardModel.revoked_at.is_(None),
        )
        if occurrence is not None:
            stmt = stmt.where(RewardModel.occurrence == occurrence)
        grants = (await session.scalars(stmt.with_for_update())).all()
        if confirm and grants:
            for grant in grants:
                revoke(session, ctx, grant, rewards.RewardRevokeReason(reason), now, who)
            await session.commit()
    return len(grants)


async def reward_stats(session: AsyncSession, now: datetime) -> dict[str, Any]:
    """Aggregates only: grants per reward, running windows and how exposure is spread."""
    g = RewardModel
    rows = await session.execute(
        sa.select(
            g.reward_id,
            sa.func.count().filter(g.revoked_at.is_not(None)),
            sa.func.count().filter(g.revoked_at.is_(None), g.ends_at <= now),
            sa.func.count().filter(g.revoked_at.is_(None), g.ends_at > now),
            sa.func.count().filter(g.revoked_at.is_(None), g.ends_at.is_(None)),
        ).group_by(g.reward_id)
    )
    by_reward = {
        reward_id: {"revoked": revoked, "expired": expired, "running": running, "held": held}
        for reward_id, revoked, expired, running, held in rows.all()
    }
    per_cupid = (
        sa.select(sa.func.count().label("appearances"))
        .select_from(SpotlightEntryModel)
        .join(SpotlightRunModel, SpotlightRunModel.id == SpotlightEntryModel.run_id)
        .where(SpotlightRunModel.generated_at > now - timedelta(days=7))
        .group_by(SpotlightEntryModel.account_id)
        .subquery()
    )
    histogram = await session.execute(
        sa.select(per_cupid.c.appearances, sa.func.count()).group_by(per_cupid.c.appearances)
    )
    return {
        "rewards": by_reward,
        "activeWindows": sum(x["running"] for x in by_reward.values()),
        "spotlightRuns": await session.scalar(
            sa.select(sa.func.count()).select_from(SpotlightRunModel)
        ),
        "spotlightParticipants": await session.scalar(
            sa.select(sa.func.count())
            .select_from(CupidReputationModel)
            .where(CupidReputationModel.spotlight_opt_in)
        ),
        "appearancesPerCupidLast7Days": {
            str(times): cupids for times, cupids in sorted(histogram.all())
        },
    }


async def collect_stats(session: AsyncSession) -> dict[str, Any]:
    """Aggregates only: nothing about any person."""
    r = CupidReputationModel
    levels = await session.execute(sa.select(r.level, sa.func.count()).group_by(r.level))
    totals = (
        await session.execute(
            sa.select(
                sa.func.count(),
                sa.func.count().filter(r.ranking_opt_in),
                sa.func.count().filter(r.frozen),
                sa.func.count().filter(r.on_hold),
            )
        )
    ).one()
    run = await latest_run(session)
    return {
        "cupids": totals[0],
        "byLevel": {str(level): count for level, count in sorted(levels.all())},
        "optedIn": totals[1],
        "frozen": totals[2],
        "onHold": totals[3],
        "eligibleLastRun": run.eligible if run else 0,
        "rankingAvailable": bool(run and run.available),
        "openAnomalies": await session.scalar(
            sa.select(sa.func.count())
            .select_from(AnomalyModel)
            .where(AnomalyModel.status == "open")
        ),
        "queued": await session.scalar(sa.select(sa.func.count()).select_from(DirtyModel)),
    }
