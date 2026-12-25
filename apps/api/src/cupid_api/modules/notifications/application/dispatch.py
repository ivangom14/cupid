"""Sends due deliveries and reads receipts (contract 12 §2.5).

Claim (`SKIP LOCKED`) -> `processing` and commit; revalidate EVERYTHING again; compose the text at
this moment; call the provider outside any transaction; store the result. A `processing` delivery
left by a crash goes back to `pending` after `STALE_CLAIM` (at-least-once at that edge).
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.chat.application import notification_facts as chat_facts
from cupid_api.modules.connections.application import notification_facts as connection_facts
from cupid_api.modules.identity.application import notification_facts as identity_facts
from cupid_api.modules.notifications.application import preference_store
from cupid_api.modules.notifications.application.context import NotificationsContext
from cupid_api.modules.notifications.application.ports import (
    PushMessage,
    SendResult,
    SendStatus,
)
from cupid_api.modules.notifications.application.processing import target_of
from cupid_api.modules.notifications.domain.catalog import (
    KindSpec,
    NotificationCategory,
    NotificationKind,
    NotificationPriority,
    NotificationPrivacy,
    spec_of,
)
from cupid_api.modules.notifications.domain.devices import (
    DELIVERABLE_PERMISSIONS,
    DeviceStatus,
    PushPermission,
)
from cupid_api.modules.notifications.domain.policy import SkipReason, in_quiet_hours, next_retry
from cupid_api.modules.notifications.domain.rendering import PushMode, push_text
from cupid_api.modules.notifications.infrastructure.models import (
    DeliveryModel,
    DeviceModel,
    NotificationEventModel,
    NotificationModel,
)
from cupid_api.modules.safety.application.policy import safety_of_many

logger = logging.getLogger("cupid_api.notifications")

_D = DeliveryModel
_V = DeviceModel

SEND_BATCH = 100
MAX_BATCHES = 10
RECEIPT_BATCH = 1000
STALE_CLAIM = timedelta(minutes=5)
_NAMED = (NotificationKind.MATCH_NEW, NotificationKind.CHAT_MESSAGE)


@dataclass(frozen=True, slots=True)
class _Outgoing:
    delivery_id: uuid.UUID
    device_id: uuid.UUID
    token_hash: str
    message: PushMessage


async def reclaim_stale(sessionmaker: async_sessionmaker[AsyncSession], now: datetime) -> int:
    async with sessionmaker() as session:
        result = await session.execute(
            sa.update(_D)
            .where(_D.status == "processing", _D.claimed_at < now - STALE_CLAIM)
            .values(status="pending", claimed_at=None)
        )
        await session.commit()
    return int(result.rowcount)  # type: ignore[attr-defined]


async def _claim(sessionmaker: async_sessionmaker[AsyncSession], now: datetime) -> list[uuid.UUID]:
    async with sessionmaker() as session:
        ids = list(
            (
                await session.scalars(
                    sa.select(_D.id)
                    .where(_D.status == "pending", _D.not_before <= now)
                    .order_by(_D.not_before, _D.id)
                    .limit(SEND_BATCH)
                    .with_for_update(skip_locked=True)
                )
            ).all()
        )
        if ids:
            await session.execute(
                sa.update(_D).where(_D.id.in_(ids)).values(status="processing", claimed_at=now)
            )
        await session.commit()
    return ids


def _finish(delivery: DeliveryModel, status: str, outcome: str | None, now: datetime) -> None:
    delivery.status = status
    delivery.outcome = outcome
    delivery.finished_at = now


async def _unavailable(
    session: AsyncSession,
    delivery: DeliveryModel,
    refs: dict[str, Any],
    spec: KindSpec,
    now: datetime,
) -> SkipReason | None:
    """Whether the destination is still there; refreshes counts that may have changed."""
    account = delivery.account_id
    if spec.kind == NotificationKind.RECOMMENDATION_NEW:
        wanted = [uuid.UUID(str(x)) for x in delivery.params.get("pids", [])]
        still = await connection_facts.pending_participations(session, account, wanted, now)
        if not still:
            return SkipReason.UNAVAILABLE
        delivery.params = {**delivery.params, "count": len(still)}
    elif spec.kind in (NotificationKind.MATCH_NEW, NotificationKind.CHAT_MESSAGE):
        match_id = uuid.UUID(str(refs["matchId"]))
        if not await connection_facts.available_matches(session, account, [match_id], now):
            return SkipReason.UNAVAILABLE
        if spec.kind == NotificationKind.CHAT_MESSAGE:
            state = await chat_facts.conversation_state(session, account, match_id)
            if state is None or state.unread <= 0 or state.read_seq >= int(delivery.params["seq"]):
                return SkipReason.READ
            delivery.params = {**delivery.params, "count": state.unread}
    return None


async def _prepare(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: NotificationsContext,
    ids: list[uuid.UUID],
    now: datetime,
) -> tuple[list[_Outgoing], int]:
    """Revalidate the claimed deliveries: cancel the ones that must not leave, compose the rest."""
    outgoing: list[_Outgoing] = []
    cancelled = 0
    async with sessionmaker() as session:
        rows = (
            await session.execute(
                sa.select(_D, NotificationEventModel.refs, _V)
                .join(NotificationEventModel, NotificationEventModel.id == _D.event_id)
                .join(_V, _V.id == _D.device_id)
                .where(_D.id.in_(ids), _D.status == "processing")
                .order_by(_D.created_at, _D.id)
                .execution_options(populate_existing=True)
            )
        ).all()
        accounts = {d.account_id for d, _r, _v in rows}
        active = await identity_facts.active_accounts(session, accounts)
        safety = await safety_of_many(session, accounts, now)
        stored = await preference_store.load_many(session, accounts)
        sessions = await identity_facts.active_session_ids(
            session,
            {v.session_id for _d, _r, v in rows if v.session_id},
            now,
            idle=timedelta(days=ctx.settings.refresh_idle_days),
        )
        targets = await _targets(session, [d for d, _r, _v in rows])
        for delivery, refs, device in rows:
            spec = spec_of(delivery.kind)
            state = stored[delivery.account_id]
            prefs = state.prefs
            critical = spec.priority == NotificationPriority.CRITICAL
            reason: SkipReason | None = None
            outcome: str | None = None
            if delivery.expires_at <= now:
                reason = SkipReason.EXPIRED
            elif (
                device.account_id != delivery.account_id
                or device.status != DeviceStatus.ACTIVE.value
                or not device.push_enabled
                or PushPermission(device.permission) not in DELIVERABLE_PERMISSIONS
            ):
                reason = SkipReason.NO_DEVICE
            elif device.session_id not in sessions:
                if delivery.account_id in active:
                    # Conditional on the session read: a re-registration committed meanwhile
                    # (new session) must not be signed out (review C-06).
                    await session.execute(
                        sa.update(_V)
                        .where(
                            _V.id == device.id,
                            _V.session_id.is_not_distinct_from(device.session_id),
                            _V.status == DeviceStatus.ACTIVE.value,
                        )
                        .values(status=DeviceStatus.SIGNED_OUT.value, updated_at=now)
                        .execution_options(synchronize_session=False)
                    )
                    outcome = "signed_out"
                else:
                    reason = SkipReason.RECIPIENT_INACTIVE
            elif delivery.account_id not in active or (
                safety[delivery.account_id].suspended
                and spec.category != NotificationCategory.ACCOUNT
            ):
                reason = SkipReason.RECIPIENT_INACTIVE
            elif prefs.push_mode == PushMode.OFF:
                reason = SkipReason.PUSH_OFF
            elif not prefs.push(spec.category):
                reason = SkipReason.CATEGORY_OFF
            elif not critical and state.paused(now):
                reason = SkipReason.PAUSED
            elif not critical and in_quiet_hours(prefs.quiet, now):
                reason = SkipReason.QUIET_HOURS
            else:
                reason = await _unavailable(session, delivery, refs, spec, now)
            if reason is not None or outcome is not None:
                _finish(delivery, "cancelled", outcome or (reason and reason.value), now)
                cancelled += 1
                continue
            name: str | None = None
            if (
                prefs.push_mode == PushMode.DETAILED
                and spec.privacy == NotificationPrivacy.PERSONAL
                and spec.kind in _NAMED
            ):
                name = await connection_facts.other_first_name(
                    session, delivery.account_id, uuid.UUID(str(refs["matchId"])), now
                )
            text = push_text(spec.kind, delivery.params, prefs.push_mode, name)
            assert text is not None  # noqa: S101 - mode OFF was cancelled above
            kind_target, ref = targets.get(delivery.notification_id) or target_of(spec, refs)
            high = spec.priority in (NotificationPriority.CRITICAL, NotificationPriority.HIGH)
            outgoing.append(
                _Outgoing(
                    delivery.id,
                    device.id,
                    device.token_hash,
                    PushMessage(
                        token=device.token,
                        title=text.title,
                        body=text.body,
                        data={
                            "v": 1,
                            "nid": str(delivery.notification_id)
                            if delivery.notification_id
                            else None,
                            "kind": spec.kind.value,
                            "target": kind_target,
                            "ref": ref,
                        },
                        ttl_seconds=max(1, int((delivery.expires_at - now).total_seconds())),
                        priority="high" if high else "normal",
                        channel_id=spec.category.value,
                        thread_id=delivery.group_key or spec.kind.value,
                    ),
                )
            )
        await session.commit()
    return outgoing, cancelled


async def _targets(
    session: AsyncSession, deliveries: list[DeliveryModel]
) -> dict[uuid.UUID | None, tuple[str, str | None]]:
    """Destination of the in-app notification each delivery belongs to (if any)."""
    wanted = [d.notification_id for d in deliveries if d.notification_id]
    if not wanted:
        return {}
    n = NotificationModel
    rows = await session.execute(
        sa.select(n.id, n.target_kind, n.target_ref).where(n.id.in_(wanted))
    )
    return {r.id: (r.target_kind, r.target_ref) for r in rows.all()}


async def _record(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: NotificationsContext,
    outgoing: list[_Outgoing],
    results: list[SendResult],
    now: datetime,
) -> dict[str, int]:
    counts = {"sent": 0, "retry": 0, "failed": 0, "invalid": 0}
    async with sessionmaker() as session:
        for item, result in zip(outgoing, results, strict=True):
            delivery = await session.scalar(
                sa.select(_D)
                .where(_D.id == item.delivery_id, _D.status == "processing")
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if delivery is None:
                continue
            code = result.error_code
            if result.status == SendStatus.TICKET:
                delivery.status, delivery.outcome = "sent", None
                delivery.ticket_id, delivery.sent_at = result.ticket_id, now
                counts["sent"] += 1
            elif result.status == SendStatus.TEMPORARY:
                delivery.attempts += 1
                retry = next_retry(delivery.attempts, now, ctx.policy)
                if retry is None or retry >= delivery.expires_at:
                    _finish(delivery, "failed", code or "temporary", now)
                    counts["failed"] += 1
                else:
                    delivery.status, delivery.outcome = "pending", code
                    delivery.not_before, delivery.claimed_at = retry, None
                    counts["retry"] += 1
            elif result.status == SendStatus.INVALID_TOKEN:
                _finish(delivery, "invalid_token", code, now)
                await invalidate_device(session, item.device_id, item.token_hash, now)
                counts["invalid"] += 1
            else:
                _finish(delivery, "failed", code or "permanent", now)
                counts["failed"] += 1
            await session.flush()
        await session.commit()
    return counts


async def invalidate_device(
    session: AsyncSession, device_id: uuid.UUID, token_hash: str | None, now: datetime
) -> None:
    """The provider no longer knows the token. Skipped if the device rotated it meanwhile."""
    condition = [_V.id == device_id]
    if token_hash is not None:
        condition.append(_V.token_hash == token_hash)
    result = await session.execute(
        sa.update(_V)
        .where(*condition)
        .values(status=DeviceStatus.INVALID.value, invalidated_at=now, updated_at=now)
    )
    if result.rowcount:  # type: ignore[attr-defined]
        await session.execute(
            sa.update(_D)
            .where(_D.device_id == device_id, _D.status == "pending")
            .values(status="cancelled", outcome=SkipReason.NO_DEVICE.value, finished_at=now)
        )


async def dispatch_due(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: NotificationsContext, now: datetime
) -> dict[str, int]:
    """Send everything that is due (bounded per pass)."""
    totals = {"sent": 0, "retry": 0, "failed": 0, "invalid": 0, "cancelled": 0}
    totals["reclaimed"] = await reclaim_stale(sessionmaker, now)
    for _ in range(MAX_BATCHES):
        ids = await _claim(sessionmaker, now)
        if not ids:
            break
        outgoing, cancelled = await _prepare(sessionmaker, ctx, ids, now)
        totals["cancelled"] += cancelled
        if ctx.provider is None:
            await _cancel(sessionmaker, ids, SkipReason.PROVIDER_DISABLED, now)
            totals["cancelled"] += len(outgoing)
        elif outgoing:
            try:
                results = await ctx.provider.send([o.message for o in outgoing])
                if len(results) != len(outgoing):
                    raise ValueError("result count")
            except Exception as exc:  # a provider bug: retry, never log the message
                logger.error("push send failed", extra={"error": type(exc).__name__})
                results = [
                    SendResult(SendStatus.TEMPORARY, error_code="exception") for _ in outgoing
                ]
            for key, value in (await _record(sessionmaker, ctx, outgoing, results, now)).items():
                totals[key] += value
        if len(ids) < SEND_BATCH:
            break
    return totals


async def _cancel(
    sessionmaker: async_sessionmaker[AsyncSession],
    ids: list[uuid.UUID],
    reason: SkipReason,
    now: datetime,
) -> None:
    async with sessionmaker() as session:
        await session.execute(
            sa.update(_D)
            .where(_D.id.in_(ids), _D.status == "processing")
            .values(status="cancelled", outcome=reason.value, finished_at=now)
        )
        await session.commit()


async def check_receipts(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: NotificationsContext, now: datetime
) -> dict[str, int]:
    """`sent` -> `accepted` (APNs/FCM took it; NOT «seen») / `failed` / `invalid_token`."""
    counts = {"accepted": 0, "failed": 0, "invalid": 0, "gave_up": 0}
    if ctx.provider is None:
        return counts
    async with sessionmaker() as session:
        rows = (
            await session.execute(
                sa.select(_D.id, _D.ticket_id, _D.sent_at, _D.device_id, _V.token_hash)
                .join(_V, _V.id == _D.device_id)
                .where(
                    _D.status == "sent",
                    _D.receipt_checked_at.is_(None),
                    _D.sent_at <= now - ctx.policy.receipt_delay,
                    _D.ticket_id.is_not(None),
                )
                .order_by(_D.sent_at, _D.id)
                .limit(RECEIPT_BATCH)
            )
        ).all()
    if not rows:
        return counts
    batch = await ctx.provider.receipts([r.ticket_id for r in rows])
    async with sessionmaker() as session:
        for row in rows:
            receipt = batch.results.get(row.ticket_id)
            give_up = row.sent_at <= now - ctx.policy.receipt_give_up
            values: dict[str, Any] = {"receipt_checked_at": now, "finished_at": now}
            if receipt is None or receipt.status == SendStatus.TEMPORARY:
                if not give_up:
                    continue
                values = {"receipt_checked_at": now}
                counts["gave_up"] += 1
            elif receipt.accepted:
                values["status"] = "accepted"
                counts["accepted"] += 1
            elif receipt.status == SendStatus.INVALID_TOKEN:
                values.update(status="invalid_token", outcome=receipt.error_code)
                counts["invalid"] += 1
            else:
                values.update(status="failed", outcome=receipt.error_code or "permanent")
                counts["failed"] += 1
            result = await session.execute(
                sa.update(_D).where(_D.id == row.id, _D.status == "sent").values(**values)
            )
            if values.get("status") == "invalid_token" and result.rowcount:  # type: ignore[attr-defined]
                await invalidate_device(session, row.device_id, row.token_hash, now)
        await session.commit()
    return counts
