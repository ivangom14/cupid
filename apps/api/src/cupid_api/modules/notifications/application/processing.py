"""Turns pending events into in-app notifications and push deliveries (contract 12 §2.4).

One transaction per event: account row (FOR SHARE, so a concurrent deletion erases what we
create) -> advisory lock of the recipient -> event row (SKIP LOCKED). Everything is revalidated
live: the fact may no longer be true. Nothing here ever talks to the provider.
"""

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.chat.application import notification_facts as chat_facts
from cupid_api.modules.connections.application import notification_facts as connection_facts
from cupid_api.modules.identity.application import notification_facts as identity_facts
from cupid_api.modules.notifications.application import preference_store
from cupid_api.modules.notifications.application.context import NotificationsContext
from cupid_api.modules.notifications.domain.catalog import (
    KindSpec,
    NotificationCategory,
    NotificationChannel,
    NotificationKind,
    NotificationPriority,
    NotificationTargetKind,
    spec_of,
)
from cupid_api.modules.notifications.domain.devices import DELIVERABLE_PERMISSIONS, DeviceStatus
from cupid_api.modules.notifications.domain.policy import (
    PushFacts,
    SkipReason,
    in_quiet_hours,
    next_retry,
    push_decision,
    push_not_before,
)
from cupid_api.modules.notifications.domain.rendering import PushMode
from cupid_api.modules.notifications.infrastructure.models import (
    DeliveryModel,
    DeviceModel,
    NotificationEventModel,
    NotificationModel,
)
from cupid_api.modules.safety.application.policy import safety_of

logger = logging.getLogger("cupid_api.notifications")

_E = NotificationEventModel
_N = NotificationModel
_D = DeliveryModel

PROCESS_BATCH = 500
DEFER = timedelta(seconds=5)
_OPEN = ("pending", "processing")


class _Busy(Exception):
    """A delivery of the same group is being sent right now: try again in a moment."""


def group_key_of(spec: KindSpec, account_id: uuid.UUID, refs: dict[str, Any]) -> str | None:
    """Key that merges pushes not yet sent (and, for grouped kinds, unread notifications)."""
    if spec.kind == NotificationKind.CHAT_MESSAGE:
        return f"chat:{refs.get('matchId')}"
    if spec.group_window is None:
        return None
    return f"{spec.kind.value}:{account_id}"


def target_of(spec: KindSpec, refs: dict[str, Any]) -> tuple[NotificationTargetKind, str | None]:
    key = {
        NotificationTargetKind.CONNECTION: "matchId",
        NotificationTargetKind.CONVERSATION: "matchId",
        NotificationTargetKind.REWARD: "rewardId",
    }.get(spec.target)
    if key is None:
        return spec.target, None
    ref = refs.get(key)
    return spec.target, None if ref is None else str(ref)[:64]


def lock_key(namespace: str, value: object) -> sa.Select[Any]:
    return sa.select(
        sa.func.pg_advisory_xact_lock(sa.func.hashtextextended(f"{namespace}:{value}", 0))
    )


async def _revalidate(
    session: AsyncSession, event: _E, spec: KindSpec, now: datetime
) -> SkipReason | None:
    recipient = event.recipient_id
    if (await safety_of(session, recipient, now)).suspended and (
        spec.category != NotificationCategory.ACCOUNT
    ):
        return SkipReason.RECIPIENT_INACTIVE
    kind = spec.kind
    if kind == NotificationKind.RECOMMENDATION_NEW:
        wanted = uuid.UUID(str(event.refs["participationId"]))
        if not await connection_facts.pending_participations(session, recipient, [wanted], now):
            return SkipReason.UNAVAILABLE
    elif kind in (NotificationKind.MATCH_NEW, NotificationKind.CHAT_MESSAGE):
        match_id = uuid.UUID(str(event.refs["matchId"]))
        if not await connection_facts.available_matches(session, recipient, [match_id], now):
            return SkipReason.UNAVAILABLE
        if kind == NotificationKind.CHAT_MESSAGE:
            state = await chat_facts.conversation_state(session, recipient, match_id)
            if state is None or state.unread <= 0 or state.read_seq >= int(event.refs["seq"]):
                return SkipReason.READ
    if spec.min_interval is not None:
        recent = await session.scalar(
            sa.select(_E.id)
            .where(
                _E.recipient_id == recipient,
                _E.kind == kind.value,
                _E.status == "processed",
                _E.processed_at > now - spec.min_interval,
            )
            .limit(1)
        )
        if recent is not None:
            return SkipReason.CAP_KIND
    return None


async def _in_app(
    session: AsyncSession, ctx: NotificationsContext, event: _E, spec: KindSpec, now: datetime
) -> uuid.UUID:
    """Create the notification, or merge it into the unread one of the same group and window."""
    account = event.recipient_id
    target, ref = target_of(spec, event.refs)
    group = group_key_of(spec, account, event.refs) if spec.group_window else None
    if group is not None:
        assert spec.group_window is not None  # noqa: S101
        existing = await session.scalar(
            sa.select(_N)
            .where(_N.account_id == account, _N.group_key == group, _N.read_at.is_(None))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if existing is not None and existing.created_at > now - spec.group_window:
            existing.group_count += 1
            existing.params = dict(event.params)
            existing.updated_at = now
            if spec.target == NotificationTargetKind.REWARD:
                # Several rewards: the list, not one of them.
                existing.target_kind, existing.target_ref = NotificationTargetKind.REWARDS, None
            else:
                existing.target_ref = ref
            await session.flush()
            return existing.id
        if existing is not None:  # outside the window: it stays unread, no longer open
            existing.group_key = None
            await session.flush()
    notification = _N(
        id=uuid.uuid4(),
        account_id=account,
        kind=spec.kind.value,
        category=spec.category.value,
        priority=spec.priority.value,
        params=dict(event.params),
        group_key=group,
        group_count=1,
        target_kind=target.value,
        target_ref=ref,
        first_event_id=event.id,
        created_at=now,
        updated_at=now,
        expires_at=None if spec.expires_after is None else now + spec.expires_after,
    )
    session.add(notification)
    await session.flush()
    return notification.id


async def _facts(
    session: AsyncSession,
    stored: preference_store.Stored,
    event: _E,
    spec: KindSpec,
    now: datetime,
) -> PushFacts:
    """What `push_decision` needs; the caps count distinct events that did produce a push."""
    low = NotificationPriority.LOW.value
    capped = _D.priority.in_((NotificationPriority.NORMAL.value, low))
    hour = now - timedelta(hours=1)
    distinct = sa.func.count(sa.distinct(_D.event_id))
    row = (
        await session.execute(
            sa.select(
                distinct.filter(capped, _D.created_at > hour),
                distinct.filter(capped),
                distinct.filter(_D.priority == low),
                distinct.filter(_D.kind == spec.kind.value),
            ).where(
                _D.account_id == event.recipient_id,
                _D.created_at > now - timedelta(days=1),
                _D.status != "cancelled",
            )
        )
    ).one()
    prefs = stored.prefs
    return PushFacts(
        push_mode_off=prefs.push_mode == PushMode.OFF,
        category_push_on=prefs.push(spec.category),
        quiet=in_quiet_hours(prefs.quiet, now),
        paused=stored.paused(now),
        sent_last_hour=row[0],
        sent_last_day=row[1],
        low_sent_last_day=row[2],
        kind_sent_last_day=row[3],
        last_same_kind_at=None,  # `min_interval` is enforced in `_revalidate`
    )


async def eligible_devices(session: AsyncSession, account_id: uuid.UUID) -> list[uuid.UUID]:
    rows = await session.scalars(
        sa.select(DeviceModel.id)
        .where(
            DeviceModel.account_id == account_id,
            DeviceModel.status == DeviceStatus.ACTIVE.value,
            DeviceModel.push_enabled.is_(True),
            DeviceModel.permission.in_([p.value for p in DELIVERABLE_PERMISSIONS]),
        )
        .order_by(DeviceModel.id)
    )
    return list(rows.all())


def _merge_params(spec: KindSpec, old: dict[str, Any], event: _E) -> dict[str, Any]:
    """Params of a not-yet-sent push after one more event of its group."""
    if spec.kind == NotificationKind.CHAT_MESSAGE:
        return {"seq": event.refs["seq"], "count": event.refs["unread"]}
    merged = {**event.params, "count": int(old.get("count", 1)) + 1}
    if "pids" in old:
        merged["pids"] = [*old["pids"], event.refs["participationId"]][-10:]
    return merged


def _new_params(spec: KindSpec, event: _E) -> dict[str, Any]:
    if spec.kind == NotificationKind.CHAT_MESSAGE:
        return {"seq": event.refs["seq"], "count": event.refs["unread"]}
    params = {**event.params, "count": 1}
    if spec.kind == NotificationKind.RECOMMENDATION_NEW:
        params["pids"] = [event.refs["participationId"]]
    return params


async def _push(
    session: AsyncSession,
    ctx: NotificationsContext,
    event: _E,
    spec: KindSpec,
    stored: preference_store.Stored,
    notification_id: uuid.UUID | None,
    now: datetime,
) -> tuple[bool, SkipReason | None]:
    """(a delivery was scheduled or merged, why not)."""
    if ctx.provider is None:
        return False, SkipReason.PROVIDER_DISABLED
    devices = await eligible_devices(session, event.recipient_id)
    if not devices:
        return False, SkipReason.NO_DEVICE
    expires_at = event.occurred_at + spec.push_ttl
    if expires_at <= now:
        return False, SkipReason.EXPIRED
    reason = push_decision(
        spec.kind, await _facts(session, stored, event, spec, now), now, ctx.policy
    )
    group = group_key_of(spec, event.recipient_id, event.refs)
    open_of: dict[uuid.UUID, DeliveryModel] = {}
    if group is not None:
        rows = await session.scalars(
            sa.select(_D)
            .where(_D.device_id.in_(devices), _D.group_key == group, _D.status.in_(_OPEN))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        open_of = {d.device_id: d for d in rows.all()}
    last_push = None
    if group is not None:
        last_push = await session.scalar(
            sa.select(sa.func.max(_D.sent_at)).where(
                _D.account_id == event.recipient_id, _D.group_key == group
            )
        )
    done = False
    for device_id in devices:
        pending = open_of.get(device_id)
        if pending is not None:
            if pending.status != "pending":
                raise _Busy
            # Already scheduled: it only learns about one more event (no extra push).
            if reason in (
                None,
                SkipReason.CAP_HOUR,
                SkipReason.CAP_DAY,
                SkipReason.CAP_LOW,
                SkipReason.CAP_KIND,
            ):
                pending.params = _merge_params(spec, pending.params, event)
                pending.expires_at = max(pending.expires_at, expires_at)
                done = True
            continue
        if reason is not None:
            continue
        session.add(
            _D(
                id=uuid.uuid4(),
                event_id=event.id,
                notification_id=notification_id,
                account_id=event.recipient_id,
                device_id=device_id,
                kind=spec.kind.value,
                priority=spec.priority.value,
                group_key=group,
                params=_new_params(spec, event),
                not_before=push_not_before(spec.kind, now, last_push, ctx.policy),
                expires_at=expires_at,
                created_at=now,
            )
        )
        done = True
    await session.flush()
    return done, None if done else reason


def _finish(event: _E, status: str, outcome: SkipReason | None, now: datetime) -> None:
    event.status = status
    event.outcome = None if outcome is None else outcome.value
    event.processed_at = now


async def _handle(
    session: AsyncSession, ctx: NotificationsContext, event: _E, now: datetime
) -> None:
    spec = spec_of(event.kind)
    refused = await _revalidate(session, event, spec, now)
    if refused is not None:
        _finish(event, "discarded", refused, now)
        return
    stored = await preference_store.load(session, event.recipient_id)
    notification_id: uuid.UUID | None = None
    if NotificationChannel.IN_APP in spec.channels and stored.prefs.in_app(spec.category):
        notification_id = await _in_app(session, ctx, event, spec, now)
    pushed, reason = False, None
    if NotificationChannel.PUSH in spec.channels:
        pushed, reason = await _push(session, ctx, event, spec, stored, notification_id, now)
    if notification_id is not None or pushed:
        _finish(event, "processed", reason, now)
    else:
        _finish(event, "discarded", reason or SkipReason.CATEGORY_OFF, now)


async def process_one(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: NotificationsContext,
    event_id: int,
    now: datetime,
) -> str | None:
    """Process one pending event; returns its final status (None: not ours / deferred)."""
    async with sessionmaker() as session:
        recipient = await session.scalar(sa.select(_E.recipient_id).where(_E.id == event_id))
        if recipient is None:
            return None
        active = await identity_facts.lock_active_account(session, recipient)
        await session.execute(lock_key("ntf-recipient", recipient))
        event = await session.scalar(
            sa.select(_E)
            .where(_E.id == event_id, _E.status == "pending", _E.next_attempt_at <= now)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if event is None:
            return None
        if not active:
            _finish(event, "discarded", SkipReason.RECIPIENT_INACTIVE, now)
        else:
            try:
                await _handle(session, ctx, event, now)
            except _Busy:
                await session.rollback()
                await session.execute(
                    sa.update(_E).where(_E.id == event_id).values(next_attempt_at=now + DEFER)
                )
                await session.commit()
                return None
        status = event.status
        await session.commit()
    return status


async def _record_failure(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: NotificationsContext,
    event_id: int,
    now: datetime,
) -> None:
    async with sessionmaker() as session:
        event = await session.scalar(
            sa.select(_E).where(_E.id == event_id, _E.status == "pending").with_for_update()
        )
        if event is None:
            return
        event.attempts += 1
        retry = next_retry(event.attempts, now, ctx.policy)
        if retry is None or event.attempts >= ctx.policy.event_max_attempts:
            event.status, event.outcome, event.processed_at = "failed", "error", now
        else:
            event.next_attempt_at = retry
        await session.commit()


async def process_events(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: NotificationsContext,
    now: datetime,
    limit: int = PROCESS_BATCH,
) -> dict[str, int]:
    async with sessionmaker() as session:
        ids = list(
            (
                await session.scalars(
                    sa.select(_E.id)
                    .where(_E.status == "pending", _E.next_attempt_at <= now)
                    .order_by(_E.next_attempt_at, _E.id)
                    .limit(limit)
                )
            ).all()
        )
    counts = {"processed": 0, "discarded": 0, "errors": 0}
    for event_id in ids:
        try:
            status = await process_one(sessionmaker, ctx, event_id, now)
        except Exception as exc:
            counts["errors"] += 1
            logger.error("notification event failed", extra={"error": type(exc).__name__})
            await _record_failure(sessionmaker, ctx, event_id, now)
            continue
        if status in counts:
            counts[status] += 1
    return counts
