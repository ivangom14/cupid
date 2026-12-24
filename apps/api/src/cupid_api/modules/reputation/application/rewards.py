"""Granting, expiry and revocation of rewards (Phase 11, ADR 0026 §3-§4, contract 11 §2.2).

Grants are written only here, inside the Cupid's recalculation (same advisory lock and
transaction), once per `(cupid, reward, occurrence)`. A read grants only through the inline
recompute of `current_row` (missing row, (un)freezing or a new policy); never on its own. Nothing
commits.
"""

import uuid
from collections.abc import Collection
from datetime import datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.reputation.application import store
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.domain import rewards
from cupid_api.modules.reputation.domain.rewards import RewardRevokeReason
from cupid_api.modules.reputation.domain.vocabulary import LedgerKind, LevelId, RevokeReason
from cupid_api.modules.reputation.infrastructure.models import (
    BadgeModel,
    CupidReputationModel,
    RewardModel,
)

_FRAUD_BADGE = (RevokeReason.FRAUD_CONFIRMED.value, RevokeReason.FRAUD_RECALCULATION.value)
_FRAUD_REWARD = (
    RewardRevokeReason.FRAUD_CONFIRMED.value,
    RewardRevokeReason.BADGE_REVOKED.value,
)


async def grants_of(
    session: AsyncSession, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[RewardModel]]:
    """Every grant (revoked included) of several Cupids, newest first."""
    rows = await session.scalars(
        sa.select(RewardModel)
        .where(RewardModel.account_id.in_(ids))
        .order_by(RewardModel.unlocked_at.desc(), RewardModel.id)
        .execution_options(populate_existing=True)
    )
    out: dict[uuid.UUID, list[RewardModel]] = {}
    for row in rows.all():
        out.setdefault(row.account_id, []).append(row)
    return out


async def badges_of(
    session: AsyncSession, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, frozenset[str]]:
    """Non-revoked badge ids of several Cupids."""
    rows = await session.execute(
        sa.select(BadgeModel.account_id, BadgeModel.badge_id).where(
            BadgeModel.account_id.in_(ids), BadgeModel.revoked_at.is_(None)
        )
    )
    out: dict[uuid.UUID, set[str]] = {}
    for account_id, badge_id in rows.all():
        out.setdefault(account_id, set()).add(badge_id)
    return {a: frozenset(v) for a, v in out.items()}


def marks_of(
    grants: list[RewardModel], *, level: LevelId, badges: frozenset[str], now: datetime
) -> list[rewards.Benefit]:
    return rewards.public_marks(
        [(g.reward_id, g.revoked_at is not None, g.ends_at) for g in grants],
        level=level,
        badges=badges,
        now=now,
    )


async def in_fraud_cooldown(
    session: AsyncSession, ctx: ReputationContext, account_id: uuid.UUID, now: datetime
) -> bool:
    """A badge or reward taken back for fraud recently: nothing new is granted meanwhile."""
    since = now - timedelta(days=ctx.rewards.fraud_cooldown_days)
    badge = sa.exists().where(
        BadgeModel.account_id == account_id,
        BadgeModel.revoked_at > since,
        BadgeModel.revoke_reason.in_(_FRAUD_BADGE),
    )
    reward = sa.exists().where(
        RewardModel.account_id == account_id,
        RewardModel.revoked_at > since,
        RewardModel.revoke_reason.in_(_FRAUD_REWARD),
    )
    return bool(await session.scalar(sa.select(sa.or_(badge, reward))))


def revoke(
    session: AsyncSession,
    ctx: ReputationContext,
    grant: RewardModel,
    reason: RewardRevokeReason,
    now: datetime,
    actor: str,
) -> None:
    grant.revoked_at = now
    grant.revoke_reason = reason.value
    grant.revoked_by = actor[:120]
    store.ledger(
        session,
        grant.account_id,
        LedgerKind.REWARD_REVOKED,
        now,
        ctx.policy.version,
        detail={"reward": grant.reward_id, "occurrence": grant.occurrence, "reason": reason.value},
        actor=actor,
    )


async def revoke_dependent(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    now: datetime,
    actor: str = store.SYSTEM,
) -> int:
    """Take back the rewards that depend on a badge revoked for fraud (`badge_revoked`)."""
    await session.flush()
    revoked = frozenset(
        (
            await session.scalars(
                sa.select(BadgeModel.badge_id).where(
                    BadgeModel.account_id == account_id,
                    BadgeModel.revoke_reason.in_(_FRAUD_BADGE),
                )
            )
        ).all()
    )
    if not revoked:
        return 0
    grants = (await grants_of(session, [account_id])).get(account_id, [])
    by_key = {(g.reward_id, g.occurrence): g for g in grants}
    due = rewards.revocations_due(
        revoked_badges=revoked,
        grants=[
            rewards.ExistingGrant(g.reward_id, g.occurrence, g.revoked_at is not None)
            for g in grants
        ],
    )
    for item in due:
        grant = by_key[(item.reward_id, item.occurrence)]
        revoke(session, ctx, grant, RewardRevokeReason.BADGE_REVOKED, now, actor)
    await session.flush()
    return len(due)


async def sync_rewards(
    session: AsyncSession,
    ctx: ReputationContext,
    row: CupidReputationModel,
    now: datetime,
    actor: str = store.SYSTEM,
) -> None:
    """Revoke what lost its grounds and grant what is due. `row` already holds the new level.
    Never called for a frozen Cupid. Does not commit."""
    account_id = row.account_id
    await revoke_dependent(session, ctx, account_id, now)
    grants = (await grants_of(session, [account_id])).get(account_id, [])
    badges = (await badges_of(session, [account_id])).get(account_id, frozenset())
    due = rewards.grants_due(
        level=LevelId(row.level),
        badges=badges,
        existing=frozenset((g.reward_id, g.occurrence) for g in grants),
        now=now,
        frozen=row.frozen,
        in_fraud_cooldown=await in_fraud_cooldown(session, ctx, account_id, now),
    )
    for plan in due:
        inserted = await session.scalar(
            pg_insert(RewardModel)
            .values(
                id=uuid.uuid4(),
                account_id=account_id,
                reward_id=plan.reward_id,
                occurrence=plan.occurrence,
                unlocked_at=now,
                starts_at=plan.starts_at,
                ends_at=plan.ends_at,
                catalog_version=rewards.CATALOG_VERSION,
                policy_version=ctx.rewards.version,
                created_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_reputation_rewards_occurrence")
            .returning(RewardModel.id)
        )
        if inserted is not None:
            store.ledger(
                session,
                account_id,
                LedgerKind.REWARD_GRANTED,
                now,
                ctx.policy.version,
                detail={"reward": plan.reward_id, "occurrence": plan.occurrence},
                actor=actor,
            )


async def expire_rewards(session: AsyncSession, ctx: ReputationContext, now: datetime) -> int:
    """Mark the finished windows (bounded batches over the partial index) and record them. Reads
    do not depend on this: they compare `ends_at` with `now`."""
    total = 0
    batch = ctx.policy.batch_size
    while True:
        rows = (
            await session.scalars(
                sa.select(RewardModel)
                .where(
                    RewardModel.expired_at.is_(None),
                    RewardModel.revoked_at.is_(None),
                    RewardModel.ends_at <= now,
                )
                .order_by(RewardModel.ends_at)
                .limit(batch)
                .with_for_update(skip_locked=True)
                .execution_options(populate_existing=True)
            )
        ).all()
        for grant in rows:
            grant.expired_at = now
            store.ledger(
                session,
                grant.account_id,
                LedgerKind.REWARD_EXPIRED,
                now,
                ctx.policy.version,
                detail={"reward": grant.reward_id, "occurrence": grant.occurrence},
            )
        await session.flush()
        total += len(rows)
        if len(rows) < batch:
            return total
