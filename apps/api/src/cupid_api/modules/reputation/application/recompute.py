"""Idempotent recalculation of ONE Cupid from the source facts (contract 10 §2.3).

`compute_stats` and the other domain functions are pure, so duplicated events, retries and
reprocessing are harmless: a run that finds nothing new writes nothing to the ledger. The caller
owns the transaction (no commit here).
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.application.reputation_facts import reciprocal_matches
from cupid_api.modules.connections.application import reputation_facts as connection_facts
from cupid_api.modules.evaluations.application.reputation_facts import fraud_invalidations
from cupid_api.modules.identity.application.facts import account_facts_many
from cupid_api.modules.identity.domain.vocabulary import AccountStatus
from cupid_api.modules.reputation.application import store
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.application.rewards import sync_rewards
from cupid_api.modules.reputation.domain import badges, levels, ranking
from cupid_api.modules.reputation.domain.scoring import (
    AbuseContext,
    ContributionFact,
    ReputationStats,
    compute_stats,
    tier_of,
)
from cupid_api.modules.reputation.domain.vocabulary import (
    Feedback,
    LedgerKind,
    LevelId,
    RevokeReason,
)
from cupid_api.modules.reputation.infrastructure.models import (
    AnomalyModel,
    BadgeModel,
    CupidReputationModel,
    DirtyModel,
    FeedbackModel,
    LedgerModel,
    SnapshotModel,
)
from cupid_api.modules.safety.application.policy import safety_of
from cupid_api.modules.safety.domain.vocabulary import Capability


async def load_stats(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    *,
    fraud_since: datetime | None = None,
) -> ReputationStats:
    """Facts from connections/chat/feedback -> domain statistics (never any content)."""
    rows = await connection_facts.contributions_of(session, account_id, fraud_since=fraud_since)
    match_ids = [r.match_id for r in rows if r.match_id is not None and r.status == "matched"]
    reciprocal = await reciprocal_matches(session, match_ids)
    answers: dict[tuple[uuid.UUID, str], Feedback] = {}
    if match_ids:
        found = await session.execute(
            sa.select(FeedbackModel.match_id, FeedbackModel.side, FeedbackModel.value).where(
                FeedbackModel.match_id.in_(match_ids)
            )
        )
        answers = {(m, side): Feedback(value) for m, side, value in found.all()}
    facts = [
        ContributionFact(
            opportunity_id=r.opportunity_id,
            member_low=r.member_low,
            member_high=r.member_high,
            status=r.status,
            close_reason=r.close_reason,
            nobody_decided=r.nobody_decided,
            resolved_at=r.resolved_at,
            match_id=r.match_id,
            reciprocal=r.match_id in reciprocal,
            feedback_low=answers.get((r.match_id, "low")) if r.match_id else None,
            feedback_high=answers.get((r.match_id, "high")) if r.match_id else None,
        )
        for r in rows
    ]
    members = {m for f in facts for m in f.members}
    abuse = AbuseContext(
        contacts=await connection_facts.contacts_of(session, account_id),
        crediting_back=await connection_facts.crediting_back(session, account_id, members),
    )
    return compute_stats(facts, abuse, ctx.policy)


def stats_of_row(row: CupidReputationModel) -> ReputationStats:
    """The stored counters as domain statistics (for progress, badges and messages)."""
    return ReputationStats(
        recommendations=row.recommendations,
        resolved=row.resolved,
        connections=row.connections,
        reciprocal=row.reciprocal,
        mutual_feedback=row.mutual_feedback,
        mean=float(row.mean),
        score=float(row.score),
        months=row.months,
        early_connections=row.early_connections,
        last_connection_at=row.last_connection_at,
    )


def level_state_of(row: CupidReputationModel) -> levels.LevelState | None:
    if row.computed_at is None or row.level_since is None:
        return None
    return levels.LevelState(
        LevelId(row.level), row.level_since, row.below_since, row.sustained_since
    )


def _new_row(ctx: ReputationContext, account_id: uuid.UUID, now: datetime) -> CupidReputationModel:
    return CupidReputationModel(
        account_id=account_id,
        handle=uuid.uuid4(),
        level=int(LevelId.NEW),
        score=0,
        mean=0,
        tier="building",
        band=0,
        recommendations=0,
        resolved=0,
        connections=0,
        reciprocal=0,
        mutual_feedback=0,
        months=0,
        early_connections=0,
        frozen=False,
        on_hold=False,
        ranking_opt_in=False,
        policy_version=ctx.policy.version,
        catalog_version=badges.CATALOG_VERSION,
        created_at=now,
        updated_at=now,
    )


async def _unfreeze(
    session: AsyncSession, ctx: ReputationContext, row: CupidReputationModel, now: datetime
) -> None:
    """Time spent frozen neither ages a demotion nor counts as sustained reputation."""
    frozen_at = await session.scalar(
        sa.select(sa.func.max(LedgerModel.occurred_at)).where(
            LedgerModel.account_id == row.account_id,
            LedgerModel.kind == LedgerKind.FROZEN.value,
        )
    )
    if frozen_at is not None and now > frozen_at:
        paused = now - frozen_at
        if row.below_since is not None:
            row.below_since = min(now, row.below_since + paused)
        if row.sustained_since is not None:
            row.sustained_since = min(now, row.sustained_since + paused)
    row.frozen = False
    store.ledger(session, row.account_id, LedgerKind.UNFROZEN, now, ctx.policy.version)


async def _anomalies(
    session: AsyncSession,
    ctx: ReputationContext,
    row: CupidReputationModel,
    stats: ReputationStats,
    now: datetime,
) -> None:
    for anomaly in stats.anomalies:
        inserted = await session.scalar(
            pg_insert(AnomalyModel)
            .values(
                account_id=row.account_id,
                kind=anomaly.kind.value,
                opportunity_id=anomaly.opportunity_id,
                status="open",
                detected_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_reputation_anomalies_subject")
            .returning(AnomalyModel.id)
        )
        if inserted is not None:
            store.ledger(
                session,
                row.account_id,
                LedgerKind.ANOMALY_DETECTED,
                now,
                ctx.policy.version,
                detail={"kind": anomaly.kind.value},
            )
    open_count = int(
        await session.scalar(
            sa.select(sa.func.count())
            .select_from(AnomalyModel)
            .where(AnomalyModel.account_id == row.account_id, AnomalyModel.status == "open")
        )
        or 0
    )
    on_hold = open_count >= ctx.policy.hold_open_anomalies
    if on_hold != row.on_hold:
        row.on_hold = on_hold
        kind = LedgerKind.RANKING_HOLD if on_hold else LedgerKind.RANKING_RELEASED
        store.ledger(session, row.account_id, kind, now, ctx.policy.version)


async def _badges(
    session: AsyncSession,
    ctx: ReputationContext,
    row: CupidReputationModel,
    stats: ReputationStats,
    state: levels.LevelState,
    now: datetime,
) -> None:
    metrics = badges.metrics_of(stats, state, now)
    earned = badges.earned_now(metrics)
    existing = {
        b.badge_id: b
        for b in (
            await session.scalars(
                sa.select(BadgeModel)
                .where(BadgeModel.account_id == row.account_id)
                .execution_options(populate_existing=True)
            )
        ).all()
    }
    for badge_id in earned:
        if badge_id in existing:  # granted once; a revoked one is never granted again
            continue
        inserted = await session.scalar(
            pg_insert(BadgeModel)
            .values(
                account_id=row.account_id,
                badge_id=badge_id,
                granted_at=now,
                catalog_version=badges.CATALOG_VERSION,
                policy_version=ctx.policy.version,
            )
            .on_conflict_do_nothing()
            .returning(BadgeModel.badge_id)
        )
        if inserted is not None:
            store.ledger(
                session,
                row.account_id,
                LedgerKind.BADGE_GRANTED,
                now,
                ctx.policy.version,
                detail={"badge": badge_id},
            )
    # Granted badges are historical: only fraud invalidated since the grant can take one back,
    # and only when that fraud is the cause (C-05): with those votes counted, it would still hold.
    for badge_id, badge in existing.items():
        if badge.revoked_at is not None or badge_id in earned or badge_id not in badges.BY_ID:
            continue
        if not await fraud_invalidations(session, row.account_id, since=badge.granted_at):
            continue
        with_fraud = await load_stats(session, ctx, row.account_id, fraud_since=badge.granted_at)
        if badge_id not in badges.earned_now(badges.metrics_of(with_fraud, state, now)):
            continue  # it stopped holding for other reasons: it stays, as history
        badge.revoked_at = now
        badge.revoke_reason = RevokeReason.FRAUD_RECALCULATION.value
        badge.revoked_by = store.SYSTEM
        store.ledger(
            session,
            row.account_id,
            LedgerKind.BADGE_REVOKED,
            now,
            ctx.policy.version,
            detail={"badge": badge_id, "reason": RevokeReason.FRAUD_RECALCULATION.value},
        )


async def recompute_cupid(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    now: datetime,
    actor: str = store.SYSTEM,
) -> None:
    """Rebuild one Cupid's reputation (advisory lock per Cupid). Does not commit."""
    await store.lock_cupid(session, account_id)
    # Consume the mark FIRST: a concurrent marker then re-queues after this transaction.
    await session.execute(
        sa.delete(DirtyModel)
        .where(DirtyModel.account_id == account_id)
        .execution_options(synchronize_session=False)
    )
    account = (await account_facts_many(session, [account_id])).get(account_id)
    if account is None or account.status == AccountStatus.DELETED:
        await store.purge_cupid(session, account_id)
        return
    frozen = not (await safety_of(session, account_id, now)).allows(Capability.EVALUATE)
    row = await store.reputation_row(session, account_id, for_update=True)
    if row is None:
        row = _new_row(ctx, account_id, now)
        session.add(row)
        await session.flush()
    if frozen:
        # Phase 8: nothing is gained or lost while the measure lasts.
        if not row.frozen:
            row.frozen = True
            row.updated_at = now
            store.ledger(
                session, account_id, LedgerKind.FROZEN, now, ctx.policy.version, actor=actor
            )
        await session.flush()
        return
    if row.frozen:
        await _unfreeze(session, ctx, row, now)

    stats = await load_stats(session, ctx, account_id)
    current = level_state_of(row)
    state = levels.next_state(stats, current, now, ctx.policy)
    previous_level = LevelId(row.level) if current is not None else None
    if state.level != (previous_level or LevelId.NEW):
        store.ledger(
            session,
            account_id,
            LedgerKind.LEVEL_CHANGED,
            now,
            ctx.policy.version,
            detail={
                "from": int(previous_level) if previous_level is not None else None,
                "to": int(state.level),
            },
            actor=actor,
        )
    tier = tier_of(stats.score, ctx.policy).value
    band = ranking.band_of(stats.score, ctx.policy)
    if tier != row.tier or band != row.band:
        store.ledger(
            session,
            account_id,
            LedgerKind.SCORE_CHANGED,
            now,
            ctx.policy.version,
            detail={"tier": tier, "band": band},
            actor=actor,
        )
    if row.band_since is None or band != row.band:
        row.band_since = now
    await _anomalies(session, ctx, row, stats, now)
    await _badges(session, ctx, row, stats, state, now)

    row.level = int(state.level)
    row.level_since = state.since
    row.below_since = state.below_since
    row.sustained_since = state.sustained_since
    row.tier = tier
    row.band = band
    row.score = stats.score  # type: ignore[assignment]
    row.mean = stats.mean  # type: ignore[assignment]
    row.recommendations = stats.recommendations
    row.resolved = stats.resolved
    row.connections = stats.connections
    row.reciprocal = stats.reciprocal
    row.mutual_feedback = stats.mutual_feedback
    row.months = stats.months
    row.early_connections = stats.early_connections
    row.last_connection_at = stats.last_connection_at
    row.policy_version = ctx.policy.version
    row.catalog_version = badges.CATALOG_VERSION
    row.computed_at = now
    row.updated_at = now
    # Phase 11: rewards follow the new level and badges, under the same lock and transaction.
    # A frozen Cupid returned above, so nothing is granted during a measure.
    await sync_rewards(session, ctx, row, now, actor)
    snapshot = pg_insert(SnapshotModel).values(
        account_id=account_id, day=now.date(), level=row.level, tier=tier, band=band
    )
    await session.execute(
        snapshot.on_conflict_do_update(
            index_elements=[SnapshotModel.account_id, SnapshotModel.day],
            set_={
                "level": snapshot.excluded.level,
                "tier": snapshot.excluded.tier,
                "band": snapshot.excluded.band,
            },
        )
    )
    await session.flush()
