"""Use cases behind the HTTP routes (contract 12 §5). OWNER: subagent A (the orchestrator wrote the
signatures). Identity ONLY from the access token; every query is scoped to `account_id`.
`restricted_to_account` is True for a suspended account: only `account` notifications are listed
and counted (the rest stays stored, untouched, until the suspension ends)."""

import base64
import binascii
import uuid
from datetime import datetime, time, timedelta

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application import notification_facts as connection_facts
from cupid_api.modules.identity.application import notification_facts as identity_facts
from cupid_api.modules.notifications.application import operator, preference_store
from cupid_api.modules.notifications.application.context import NotificationsContext
from cupid_api.modules.notifications.application.errors import (
    device_not_found,
    invalid_cursor,
    invalid_time_zone,
    invalid_token,
    notification_not_found,
    version_conflict,
)
from cupid_api.modules.notifications.application.processing import lock_key
from cupid_api.modules.notifications.domain.catalog import (
    CATALOG_VERSION,
    NotificationCategory,
    NotificationKind,
    NotificationPriority,
    NotificationTargetKind,
    spec_of,
)
from cupid_api.modules.notifications.domain.devices import (
    DevicePlatform,
    DeviceStatus,
    PushPermission,
    PushProviderName,
    token_hash,
    valid_token,
)
from cupid_api.modules.notifications.domain.policy import SkipReason, is_valid_zone
from cupid_api.modules.notifications.domain.preferences import (
    dump_choices,
    in_app_configurable,
    normalize_choices,
)
from cupid_api.modules.notifications.domain.rendering import in_app_text
from cupid_api.modules.notifications.infrastructure.models import (
    DeliveryModel,
    DeviceModel,
    NotificationModel,
    PreferenceModel,
)
from cupid_api.modules.notifications.presentation import schemas as s

_N = NotificationModel
_V = DeviceModel
_P = PreferenceModel

# ---- center ------------------------------------------------------------------------------------


def _visible(account_id: uuid.UUID, restricted_to_account: bool) -> sa.ColumnElement[bool]:
    clause = _N.account_id == account_id
    if restricted_to_account:
        clause = sa.and_(clause, _N.category == NotificationCategory.ACCOUNT.value)
    return clause


def _encode_cursor(created_at: datetime, notification_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{notification_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, _, ident = raw.partition("|")
        moment = datetime.fromisoformat(at)
        if moment.tzinfo is None:
            raise invalid_cursor()
        return moment, uuid.UUID(ident)
    except (binascii.Error, ValueError, UnicodeDecodeError) as exc:
        raise invalid_cursor() from exc


async def _views(
    session: AsyncSession, account_id: uuid.UUID, rows: list[NotificationModel], now: datetime
) -> list[s.NotificationView]:
    """Texts composed now; `target_available` checked live, in one batch."""
    expired = {r.id: r.expires_at is not None and r.expires_at <= now for r in rows}
    linked = (NotificationTargetKind.CONNECTION.value, NotificationTargetKind.CONVERSATION.value)
    wanted = {
        uuid.UUID(r.target_ref)
        for r in rows
        if r.target_kind in linked and r.target_ref and not expired[r.id]
    }
    reachable = (
        await connection_facts.available_matches(session, account_id, wanted, now)
        if wanted
        else set()
    )
    out: list[s.NotificationView] = []
    for r in rows:
        spec = spec_of(r.kind)
        text = in_app_text(r.kind, {**r.params, "count": r.group_count})
        available = not expired[r.id]
        if available and r.target_kind in linked:
            available = bool(r.target_ref) and uuid.UUID(str(r.target_ref)) in reachable
        out.append(
            s.NotificationView(
                id=r.id,
                kind=NotificationKind(r.kind),
                category=NotificationCategory(r.category),
                priority=NotificationPriority(r.priority),
                icon=spec.icon,
                title=text.title,
                body=text.body,
                created_at=r.created_at,
                updated_at=r.updated_at,
                read_at=r.read_at,
                group_count=r.group_count,
                target=s.NotificationTarget(
                    kind=NotificationTargetKind(r.target_kind), ref=r.target_ref
                ),
                target_available=available,
                expired=expired[r.id],
            )
        )
    return out


async def _count_unread(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    restricted_to_account: bool,
) -> tuple[int, bool]:
    """Bounded: stops at cap + 1 (never walks the history)."""
    cap = ctx.policy.unread_count_cap
    inner = (
        sa.select(_N.id)
        .where(_visible(account_id, restricted_to_account), _N.read_at.is_(None))
        .limit(cap + 1)
        .subquery()
    )
    total = int(await session.scalar(sa.select(sa.func.count()).select_from(inner)) or 0)
    return min(total, cap), total > cap


async def list_notifications(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    cursor: str | None,
    limit: int,
    now: datetime,
    *,
    restricted_to_account: bool,
) -> s.NotificationPage:
    limit = max(1, min(limit, ctx.policy.page_size_max))
    stmt = (
        sa.select(_N)
        .where(_visible(account_id, restricted_to_account))
        .order_by(_N.created_at.desc(), _N.id.desc())
        .limit(limit + 1)
    )
    if cursor is not None:
        stmt = stmt.where(sa.tuple_(_N.created_at, _N.id) < sa.tuple_(*_decode_cursor(cursor)))
    rows = list((await session.scalars(stmt)).all())
    more, rows = len(rows) > limit, rows[:limit]
    count, capped = await _count_unread(session, ctx, account_id, restricted_to_account)
    return s.NotificationPage(
        items=await _views(session, account_id, rows, now),
        next_cursor=_encode_cursor(rows[-1].created_at, rows[-1].id) if more else None,
        unread_count=count,
        unread_capped=capped,
    )


async def unread_count(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    *,
    restricted_to_account: bool,
) -> s.UnreadCount:
    count, capped = await _count_unread(session, ctx, account_id, restricted_to_account)
    return s.UnreadCount(unread_count=count, unread_capped=capped)


async def _own(
    session: AsyncSession,
    account_id: uuid.UUID,
    notification_id: uuid.UUID,
    restricted_to_account: bool,
) -> NotificationModel:
    row = await session.scalar(
        sa.select(_N)
        .where(_N.id == notification_id, _visible(account_id, restricted_to_account))
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise notification_not_found()
    return row


async def get_notification(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    notification_id: uuid.UUID,
    now: datetime,
    *,
    restricted_to_account: bool,
) -> s.NotificationView:
    row = await _own(session, account_id, notification_id, restricted_to_account)
    return (await _views(session, account_id, [row], now))[0]


async def mark_read(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    notification_id: uuid.UUID,
    now: datetime,
    *,
    restricted_to_account: bool,
) -> s.NotificationView:
    await _own(session, account_id, notification_id, restricted_to_account)
    await session.execute(
        sa.update(_N)
        .where(_N.id == notification_id, _N.account_id == account_id, _N.read_at.is_(None))
        .values(read_at=now)
    )
    await session.commit()
    return await get_notification(
        session,
        ctx,
        account_id,
        notification_id,
        now,
        restricted_to_account=restricted_to_account,
    )


async def mark_all_read(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    body: s.ReadAllIn,
    now: datetime,
    *,
    restricted_to_account: bool,
) -> s.ReadAllOut:
    up_to = body.up_to or now
    ids = (
        sa.select(_N.id)
        .where(
            _visible(account_id, restricted_to_account),
            _N.read_at.is_(None),
            _N.created_at <= up_to,
        )
        .limit(ctx.policy.read_all_batch)
    )
    result = await session.execute(
        sa.update(_N).where(_N.id.in_(ids), _N.read_at.is_(None)).values(read_at=now)
    )
    await session.commit()
    count, capped = await _count_unread(session, ctx, account_id, restricted_to_account)
    return s.ReadAllOut(
        updated=result.rowcount,  # type: ignore[attr-defined]
        unread_count=count,
        unread_capped=capped,
    )


# ---- preferences -------------------------------------------------------------------------------


def _preferences_view(
    ctx: NotificationsContext, stored: preference_store.Stored, now: datetime
) -> s.NotificationPreferences:
    prefs, quiet = stored.prefs, stored.prefs.quiet
    return s.NotificationPreferences(
        version=stored.version,
        push_mode=prefs.push_mode,
        categories=[
            s.CategoryPreference(
                category=c,
                in_app=prefs.in_app(c),
                push=prefs.choices[c].push,
                in_app_configurable=in_app_configurable(c),
            )
            for c in NotificationCategory
        ],
        quiet_hours=s.QuietHoursView(
            enabled=quiet.enabled,
            start=f"{quiet.start:%H:%M}",
            end=f"{quiet.end:%H:%M}",
            time_zone=quiet.time_zone,
        ),
        paused_until=stored.paused_until if stored.paused(now) else None,
        policy_version=ctx.policy.version,
    )


async def get_preferences(
    session: AsyncSession, ctx: NotificationsContext, account_id: uuid.UUID, now: datetime
) -> s.NotificationPreferences:
    return _preferences_view(ctx, await preference_store.load(session, account_id), now)


async def _locked_preferences(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> PreferenceModel:
    await identity_facts.lock_active_account(session, account_id)
    await session.execute(
        pg_insert(_P)
        .values(**preference_store.default_values(account_id, now))
        .on_conflict_do_nothing()
    )
    return (
        await session.scalars(
            sa.select(_P)
            .where(_P.account_id == account_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()


async def update_preferences(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    body: s.NotificationPreferencesIn,
    now: datetime,
) -> s.NotificationPreferences:
    quiet = body.quiet_hours
    if quiet is not None and not is_valid_zone(quiet.time_zone):
        raise invalid_time_zone()
    row = await _locked_preferences(session, account_id, now)
    if row.version != body.expected_version:
        await session.rollback()
        raise version_conflict()
    if body.push_mode is not None:
        row.push_mode = body.push_mode.value
    if body.categories is not None:
        choices = dump_choices(normalize_choices(row.choices))
        for item in body.categories:
            entry = choices[item.category.value]
            if item.in_app is not None:
                entry["inApp"] = item.in_app
            if item.push is not None:
                entry["push"] = item.push
        row.choices = dump_choices(normalize_choices(choices))
    if quiet is not None:
        row.quiet_enabled = quiet.enabled
        row.quiet_start = time.fromisoformat(quiet.start)
        row.quiet_end = time.fromisoformat(quiet.end)
        row.time_zone = quiet.time_zone
    row.version += 1
    row.updated_at = now
    stored = preference_store.from_row(row)
    await session.commit()
    return _preferences_view(ctx, stored, now)


async def pause(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    body: s.PauseIn,
    now: datetime,
) -> s.NotificationPreferences:
    row = await _locked_preferences(session, account_id, now)
    row.paused_until = now + timedelta(hours=body.hours) if body.hours else None
    row.version += 1
    row.updated_at = now
    stored = preference_store.from_row(row)
    await session.commit()
    return _preferences_view(ctx, stored, now)


# ---- devices -----------------------------------------------------------------------------------


def _device_view(row: DeviceModel, session_id: uuid.UUID) -> s.DeviceView:
    return s.DeviceView(
        id=row.id,
        platform=DevicePlatform(row.platform),
        label=row.label,
        permission=PushPermission(row.permission),
        push_enabled=row.push_enabled,
        status=DeviceStatus(row.status),
        current=row.session_id == session_id,
        created_at=row.created_at,
        last_seen_at=row.last_seen_at,
    )


async def _lock_device_writes(
    session: AsyncSession, account_id: uuid.UUID, digest: str | None
) -> None:
    """Serialise device changes of an account and of a token."""
    await identity_facts.lock_active_account(session, account_id)
    await session.execute(lock_key("ntf-devices", account_id))
    if digest is not None:
        await session.execute(lock_key("ntf-token", digest))


async def _cancel_deliveries(session: AsyncSession, now: datetime, *where: object) -> None:
    await session.execute(
        sa.update(DeliveryModel)
        .where(DeliveryModel.status == "pending", *where)  # type: ignore[arg-type]
        .values(status="cancelled", outcome=SkipReason.NO_DEVICE.value, finished_at=now)
    )


async def _enforce_limit(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    keep: uuid.UUID,
    now: datetime,
) -> None:
    others = list(
        (
            await session.scalars(
                sa.select(_V.id)
                .where(
                    _V.account_id == account_id,
                    _V.status == DeviceStatus.ACTIVE.value,
                    _V.id != keep,
                )
                .order_by(_V.last_seen_at.desc(), _V.id)
            )
        ).all()
    )
    surplus = others[ctx.policy.max_devices_per_account - 1 :]
    if surplus:
        await session.execute(
            sa.update(_V)
            .where(_V.id.in_(surplus))
            .values(status=DeviceStatus.STALE.value, updated_at=now)
        )


async def register_device(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    body: s.DeviceRegistrationIn,
    now: datetime,
) -> s.DeviceView:
    if not valid_token(body.provider, body.token):
        raise invalid_token()
    digest = token_hash(body.token)
    await _lock_device_writes(session, account_id, digest)
    row = await session.scalar(
        sa.select(_V)
        .where(_V.token_hash == digest)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        row = _V(
            id=uuid.uuid4(),
            account_id=account_id,
            provider=body.provider.value,
            token=body.token,
            token_hash=digest,
            push_enabled=True,
            created_at=now,
        )
        session.add(row)
    elif row.account_id != account_id:
        # Another account signed in on this phone: it moves, the previous one stops receiving.
        await _cancel_deliveries(
            session, now, DeliveryModel.device_id == row.id, DeliveryModel.account_id != account_id
        )
        row.account_id = account_id
        row.push_enabled = True
        row.created_at = now
    row.session_id = session_id
    row.platform = body.platform.value
    row.permission = body.permission.value
    row.status = DeviceStatus.ACTIVE.value
    row.invalidated_at = None
    row.label = body.label
    row.app_version = body.app_version
    row.updated_at = row.last_seen_at = now
    await session.flush()
    await _enforce_limit(session, ctx, account_id, row.id, now)
    view = _device_view(row, session_id)
    await session.commit()
    return view


async def list_devices(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    now: datetime,
) -> s.DeviceList:
    rows = await session.scalars(
        sa.select(_V).where(_V.account_id == account_id).order_by(_V.last_seen_at.desc(), _V.id)
    )
    return s.DeviceList(
        items=[_device_view(r, session_id) for r in rows.all()],
        push_available=ctx.provider is not None,
    )


async def _own_device(
    session: AsyncSession, account_id: uuid.UUID, device_id: uuid.UUID
) -> DeviceModel:
    row = await session.scalar(
        sa.select(_V)
        .where(_V.id == device_id, _V.account_id == account_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise device_not_found()
    return row


async def update_device(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    device_id: uuid.UUID,
    body: s.DeviceUpdateIn,
    now: datetime,
) -> s.DeviceView:
    if body.token is not None and not valid_token(PushProviderName.EXPO, body.token):
        raise invalid_token()
    digest = None if body.token is None else token_hash(body.token)
    await _lock_device_writes(session, account_id, digest)
    row = await _own_device(session, account_id, device_id)
    if body.token is not None and digest is not None:
        # The latest authenticated registration wins: the other row of this token goes away
        # (its pending pushes with it).
        await session.execute(sa.delete(_V).where(_V.token_hash == digest, _V.id != row.id))
        row.token, row.token_hash = body.token, digest
        row.status, row.invalidated_at = DeviceStatus.ACTIVE.value, None
        row.session_id = session_id  # a rotation can only come from the installation itself
        row.last_seen_at = now
    if body.permission is not None:
        row.permission = body.permission.value
    if body.push_enabled is not None:
        row.push_enabled = body.push_enabled
    row.updated_at = now
    await session.flush()
    view = _device_view(row, session_id)
    await session.commit()
    return view


async def delete_device(
    session: AsyncSession,
    ctx: NotificationsContext,
    account_id: uuid.UUID,
    device_id: uuid.UUID,
    now: datetime,
) -> None:
    await _lock_device_writes(session, account_id, None)
    row = await _own_device(session, account_id, device_id)
    await session.delete(row)  # its deliveries go with it (FK cascade)
    await session.commit()


# ---- administration ----------------------------------------------------------------------------


def _codes(values: dict[str, int]) -> list[s.CountByCode]:
    return [s.CountByCode(code=code, count=count) for code, count in values.items()]


async def ops_stats(
    session: AsyncSession, ctx: NotificationsContext, now: datetime
) -> s.NotificationOpsStats:
    return s.NotificationOpsStats(
        generated_at=now,
        provider=ctx.provider.name if ctx.provider is not None else "disabled",
        events_by_status=_codes(await operator.events_by_status(session)),
        deliveries_by_status=_codes(await operator.deliveries_by_status(session)),
        failures_last_day=_codes(await operator.failures(session, now)),
        oldest_pending_event_seconds=await operator.oldest_pending_seconds(session, now),
        active_devices=await operator.active_devices(session),
        policy_version=ctx.policy.version,
        catalog_version=CATALOG_VERSION,
    )
