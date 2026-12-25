"""Helpers of the notification tests."""

import json
import uuid
from typing import Any

from cupid_api.modules.notifications.application.capture import capture
from cupid_api.modules.notifications.application.context import NotificationsContext
from cupid_api.modules.notifications.application.dispatch import check_receipts, dispatch_due
from cupid_api.modules.notifications.application.processing import process_events
from cupid_api.modules.notifications.infrastructure.fake import FakePushProvider
from tests.matchmaking.helpers import ApiUser, Bed


def nctx(bed: Bed) -> NotificationsContext:
    ctx: NotificationsContext = bed.h.app.state.notifications
    return ctx


def fake(bed: Bed) -> FakePushProvider:
    provider = nctx(bed).provider
    assert isinstance(provider, FakePushProvider)
    return provider


def token(letter: str) -> str:
    return f"ExponentPushToken[{letter * 22}]"


async def user(bed: Bed, name: str = "ana") -> ApiUser:
    result = await bed.h.ready_user(f"{name}@example.com")
    return ApiUser(
        bed,
        result["tokens"]["accessToken"],
        uuid.UUID(result["account"]["id"]),
        f"{name}@example.com",
    )


async def call(who: ApiUser, method: str, path: str, body: Any = None) -> Any:
    return await who.bed.h.client.request(
        method, f"/api/v1{path}", json=body, headers=who.headers()
    )


async def register(who: ApiUser, letter: str = "a", permission: str = "granted") -> dict[str, Any]:
    r = await call(
        who,
        "PUT",
        "/me/devices",
        {"token": token(letter), "platform": "ios", "permission": permission},
    )
    assert r.status_code == 200, r.text
    result: dict[str, Any] = r.json()
    return result


async def set_prefs(who: ApiUser, **changes: Any) -> Any:
    current = (await call(who, "GET", "/me/notification-preferences")).json()
    r = await call(
        who,
        "PUT",
        "/me/notification-preferences",
        {"expectedVersion": current["version"], **changes},
    )
    assert r.status_code == 200, r.text
    return r.json()


async def queue_job(
    bed: Bed,
    recipient: uuid.UUID,
    kind: str,
    key: str | None = None,
    *,
    refs: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> None:
    """An event as capture would write it (to test processing alone)."""
    await bed.sql(
        "INSERT INTO notification_events (kind, recipient_id, dedupe_key, refs, params, source,"
        " occurred_at, next_attempt_at) VALUES (:k, :r, :d, CAST(:f AS jsonb),"
        " CAST(:p AS jsonb), 'test', :t, :t)",
        k=kind,
        r=recipient,
        d=key or uuid.uuid4().hex,
        f=json.dumps(refs or {}),
        p=json.dumps(params or {}),
        t=bed.now,
    )


async def do_capture(bed: Bed) -> dict[str, int]:
    return await capture(bed.sm, nctx(bed), bed.now)


async def do_process(bed: Bed) -> dict[str, int]:
    return await process_events(bed.sm, nctx(bed), bed.now)


async def do_dispatch(bed: Bed, after_seconds: float = 30) -> dict[str, int]:
    bed.h.clock.advance(seconds=after_seconds)
    return await dispatch_due(bed.sm, nctx(bed), bed.now)


async def do_receipts(bed: Bed, after_minutes: float = 16) -> dict[str, int]:
    bed.h.clock.advance(minutes=after_minutes)
    return await check_receipts(bed.sm, nctx(bed), bed.now)


async def deliver(bed: Bed) -> None:
    await do_capture(bed)
    await do_process(bed)
    await do_dispatch(bed)


async def events(bed: Bed, who: uuid.UUID | None = None, kind: str | None = None) -> list[Any]:
    return await _rows(bed, "notification_events", "recipient_id", who, kind, "id")


async def notes(bed: Bed, who: uuid.UUID | None = None, kind: str | None = None) -> list[Any]:
    return await _rows(bed, "notifications", "account_id", who, kind, "created_at, id")


async def deliveries(bed: Bed, who: uuid.UUID | None = None, kind: str | None = None) -> list[Any]:
    return await _rows(bed, "notification_deliveries", "account_id", who, kind, "created_at, id")


async def _rows(
    bed: Bed,
    table: str,
    column: str,
    who: uuid.UUID | None,
    kind: str | None,
    order: str,
) -> list[Any]:
    where: list[str] = []
    params: dict[str, object] = {}
    if who is not None:
        where.append(f"{column} = :who")
        params["who"] = who
    if kind is not None:
        where.append("kind = :kind")
        params["kind"] = kind
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    return await bed.sql(f"SELECT * FROM {table} {clause} ORDER BY {order}", **params)


async def devices(bed: Bed, who: uuid.UUID | None = None) -> list[Any]:
    return await _rows(bed, "notification_devices", "account_id", who, None, "created_at, id")
