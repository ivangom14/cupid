"""Use cases behind the reputation routes (contract 10 §5).

Every function receives the caller's account id from the access token (never from the client),
reads stored, backend-computed state and returns wire schemas. Nothing here lets a client change
a score, level, badge or position: only participation in the ranking and their own feedback.
"""

import base64
import binascii
import uuid
from datetime import datetime, timedelta
from typing import cast

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application import reputation_facts as connection_facts
from cupid_api.modules.profiles.application.matchmaking_facts import cupid_enabled
from cupid_api.modules.profiles.application.reputation_facts import cupid_first_names
from cupid_api.modules.reputation.application import store
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.application.errors import (
    cupid_not_found,
    cupid_role_required,
    invalid_cursor,
    match_not_found,
    match_unavailable,
)
from cupid_api.modules.reputation.application.ranking import latest_run, live_entries
from cupid_api.modules.reputation.application.recompute import (
    level_state_of,
    recompute_cupid,
    stats_of_row,
)
from cupid_api.modules.reputation.application.rewards import badges_of, grants_of, marks_of
from cupid_api.modules.reputation.domain import badges, levels, messages, ranking
from cupid_api.modules.reputation.domain.rewards import Benefit
from cupid_api.modules.reputation.domain.vocabulary import (
    Feedback,
    LedgerKind,
    LevelId,
    Tier,
)
from cupid_api.modules.reputation.infrastructure.models import (
    BadgeModel,
    CupidReputationModel,
    FeedbackModel,
    LedgerModel,
    RankingEntryModel,
    RankingRunModel,
    SnapshotModel,
)
from cupid_api.modules.reputation.presentation import schemas as s
from cupid_api.modules.safety.application.locks import lock_interaction
from cupid_api.modules.safety.application.policy import safety_of, same_cohort
from cupid_api.modules.safety.domain.vocabulary import Capability

_RECENT_BADGES = 3
_LEVEL_CHANGES = 10


async def require_cupid(session: AsyncSession, account_id: uuid.UUID, now: datetime) -> None:
    if not await cupid_enabled(session, account_id, now.date()):
        raise cupid_role_required()


async def current_row(
    session: AsyncSession, ctx: ReputationContext, account_id: uuid.UUID, now: datetime
) -> CupidReputationModel:
    """The caller's row, recalculated inline only when missing, (un)frozen or computed with an
    older policy/catalog. Rewards are NOT a reason to recalculate on read: they are granted only
    inside a recalculation (migration 0011 queued the existing Cupids; meanwhile the app shows
    them as `available`). A queued change is NOT applied on read (C-06): it waits for the
    asynchronous worker, so a Cupid cannot refresh the screen to time a pair's chat or feedback
    (ADR 0025 §9, deferred recompute)."""
    row = await store.reputation_row(session, account_id)
    frozen = not (await safety_of(session, account_id, now)).allows(Capability.EVALUATE)
    if (
        row is None
        or row.frozen != frozen
        or (
            not frozen
            and (
                row.computed_at is None
                or row.policy_version != ctx.policy.version
                or row.catalog_version != badges.CATALOG_VERSION
            )
        )
    ):
        await recompute_cupid(session, ctx, account_id, now)
        await session.commit()
        row = await store.reputation_row(session, account_id)
    assert row is not None  # noqa: S101 (the caller is an active account)
    return row


async def earned_badges(session: AsyncSession, account_id: uuid.UUID) -> list[BadgeModel]:
    """Non-revoked badges of the catalog, newest first (catalog order within an instant)."""
    order = {b.id: i for i, b in enumerate(badges.CATALOG)}
    rows = (
        await session.scalars(
            sa.select(BadgeModel)
            .where(BadgeModel.account_id == account_id, BadgeModel.revoked_at.is_(None))
            .execution_options(populate_existing=True)
        )
    ).all()
    known = [b for b in rows if b.badge_id in order]
    return sorted(known, key=lambda b: (-b.granted_at.timestamp(), order[b.badge_id]))


def as_earned(rows: list[BadgeModel]) -> list[s.EarnedBadge]:
    return [s.EarnedBadge(id=b.badge_id, earned_at=b.granted_at) for b in rows]


async def _ranking_status(
    session: AsyncSession, ctx: ReputationContext, row: CupidReputationModel, now: datetime
) -> s.RankingStatus:
    level = LevelId(row.level)
    missing: list[s.RankingMissing] = [
        "level" if m == "level" else "results"
        for m in ranking.missing_for_ranking(level=level, resolved=row.resolved, policy=ctx.policy)
    ]
    if row.frozen:
        missing.append("paused")
    if row.on_hold:
        missing.append("review")
    run = await latest_run(session)
    available = run is not None and run.available
    position: int | None = None
    delta: int | None = None
    if run is not None and available and row.ranking_opt_in:
        entry = (
            await session.scalars(
                live_entries(run.id, now).where(RankingEntryModel.account_id == row.account_id)
            )
        ).one_or_none()
        if entry is not None:
            position = entry.position
            delta = ranking.position_delta(entry.previous_position, entry.position)
    return s.RankingStatus(
        participating=row.ranking_opt_in,
        eligible=ranking.eligible(
            opted_in=True,
            level=level,
            resolved=row.resolved,
            frozen=row.frozen,
            on_hold=row.on_hold,
            policy=ctx.policy,
        ),
        missing=missing,
        available=available,
        position=position,
        position_delta=delta,
    )


async def my_reputation(
    session: AsyncSession, ctx: ReputationContext, account_id: uuid.UUID, now: datetime
) -> s.MyReputation:
    await require_cupid(session, account_id, now)
    row = await current_row(session, ctx, account_id, now)
    stats = stats_of_row(row)
    level = LevelId(row.level)
    next_level, requirements, fraction = levels.progress_to_next(level, stats, ctx.policy)
    past_band = await session.scalar(
        sa.select(SnapshotModel.band)
        .where(
            SnapshotModel.account_id == account_id,
            SnapshotModel.day <= (now - timedelta(days=ctx.policy.trend_window_days)).date(),
        )
        .order_by(SnapshotModel.day.desc())
        .limit(1)
    )
    earned = await earned_badges(session, account_id)
    ever = set(
        (
            await session.scalars(
                sa.select(BadgeModel.badge_id).where(BadgeModel.account_id == account_id)
            )
        ).all()
    )  # revoked ones are never "near": they will not be granted again
    metrics = badges.metrics_of(stats, level_state_of(row), now)
    return s.MyReputation(
        level=level,
        level_since=row.level_since,
        tier=Tier(row.tier),
        trend=messages.trend_of(row.band, past_band),
        message=messages.message_for(
            stats, metrics, ever, frozen=row.frozen, now=now, policy=ctx.policy
        ),
        paused=row.frozen,
        progress=s.LevelProgress(
            next_level=next_level,
            requirements=[
                s.LevelRequirement(id=r.requirement, current=r.current, target=r.target, met=r.met)
                for r in requirements
            ],
            fraction=fraction,
        ),
        stats=s.OwnReputationStats(
            recommendations=row.recommendations,
            connections=row.connections,
            months=row.months,
        ),
        badges_earned=len(earned),
        badges_total=len(badges.CATALOG),
        recent_badges=as_earned(earned[:_RECENT_BADGES]),
        ranking=await _ranking_status(session, ctx, row, now),
        computed_at=row.computed_at,
        policy_version=row.policy_version,
        catalog_version=row.catalog_version,
    )


async def my_history(
    session: AsyncSession, ctx: ReputationContext, account_id: uuid.UUID, now: datetime
) -> s.ReputationHistory:
    await require_cupid(session, account_id, now)
    await current_row(session, ctx, account_id, now)
    snapshots = (
        await session.scalars(
            sa.select(SnapshotModel)
            .where(SnapshotModel.account_id == account_id)
            .order_by(SnapshotModel.day)
        )
    ).all()
    by_month = {f"{x.day.year:04d}-{x.day.month:02d}": x for x in snapshots}  # last one wins
    points = [
        s.ReputationHistoryPoint(month=month, level=LevelId(x.level), tier=Tier(x.tier))
        for month, x in sorted(by_month.items())[-ctx.policy.history_months :]
    ]
    changes = (
        await session.scalars(
            sa.select(LedgerModel)
            .where(
                LedgerModel.account_id == account_id,
                LedgerModel.kind == LedgerKind.LEVEL_CHANGED.value,
            )
            .order_by(LedgerModel.occurred_at.desc(), LedgerModel.id.desc())
            .limit(_LEVEL_CHANGES)
        )
    ).all()
    return s.ReputationHistory(
        points=points,
        level_changes=[
            s.LevelChange(
                at=e.occurred_at,
                from_level=LevelId(e.detail["from"]) if e.detail.get("from") else None,
                to_level=LevelId(e.detail["to"]),
            )
            for e in changes
        ],
    )


async def my_badges(
    session: AsyncSession, ctx: ReputationContext, account_id: uuid.UUID, now: datetime
) -> s.BadgeCatalog:
    await require_cupid(session, account_id, now)
    row = await current_row(session, ctx, account_id, now)
    earned = {b.badge_id: b.granted_at for b in await earned_badges(session, account_id)}
    metrics = badges.metrics_of(stats_of_row(row), level_state_of(row), now)
    return s.BadgeCatalog(
        catalog_version=badges.CATALOG_VERSION,
        items=[
            s.BadgeView(
                id=b.id,
                category=b.category,
                icon=b.icon,
                name=b.name,
                description=b.description,
                how_to=b.how_to,
                earned=b.id in earned,
                earned_at=earned.get(b.id),
                progress=None if b.id in earned else badges.visible_progress(b, metrics),
            )
            for b in badges.CATALOG
        ],
    )


async def set_participation(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    participate: bool,
    now: datetime,
) -> s.RankingStatus:
    await require_cupid(session, account_id, now)
    await current_row(session, ctx, account_id, now)
    await store.lock_cupid(session, account_id)
    row = await store.reputation_row(session, account_id, for_update=True)
    assert row is not None  # noqa: S101
    if participate and not row.ranking_opt_in:
        # Joining the ranking ALWAYS rotates the handle (ADR 0025 §6, review C-02 of Phase 11):
        # a Cupid who left and comes back is never recognisable by a saved handle. If they were
        # also in «Descubrir», they reappear there with the new handle at its next run (≤ 6 h).
        row.handle = uuid.uuid4()
        row.ranking_opt_in = True
        row.opted_in_at = now
        row.updated_at = now
        store.ledger(session, account_id, LedgerKind.RANKING_JOINED, now, ctx.policy.version)
    elif not participate and row.ranking_opt_in:
        row.ranking_opt_in = False
        row.opted_in_at = None
        row.updated_at = now
        await session.execute(
            sa.delete(RankingEntryModel).where(RankingEntryModel.account_id == account_id)
        )
        store.ledger(session, account_id, LedgerKind.RANKING_LEFT, now, ctx.policy.version)
    await session.flush()
    status = await _ranking_status(session, ctx, row, now)
    await session.commit()
    return status


def _encode(run_id: int, position: int, handle: uuid.UUID) -> str:
    raw = f"{run_id}:{position}:{handle.hex}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode(cursor: str) -> tuple[int, int, uuid.UUID]:
    """(run id, position, handle). The cursor pins the run it started on (C-03): a rebuild
    between pages must neither skip nor repeat Cupids."""
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        run, position, handle = raw.split(":")
        run_id, number = int(run), int(position)
        if not 0 < number < 2**31 or not 0 < run_id < 2**62:
            raise ValueError("position")
        return run_id, number, uuid.UUID(hex=handle)
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise invalid_cursor() from exc


async def ranking_page(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    cursor: str | None,
    limit: int,
    now: datetime,
) -> s.RankingPage:
    await require_cupid(session, account_id, now)
    decoded = _decode(cursor) if cursor is not None else None
    after = (decoded[1], decoded[2]) if decoded is not None else None
    if decoded is None:
        run = await latest_run(session)
    else:
        run = await session.get(RankingRunModel, decoded[0])
        if run is None or not run.available:
            raise invalid_cursor()  # the run was purged: the client restarts from the top
    if run is None or not run.available:
        return s.RankingPage(
            available=False,
            generated_at=run.generated_at if run else None,
            total=0,
            items=[],
            next_cursor=None,
            me=None,
        )
    base = live_entries(run.id, now, account_id)
    # `total` ignores the viewer's blocks (C-15): a count that drops would hint at a block.
    everyone = (
        live_entries(run.id, now)
        .where(
            same_cohort(
                cast("sa.ColumnElement[uuid.UUID]", RankingEntryModel.account_id), account_id
            )
        )
        .subquery()
    )
    total = int(await session.scalar(sa.select(sa.func.count()).select_from(everyone)) or 0)
    if total == 0:  # Phase 14: no ranking in this cohort (controlled test / real) yet
        return s.RankingPage(
            available=False,
            generated_at=run.generated_at,
            total=0,
            items=[],
            next_cursor=None,
            me=None,
        )
    page: list[tuple[RankingEntryModel, str]] = []
    order = sa.tuple_(RankingEntryModel.position, RankingEntryModel.handle)
    while len(page) <= limit:  # one extra row tells whether there is a next page
        stmt = base.order_by(RankingEntryModel.position, RankingEntryModel.handle).limit(limit + 1)
        if after is not None:
            stmt = stmt.where(order > sa.tuple_(sa.literal(after[0]), sa.literal(after[1])))
        rows = (await session.scalars(stmt)).all()
        names = await cupid_first_names(session, [e.account_id for e in rows], now.date())
        page.extend((e, names[e.account_id]) for e in rows if e.account_id in names)
        if len(rows) <= limit:
            break
        after = (rows[-1].position, rows[-1].handle)
    items = page[:limit]
    mine = (
        await session.scalars(base.where(RankingEntryModel.account_id == account_id))
    ).one_or_none()
    return s.RankingPage(
        available=True,
        generated_at=run.generated_at,
        total=total,
        items=[
            s.RankingEntry(
                position=e.position,
                handle=e.handle,
                first_name=name,
                level=LevelId(e.level),
                tier=Tier(e.tier),
                featured_badges=[b for b in e.featured if b in badges.BY_ID],
                position_delta=ranking.position_delta(e.previous_position, e.position),
                is_new=e.is_new,
                is_me=e.account_id == account_id,
            )
            for e, name in items
        ],
        next_cursor=_encode(run.id, items[-1][0].position, items[-1][0].handle)
        if len(page) > limit
        else None,
        me=s.RankingMe(position=mine.position, handle=mine.handle) if mine else None,
    )


async def public_recognitions(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> list[Benefit]:
    """Public marks of the Cupid's rewards (only for a Cupid already visible to the viewer)."""
    row = await store.reputation_row(session, account_id)
    if row is None:
        return []
    grants = (await grants_of(session, [account_id])).get(account_id, [])
    held = (await badges_of(session, [account_id])).get(account_id, frozenset())
    return marks_of(grants, level=LevelId(row.level), badges=held, now=now)


async def public_cupid(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    handle: uuid.UUID,
    now: datetime,
) -> s.PublicCupidReputation:
    await require_cupid(session, account_id, now)
    run = await latest_run(session)
    if run is None or not run.available:
        raise cupid_not_found()
    entry = (
        await session.scalars(
            live_entries(run.id, now, account_id).where(RankingEntryModel.handle == handle)
        )
    ).one_or_none()
    if entry is None:
        raise cupid_not_found()
    names = await cupid_first_names(session, [entry.account_id], now.date())
    if entry.account_id not in names:
        raise cupid_not_found()
    return s.PublicCupidReputation(
        handle=entry.handle,
        first_name=names[entry.account_id],
        level=LevelId(entry.level),
        tier=Tier(entry.tier),
        position=entry.position,
        badges=as_earned(await earned_badges(session, entry.account_id)),
        recognitions=await public_recognitions(session, entry.account_id, now),
        is_me=entry.account_id == account_id,
    )


async def _access(
    session: AsyncSession, account_id: uuid.UUID, match_id: uuid.UUID, now: datetime
) -> connection_facts.FeedbackAccess:
    access = await connection_facts.feedback_access(session, account_id, match_id, now)
    if access is None:
        raise match_not_found()
    if not access.accessible:
        raise match_unavailable()
    return access


async def _feedback_view(
    session: AsyncSession, match_id: uuid.UUID, side: str
) -> s.RecommendationFeedbackView:
    row = (
        await session.execute(
            sa.select(FeedbackModel.value, FeedbackModel.updated_at).where(
                FeedbackModel.match_id == match_id, FeedbackModel.side == side
            )
        )
    ).one_or_none()
    if row is None:
        return s.RecommendationFeedbackView(value=None, updated_at=None)
    return s.RecommendationFeedbackView(value=Feedback(row.value), updated_at=row.updated_at)


async def get_feedback(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    match_id: uuid.UUID,
    now: datetime,
) -> s.RecommendationFeedbackView:
    access = await _access(session, account_id, match_id, now)
    return await _feedback_view(session, match_id, access.side)


async def put_feedback(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    match_id: uuid.UUID,
    value: Feedback,
    now: datetime,
) -> s.RecommendationFeedbackView:
    access = await _access(session, account_id, match_id, now)
    # Serialised with blocks and measures, then authorised again under the lock.
    await lock_interaction(session, access.account_low, access.account_high)
    access = await _access(session, account_id, match_id, now)
    stmt = pg_insert(FeedbackModel).values(
        match_id=match_id,
        side=access.side,
        value=value.value,
        created_at=now,
        updated_at=now,
    )
    changed = await session.scalar(
        stmt.on_conflict_do_update(
            index_elements=[FeedbackModel.match_id, FeedbackModel.side],
            set_={"value": stmt.excluded.value, "updated_at": stmt.excluded.updated_at},
            where=FeedbackModel.value != stmt.excluded.value,
        ).returning(FeedbackModel.match_id)
    )
    if changed is not None:
        cupids = await connection_facts.cupids_for_matches(session, [match_id])
        await store.mark_dirty(session, cupids, "feedback", now)
    view = await _feedback_view(session, match_id, access.side)
    await session.commit()
    return view
