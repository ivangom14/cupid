"""Idempotent capture of real facts into `notification_events` (ADR 0027 §2, contract 12 §2.3).

The rows of the source tables ARE the transactional outbox. One transaction per source, with its
cursor locked. Each pass reads what is after the cursor OR recent (overlap window, so a late
commit with a lower id is not lost) and inserts with `ON CONFLICT (dedupe_key) DO NOTHING`, so
reading again is harmless. No business module knows about notifications.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.chat.application import notification_facts as chat_facts
from cupid_api.modules.connections.application import notification_facts as connection_facts
from cupid_api.modules.identity.application import notification_facts as identity_facts
from cupid_api.modules.moderation.application import notification_facts as moderation_facts
from cupid_api.modules.notifications.application.context import NotificationsContext
from cupid_api.modules.notifications.application.cursors import due, locked_cursor
from cupid_api.modules.notifications.domain.catalog import (
    NOTICE_FAMILY_OF_ACTION,
    SECURITY_EVENT_KIND,
    NotificationKind,
)
from cupid_api.modules.notifications.domain.policy import DEFAULT_POLICY, impact_digest_at
from cupid_api.modules.notifications.infrastructure.models import NotificationEventModel
from cupid_api.modules.reputation.application import notification_facts as reputation_facts

logger = logging.getLogger("cupid_api.notifications")

OVERLAP = timedelta(minutes=2)
BATCH = 500
EXPIRING_WITHIN = timedelta(hours=48)
WINDOWS_EVERY = timedelta(minutes=10)
RANKING_TOP = 3


@dataclass(frozen=True, slots=True)
class Job:
    kind: NotificationKind
    recipient: uuid.UUID
    key: str
    source: str
    occurred_at: datetime
    refs: dict[str, Any] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    not_before: datetime | None = None


async def queue(session: AsyncSession, jobs: Iterable[Job], now: datetime) -> int:
    """Insert the jobs of active accounts; duplicates (by `dedupe_key`) are ignored.

    Facts older than the capture horizon are dropped: their event (and dedupe key) may have been
    purged already, and re-reading an old window must never notify twice (review C-01).
    """
    horizon = now - DEFAULT_POLICY.capture_horizon
    wanted = [j for j in jobs if j.occurred_at >= horizon]
    if not wanted:
        return 0
    active = await identity_facts.active_accounts(session, {j.recipient for j in wanted})
    values = [
        {
            "kind": j.kind.value,
            "recipient_id": j.recipient,
            "dedupe_key": j.key,
            "refs": j.refs,
            "params": j.params,
            "source": j.source,
            "occurred_at": j.occurred_at,
            "next_attempt_at": max(now, j.not_before) if j.not_before else now,
        }
        for j in wanted
        if j.recipient in active
    ]
    if not values:
        return 0
    result = await session.execute(
        pg_insert(NotificationEventModel)
        .values(values)
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(NotificationEventModel.id)
    )
    return len(result.all())


# ---- sources ordered by id --------------------------------------------------------------------


async def _connection_events(
    session: AsyncSession, ctx: NotificationsContext, now: datetime
) -> int:
    cursor = await locked_cursor(
        session, "connection_events", now, end_id=await connection_facts.latest_event_id(session)
    )
    position, floor = cursor.position or 0, cursor.floor_position or 0
    since, page, total = now - OVERLAP, 0, 0
    while True:
        rows = await connection_facts.events_after(
            session,
            page_after=page,
            position=position,
            since=since,
            floor=floor,
            limit=BATCH,
        )
        if not rows:
            break
        total += await queue(session, await _connection_jobs(session, rows), now)
        page = rows[-1].id
        if len(rows) < BATCH:
            break
    cursor.position = max(position, page)
    cursor.updated_at = now
    return total


async def _connection_jobs(
    session: AsyncSession, rows: list[connection_facts.ConnectionEventRow]
) -> list[Job]:
    recommendations = [r for r in rows if r.kind == "recommendation_created" and r.opportunity_id]
    matches = [r for r in rows if r.kind == "match_created" and r.match_id]
    participations = await connection_facts.participations_of(
        session, {r.opportunity_id for r in recommendations if r.opportunity_id}
    )
    match_ids = [r.match_id for r in matches if r.match_id]
    members = await connection_facts.members_of_matches(session, match_ids)
    cupids = await connection_facts.impact_cupids(session, match_ids)
    jobs: list[Job] = []
    for r in recommendations:
        assert r.opportunity_id is not None  # noqa: S101
        for participation_id, account_id in participations.get(r.opportunity_id, []):
            jobs.append(
                Job(
                    NotificationKind.RECOMMENDATION_NEW,
                    account_id,
                    f"rec:{participation_id}",
                    "connection_events",
                    r.occurred_at,
                    refs={"participationId": str(participation_id)},
                )
            )
    for r in matches:
        assert r.match_id is not None  # noqa: S101
        for account_id in members.get(r.match_id, ()):
            jobs.append(
                Job(
                    NotificationKind.MATCH_NEW,
                    account_id,
                    f"match:{r.match_id}:{account_id}",
                    "connection_events",
                    r.occurred_at,
                    refs={"matchId": str(r.match_id)},
                )
            )
        # The Cupid never receives the match id: the refs are empty (the key is internal).
        for cupid_id in sorted(cupids.get(r.match_id, set())):
            jobs.append(
                Job(
                    NotificationKind.CUPID_IMPACT,
                    cupid_id,
                    f"impact:{r.match_id}:{cupid_id}",
                    "connection_events",
                    r.occurred_at,
                    not_before=impact_digest_at(r.occurred_at),
                )
            )
    return jobs


async def _security_events(session: AsyncSession, ctx: NotificationsContext, now: datetime) -> int:
    cursor = await locked_cursor(
        session,
        "security_events",
        now,
        end_id=await identity_facts.latest_security_event_id(session),
    )
    position, floor = cursor.position or 0, cursor.floor_position or 0
    since, page, total = now - OVERLAP, 0, 0
    while True:
        rows = await identity_facts.security_events_after(
            session,
            tuple(SECURITY_EVENT_KIND),
            page_after=page,
            position=position,
            since=since,
            floor=floor,
            limit=BATCH,
        )
        if not rows:
            break
        jobs: list[Job] = []
        for r in rows:
            kind = SECURITY_EVENT_KIND[r.event_type]
            if kind == NotificationKind.ACCOUNT_NEW_LOGIN and not (
                await identity_facts.had_session_before(session, r.account_id, r.created_at)
            ):
                continue
            jobs.append(Job(kind, r.account_id, f"sec:{r.id}", "security_events", r.created_at))
        total += await queue(session, jobs, now)
        page = rows[-1].id
        if len(rows) < BATCH:
            break
    cursor.position = max(position, page)
    cursor.updated_at = now
    return total


async def _ledger(session: AsyncSession, ctx: NotificationsContext, now: datetime) -> int:
    cursor = await locked_cursor(
        session,
        "reputation_ledger",
        now,
        end_id=await reputation_facts.latest_ledger_id(session),
    )
    position, floor = cursor.position or 0, cursor.floor_position or 0
    since, page, total = now - OVERLAP, 0, 0
    while True:
        rows = await reputation_facts.ledger_after(
            session,
            page_after=page,
            position=position,
            since=since,
            floor=floor,
            limit=BATCH,
        )
        if not rows:
            break
        total += await queue(session, await _ledger_jobs(session, rows), now)
        page = rows[-1].id
        if len(rows) < BATCH:
            break
    cursor.position = max(position, page)
    cursor.updated_at = now
    return total


async def _ledger_jobs(session: AsyncSession, rows: list[reputation_facts.LedgerRow]) -> list[Job]:
    keys = {
        (r.account_id, str(r.detail.get("reward")), str(r.detail.get("occurrence")))
        for r in rows
        if r.kind == "reward_granted"
    }
    ends = await reputation_facts.window_ends(session, keys)
    jobs: list[Job] = []
    for r in rows:
        account, detail = r.account_id, r.detail
        if r.kind == "level_changed":
            level, before = detail.get("to"), detail.get("from") or 1
            if not isinstance(level, int) or level < 2 or level <= int(before):
                continue
            name = reputation_facts.level_name(level)
            if name is None:
                continue
            jobs.append(
                Job(
                    NotificationKind.REPUTATION_LEVEL_UP,
                    account,
                    f"level:{account}:{level}",
                    "reputation_ledger",
                    r.occurred_at,
                    params={"name": name},
                )
            )
        elif r.kind == "badge_granted":
            badge = str(detail.get("badge"))
            name = reputation_facts.badge_name(badge)
            if name is None:
                continue
            jobs.append(
                Job(
                    NotificationKind.REPUTATION_BADGE,
                    account,
                    f"badge:{account}:{badge}",
                    "reputation_ledger",
                    r.occurred_at,
                    params={"name": name},
                )
            )
        else:
            reward, occurrence = str(detail.get("reward")), str(detail.get("occurrence"))
            name = reputation_facts.reward_name(reward)
            if name is None:
                continue
            params: dict[str, Any] = {"name": name}
            granted = r.kind == "reward_granted"
            if granted and (end := ends.get((account, reward, occurrence))) is not None:
                params["until"] = end.date().isoformat()
            prefix = "reward" if granted else "reward-revoked"
            jobs.append(
                Job(
                    NotificationKind.REWARD_UNLOCKED
                    if granted
                    else NotificationKind.REWARD_REVOKED,
                    account,
                    f"{prefix}:{account}:{reward}:{occurrence}",
                    "reputation_ledger",
                    r.occurred_at,
                    refs={"rewardId": reward},
                    params=params,
                )
            )
    return jobs


# ---- state-based sources ----------------------------------------------------------------------


async def _ranking(session: AsyncSession, ctx: NotificationsContext, now: datetime) -> int:
    latest = await reputation_facts.latest_ranking_run_id(session)
    cursor = await locked_cursor(session, "ranking", now, end_id=latest)
    total = 0
    if latest > (cursor.position or 0):
        top = await reputation_facts.top_of_run(session, latest, now, RANKING_TOP)
        entering = top - await reputation_facts.previous_top(session, latest, RANKING_TOP)
        total = await queue(
            session,
            [
                Job(
                    NotificationKind.REPUTATION_RANKING_TOP,
                    account,
                    f"rank:{account}:{latest}",
                    "ranking",
                    now,
                )
                for account in sorted(entering)
            ],
            now,
        )
        cursor.position = latest
    cursor.updated_at = now
    return total


async def _windows(session: AsyncSession, ctx: NotificationsContext, now: datetime) -> int:
    if not await due(session, "windows", now, WINDOWS_EVERY):
        return 0
    windows = await reputation_facts.expiring_windows(session, now, now + EXPIRING_WITHIN, BATCH)
    jobs = []
    for w in windows:
        name = reputation_facts.reward_name(w.reward_id)
        if name is None:
            continue
        jobs.append(
            Job(
                NotificationKind.REWARD_EXPIRING,
                w.account_id,
                f"reward-expiring:{w.grant_id}",
                "windows",
                now,
                refs={"rewardId": w.reward_id},
                params={"name": name, "until": w.ends_at.date().isoformat()},
            )
        )
    return await queue(session, jobs, now)


# ---- sources ordered by instant ---------------------------------------------------------------


def _since(position_at: datetime | None, floor_at: datetime | None, now: datetime) -> datetime:
    floor = floor_at or now
    return max((position_at or floor) - OVERLAP, floor)


async def _chat(session: AsyncSession, ctx: NotificationsContext, now: datetime) -> int:
    cursor = await locked_cursor(session, "chat", now)
    since = _since(cursor.position_at, cursor.floor_at, now)
    after: tuple[datetime, uuid.UUID] | None = None
    newest, total = cursor.position_at, 0
    while True:
        rows, after = await chat_facts.unread_since(session, since, after=after, limit=BATCH)
        total += await queue(
            session,
            [
                Job(
                    NotificationKind.CHAT_MESSAGE,
                    r.recipient_id,
                    f"chat:{r.match_id}:{r.recipient_id}:{r.last_seq}",
                    "chat",
                    r.last_message_at,
                    refs={"matchId": str(r.match_id), "seq": r.last_seq, "unread": r.unread},
                    params={"count": r.unread},
                )
                for r in rows
            ],
            now,
        )
        seen = [r.last_message_at for r in rows] + ([after[0]] if after else [])
        if seen:
            newest = max([*seen, newest or seen[0]])
        if after is None:
            break
    cursor.position_at = newest
    cursor.updated_at = now
    return total


async def _measures(session: AsyncSession, ctx: NotificationsContext, now: datetime) -> int:
    cursor = await locked_cursor(session, "moderation_actions", now)
    since = _since(cursor.position_at, cursor.floor_at, now)
    after: tuple[datetime, uuid.UUID] | None = None
    newest, total = cursor.position_at, 0
    while True:
        rows = await moderation_facts.measures_after(session, since, after=after, limit=BATCH)
        if not rows:
            break
        jobs = []
        for r in rows:
            family = NOTICE_FAMILY_OF_ACTION.get(r.kind)
            if family is None:
                continue
            jobs.append(
                Job(
                    NotificationKind.MODERATION_NOTICE,
                    r.account_id,
                    f"measure:{r.action_id}",
                    "moderation_actions",
                    r.created_at,
                    params={"family": family.value},
                )
            )
        total += await queue(session, jobs, now)
        after = (rows[-1].created_at, rows[-1].action_id)
        newest = max(newest or after[0], after[0])
        if len(rows) < BATCH:
            break
    cursor.position_at = newest
    cursor.updated_at = now
    return total


async def _appeals(session: AsyncSession, ctx: NotificationsContext, now: datetime) -> int:
    cursor = await locked_cursor(session, "moderation_appeals", now)
    since = _since(cursor.position_at, cursor.floor_at, now)
    after: tuple[datetime, uuid.UUID] | None = None
    newest, total = cursor.position_at, 0
    while True:
        rows = await moderation_facts.appeals_resolved_after(
            session, since, after=after, limit=BATCH
        )
        if not rows:
            break
        total += await queue(
            session,
            [
                Job(
                    NotificationKind.MODERATION_APPEAL_RESOLVED,
                    r.account_id,
                    f"appeal:{r.appeal_id}",
                    "moderation_appeals",
                    r.resolved_at,
                )
                for r in rows
            ],
            now,
        )
        after = (rows[-1].resolved_at, rows[-1].appeal_id)
        newest = max(newest or after[0], after[0])
        if len(rows) < BATCH:
            break
    cursor.position_at = newest
    cursor.updated_at = now
    return total


_Step = Callable[[AsyncSession, NotificationsContext, datetime], Awaitable[int]]

SOURCES: tuple[tuple[str, _Step], ...] = (
    ("connections", _connection_events),
    ("chat", _chat),
    ("ledger", _ledger),
    ("ranking", _ranking),
    ("windows", _windows),
    ("security", _security_events),
    ("measures", _measures),
    ("appeals", _appeals),
)


async def capture(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: NotificationsContext, now: datetime
) -> dict[str, int]:
    """One pass over every source, one transaction each; a failing source never blocks the rest."""
    out: dict[str, int] = {}
    for name, step in SOURCES:
        try:
            async with sessionmaker() as session:
                out[name] = await step(session, ctx, now)
                await session.commit()
        except Exception as exc:
            out[name] = 0
            logger.error(
                "notification capture failed",
                extra={"source": name, "error": type(exc).__name__},
            )
    return out
