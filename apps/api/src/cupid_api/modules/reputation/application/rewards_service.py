"""Use cases behind the rewards and «Descubrir Cupidos» routes (Phase 11, contract 11 §5).

Identity ONLY from the access token. Nothing here lets a client grant, activate, extend or revoke
a reward, choose a slot or change anybody's exposure: the only writes are the caller's own
«seen» marks and their voluntary participation in «Descubrir Cupidos».
"""

import base64
import binascii
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.profiles.application.reputation_facts import cupid_first_names
from cupid_api.modules.reputation.application import store
from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.application.errors import (
    cupid_not_found,
    invalid_cursor,
    reward_not_found,
)
from cupid_api.modules.reputation.application.ranking import latest_run, live_entries
from cupid_api.modules.reputation.application.rewards import (
    badges_of,
    grants_of,
    in_fraud_cooldown,
    marks_of,
)
from cupid_api.modules.reputation.application.service import (
    as_earned,
    current_row,
    earned_badges,
    require_cupid,
)
from cupid_api.modules.reputation.application.spotlight import (
    active_sections,
    latest_spotlight_run,
    live_spotlight_entries,
)
from cupid_api.modules.reputation.domain import badges, rewards, spotlight
from cupid_api.modules.reputation.domain.rewards import RewardState
from cupid_api.modules.reputation.domain.spotlight import SpotlightSection
from cupid_api.modules.reputation.domain.vocabulary import LedgerKind, LevelId, Tier
from cupid_api.modules.reputation.infrastructure.models import (
    BadgeModel,
    CupidReputationModel,
    RankingEntryModel,
    RewardModel,
    SpotlightEntryModel,
)
from cupid_api.modules.reputation.presentation import schemas as s

_HELD = (RewardState.ACTIVE, RewardState.UNLOCKED)
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class _Facts:
    """What the state of the caller's grants depends on."""

    level: LevelId
    badges: frozenset[str]
    paused: bool
    now: datetime


async def _facts(session: AsyncSession, row: CupidReputationModel, now: datetime) -> _Facts:
    held = (await badges_of(session, [row.account_id])).get(row.account_id, frozenset())
    return _Facts(LevelId(row.level), held, row.frozen, now)


def _state(grant: RewardModel, facts: _Facts) -> RewardState:
    return rewards.state_of(
        rewards.BY_ID[grant.reward_id],
        granted=True,
        revoked=grant.revoked_at is not None,
        ends_at=grant.ends_at,
        level=facts.level,
        badges=facts.badges,
        paused=facts.paused,
        now=facts.now,
    )


def _grant_view(grant: RewardModel, facts: _Facts) -> s.RewardGrantView:
    reason = grant.revoke_reason
    return s.RewardGrantView(
        id=grant.id,
        reward_id=grant.reward_id,
        occurrence=grant.occurrence,
        state=_state(grant, facts),
        unlocked_at=grant.unlocked_at,
        starts_at=grant.starts_at,
        ends_at=grant.ends_at,
        revoked_at=grant.revoked_at,
        revoke_reason=rewards.public_reason(rewards.RewardRevokeReason(reason)) if reason else None,
        seen=grant.seen_at is not None,
    )


def _relevant(grants: list[RewardModel], facts: _Facts) -> RewardModel | None:
    """The grant that describes a reward: a held one (longest window first), else the newest."""
    held = [g for g in grants if _state(g, facts) in _HELD]
    if held:
        return max(held, key=lambda g: (g.ends_at or g.unlocked_at, g.unlocked_at))
    return grants[0] if grants else None  # newest first


def _reward_view(
    reward: rewards.RewardDefinition,
    grants: list[RewardModel],
    facts: _Facts,
    cooldown: bool,
) -> s.RewardView:
    current = _relevant(grants, facts)
    if current is not None:
        state = _state(current, facts)
    else:
        state = rewards.state_of(
            reward,
            granted=False,
            revoked=False,
            ends_at=None,
            level=facts.level,
            badges=facts.badges,
            paused=facts.paused or cooldown,  # nothing is «available» while nothing is granted
            now=facts.now,
        )
    return s.RewardView(
        id=reward.id,
        category=reward.category,
        kind=reward.kind,
        benefit=reward.benefit,
        icon=reward.icon,
        name=reward.name,
        description=reward.description,
        benefit_text=reward.benefit_text,
        how_to=reward.how_to,
        duration_days=reward.duration_days,
        repeatable=reward.repeatable,
        public=reward.benefit in rewards.PUBLIC_MARKS,
        state=state,
        requirements=[
            s.RewardRequirementView(
                kind=q.kind,
                level=q.level,
                badge=q.badge,
                met=rewards.requirement_met(q, facts.level, facts.badges),
            )
            for q in reward.requires
        ],
        current=_grant_view(current, facts) if current is not None else None,
        times_unlocked=sum(1 for g in grants if g.revoked_at is None),
    )


def _next_reward(
    items: list[s.RewardView], facts: _Facts, revoked_badges: frozenset[str]
) -> str | None:
    """The closest locked reward: first those with a level requirement, by fewest levels to go
    (ties: catalog order); badge-only rewards only when no level one is locked. A reward whose
    maximum level is already passed, or that needs a revoked badge (never granted again, review
    C-04), can no longer be reached."""
    best: tuple[bool, int, int, str] | None = None
    for index, item in enumerate(items):
        if item.state != RewardState.LOCKED:
            continue
        if any(q.badge in revoked_badges for q in item.requirements if q.badge is not None):
            continue
        if any(
            q.kind == rewards.RequirementKind.MAX_LEVEL and not q.met for q in item.requirements
        ):
            continue
        minimum = [
            int(q.level)
            for q in item.requirements
            if q.kind == rewards.RequirementKind.MIN_LEVEL and q.level is not None
        ]
        gap = max(0, max(minimum) - int(facts.level)) if minimum else 0
        key = (not minimum, gap, index, item.id)
        if best is None or key < best:
            best = key
    return best[3] if best else None


async def _spotlight_status(
    session: AsyncSession, row: CupidReputationModel, now: datetime
) -> s.SpotlightStatus:
    account_id = row.account_id
    sections = (await active_sections(session, [account_id], now)).get(account_id, frozenset())
    ready = account_id in await cupid_first_names(session, [account_id], now.date())
    featured_now: SpotlightSection | None = None
    run = await latest_spotlight_run(session)
    if run is not None and ready:
        entry = (
            await session.scalars(
                live_spotlight_entries(run.id, now).where(
                    SpotlightEntryModel.account_id == account_id
                )
            )
        ).one_or_none()
        if entry is not None:
            featured_now = SpotlightSection(entry.section)
    missing: list[Literal["reward", "participation", "paused", "review", "profile"]] = []
    if not sections:
        missing.append("reward")
    if not row.spotlight_opt_in:
        missing.append("participation")
    if row.frozen:
        missing.append("paused")
    if row.on_hold:
        missing.append("review")
    if not ready:
        missing.append("profile")
    return s.SpotlightStatus(
        participating=row.spotlight_opt_in,
        eligible_sections=[x for x in SpotlightSection if x in sections],
        featured_now=featured_now,
        missing=missing,
    )


async def _my_grants(session: AsyncSession, account_id: uuid.UUID) -> list[RewardModel]:
    """Grants of rewards in the catalog, newest first."""
    grants = (await grants_of(session, [account_id])).get(account_id, [])
    return [g for g in grants if g.reward_id in rewards.BY_ID]


async def _revoked_badges(session: AsyncSession, account_id: uuid.UUID) -> frozenset[str]:
    rows = await session.scalars(
        sa.select(BadgeModel.badge_id).where(
            BadgeModel.account_id == account_id, BadgeModel.revoked_at.is_not(None)
        )
    )
    return frozenset(rows.all())


async def overview(
    session: AsyncSession, ctx: ReputationContext, account_id: uuid.UUID, now: datetime
) -> s.RewardsOverview:
    await require_cupid(session, account_id, now)
    row = await current_row(session, ctx, account_id, now)
    facts = await _facts(session, row, now)
    cooldown = await in_fraud_cooldown(session, ctx, account_id, now)
    grants = await _my_grants(session, account_id)
    items = [
        _reward_view(reward, [g for g in grants if g.reward_id == reward.id], facts, cooldown)
        for reward in rewards.CATALOG
    ]
    since = now - timedelta(days=ctx.rewards.celebrate_days)
    return s.RewardsOverview(
        catalog_version=rewards.CATALOG_VERSION,
        policy_version=ctx.rewards.version,
        paused=facts.paused,
        on_hold=cooldown and not facts.paused,
        level=facts.level,
        items=items,
        active_count=sum(1 for i in items if i.state == RewardState.ACTIVE),
        unlocked_count=sum(1 for i in items if i.times_unlocked),
        next_reward=None
        if facts.paused or cooldown
        else _next_reward(items, facts, await _revoked_badges(session, account_id)),
        celebrate=[
            _grant_view(g, facts)
            for g in grants
            if g.seen_at is None
            and g.revoked_at is None
            and g.unlocked_at > since
            and _state(g, facts) in _HELD
        ],
        spotlight=await _spotlight_status(session, row, now),
    )


async def detail(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    reward_id: str,
    now: datetime,
) -> s.RewardDetail:
    await require_cupid(session, account_id, now)
    reward = rewards.BY_ID.get(reward_id)
    if reward is None:
        raise reward_not_found()
    facts = await _facts(session, await current_row(session, ctx, account_id, now), now)
    cooldown = await in_fraud_cooldown(session, ctx, account_id, now)
    grants = [g for g in await _my_grants(session, account_id) if g.reward_id == reward_id]
    return s.RewardDetail(
        reward=_reward_view(reward, grants, facts, cooldown),
        grants=[_grant_view(g, facts) for g in grants],
    )


def _encode(grant: RewardModel) -> str:
    micros = (grant.unlocked_at - _EPOCH) // timedelta(microseconds=1)
    raw = f"{micros}:{grant.id.hex}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        micros, ident = raw.split(":")
        return _EPOCH + timedelta(microseconds=int(micros)), uuid.UUID(hex=ident)
    except (ValueError, OverflowError, binascii.Error, UnicodeDecodeError) as exc:
        raise invalid_cursor() from exc


async def history(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    cursor: str | None,
    limit: int,
    now: datetime,
) -> s.RewardHistoryPage:
    await require_cupid(session, account_id, now)
    after = _decode(cursor) if cursor is not None else None
    facts = await _facts(session, await current_row(session, ctx, account_id, now), now)
    size = min(limit, ctx.rewards.history_max_page_size)
    g = RewardModel
    stmt = (
        sa.select(g)
        .where(g.account_id == account_id, g.reward_id.in_(list(rewards.BY_ID)))
        .order_by(g.unlocked_at.desc(), g.id)
        .limit(size + 1)
        .execution_options(populate_existing=True)
    )
    if after is not None:
        at, ident = after
        stmt = stmt.where(sa.or_(g.unlocked_at < at, sa.and_(g.unlocked_at == at, g.id > ident)))
    rows = list((await session.scalars(stmt)).all())
    page = rows[:size]
    return s.RewardHistoryPage(
        items=[_grant_view(x, facts) for x in page],
        next_cursor=_encode(page[-1]) if len(rows) > size else None,
    )


async def mark_seen(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    grant_ids: list[uuid.UUID],
    now: datetime,
) -> s.RewardsSeenOut:
    await require_cupid(session, account_id, now)
    # Someone else's or unknown ids simply match nothing: no IDOR and no oracle.
    marked = await session.execute(
        sa.update(RewardModel)
        .where(
            RewardModel.id.in_(grant_ids[: ctx.rewards.seen_batch_max]),
            RewardModel.account_id == account_id,
            RewardModel.seen_at.is_(None),
        )
        .values(seen_at=now)
        .returning(RewardModel.id)
        .execution_options(synchronize_session=False)
    )
    count = len(marked.all())
    await session.commit()
    return s.RewardsSeenOut(acknowledged=count)


async def set_spotlight_participation(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    participate: bool,
    now: datetime,
) -> s.SpotlightStatus:
    await require_cupid(session, account_id, now)
    await current_row(session, ctx, account_id, now)
    await store.lock_cupid(session, account_id)
    row = await store.reputation_row(session, account_id, for_update=True)
    assert row is not None  # noqa: S101 (current_row created it)
    if participate != row.spotlight_opt_in:
        if participate and not row.ranking_opt_in:
            row.handle = uuid.uuid4()  # fresh handle when coming from no public presence
        row.spotlight_opt_in = participate
        row.spotlight_opted_in_at = now if participate else None
        row.updated_at = now
        kind = LedgerKind.SPOTLIGHT_JOINED if participate else LedgerKind.SPOTLIGHT_LEFT
        store.ledger(session, account_id, kind, now, ctx.policy.version)
    await session.flush()
    status = await _spotlight_status(session, row, now)
    await session.commit()
    return status


async def discover(
    session: AsyncSession, ctx: ReputationContext, account_id: uuid.UUID, now: datetime
) -> s.DiscoverPage:
    await require_cupid(session, account_id, now)
    run = await latest_spotlight_run(session)
    if run is None:
        return s.DiscoverPage(available=False, generated_at=None, next_refresh_at=None, sections=[])
    entries = (await session.scalars(live_spotlight_entries(run.id, now, account_id))).all()
    ids = [e.account_id for e in entries]
    names = await cupid_first_names(session, ids, now.date())
    found = await session.scalars(
        sa.select(CupidReputationModel)
        .where(CupidReputationModel.account_id.in_(ids))
        .execution_options(populate_existing=True)
    )
    rows = {r.account_id: r for r in found.all()}
    held = await badges_of(session, ids)
    grants = await grants_of(session, ids)

    def card(entry: SpotlightEntryModel) -> s.SpotlightCupid:
        row = rows[entry.account_id]
        earned = held.get(entry.account_id, frozenset())
        return s.SpotlightCupid(
            handle=entry.handle,
            first_name=names[entry.account_id],
            level=LevelId(row.level),
            tier=Tier(row.tier),
            featured_badges=badges.featured(
                [b for b in earned if b in badges.BY_ID], ctx.policy.featured_badges
            ),
            recognitions=marks_of(
                grants.get(entry.account_id, []),
                level=LevelId(row.level),
                badges=earned,
                now=now,
            ),
        )

    sections: list[s.DiscoverSection] = []
    for section in SpotlightSection:
        by_handle = {
            e.handle: e for e in entries if e.section == section.value and e.account_id in names
        }
        order = spotlight.viewer_order(list(by_handle), account_id, run.id)
        if order:
            sections.append(
                s.DiscoverSection(id=section, items=[card(by_handle[h]) for h in order])
            )
    return s.DiscoverPage(
        available=bool(sections),
        generated_at=run.generated_at,
        next_refresh_at=run.generated_at + timedelta(hours=ctx.rewards.refresh_hours),
        sections=sections,
    )


async def public_card(
    session: AsyncSession,
    ctx: ReputationContext,
    account_id: uuid.UUID,
    handle: uuid.UUID,
    now: datetime,
) -> s.PublicCupidReputation:
    """Public card of a handle that is LIVE in the ranking or in «Descubrir Cupidos»."""
    await require_cupid(session, account_id, now)
    ranked: RankingEntryModel | None = None
    run = await latest_run(session)
    if run is not None and run.available:
        ranked = (
            await session.scalars(
                live_entries(run.id, now, account_id).where(RankingEntryModel.handle == handle)
            )
        ).one_or_none()
    featured: SpotlightEntryModel | None = None
    spot = await latest_spotlight_run(session)
    if spot is not None:
        featured = (
            await session.scalars(
                live_spotlight_entries(spot.id, now, account_id, include_viewer=True).where(
                    SpotlightEntryModel.handle == handle
                )
            )
        ).one_or_none()
    if ranked is not None:
        target = ranked.account_id
    elif featured is not None:
        target = featured.account_id
    else:
        raise cupid_not_found()
    names = await cupid_first_names(session, [target], now.date())
    row = await store.reputation_row(session, target)
    if target not in names or row is None:
        raise cupid_not_found()
    held = (await badges_of(session, [target])).get(target, frozenset())
    grants = (await grants_of(session, [target])).get(target, [])
    return s.PublicCupidReputation(
        handle=handle,
        first_name=names[target],
        level=LevelId(ranked.level if ranked else row.level),
        tier=Tier(ranked.tier if ranked else row.tier),
        position=ranked.position if ranked else None,
        badges=as_earned(await earned_badges(session, target)),
        recognitions=marks_of(grants, level=LevelId(row.level), badges=held, now=now),
        spotlight=SpotlightSection(featured.section) if featured else None,
        is_me=target == account_id,
    )
