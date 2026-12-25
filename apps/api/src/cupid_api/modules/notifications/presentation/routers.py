"""HTTP routers of the notifications module (Phase 12, contract 12 §5).

Identity ONLY from the access token (`require_ready_account`). No route accepts an account id or
creates a notification: notifications are derived by the server from real events. A suspended
account keeps its center (account notices only), preferences and devices — like the safety center
(ADR 0021 §5). Device ids of other accounts answer 404, like unknown ids (no IDOR oracle).
"""

from dataclasses import dataclass
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Path, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application.dependencies import require_ready_account
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.moderation.application.actor import AdminActor
from cupid_api.modules.moderation.domain import permissions as perm
from cupid_api.modules.moderation.presentation.dependencies import require_admin
from cupid_api.modules.notifications.application import service
from cupid_api.modules.notifications.application.context import NotificationsContext
from cupid_api.modules.notifications.application.errors import rate_limited
from cupid_api.modules.notifications.presentation import schemas as s
from cupid_api.modules.safety.application.policy import safety_of

_PROBLEM = {"model": s.NotificationProblem}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {**_PROBLEM, "description": "Not authenticated."},
    403: {**_PROBLEM, "description": "Account requirements pending."},
    404: {**_PROBLEM, "description": "Not found (or not yours)."},
    409: {**_PROBLEM, "description": "Conflict."},
    422: {**_PROBLEM, "description": "Validation failed."},
    429: {**_PROBLEM, "description": "Too many requests."},
}

notifications_router = APIRouter(prefix="/me", tags=["notifications"], responses=_RESPONSES)
notifications_admin_router = APIRouter(
    prefix="/admin/notifications", tags=["admin"], responses=_RESPONSES
)

Session = Annotated[AsyncSession, Depends(get_session)]


def get_ctx(request: Request) -> NotificationsContext:
    ctx: NotificationsContext = request.app.state.notifications
    return ctx


Ctx = Annotated[NotificationsContext, Depends(get_ctx)]


@dataclass(frozen=True, slots=True)
class Caller:
    auth: AuthenticatedAccount
    # Suspended: only `account` notifications are listed and counted.
    restricted: bool

    @property
    def account_id(self) -> UUID:
        return self.auth.account.id

    @property
    def session_id(self) -> UUID:
        return self.auth.session.id


def _caller(scope: str, per_minute: int) -> Any:
    async def dependency(
        auth: Annotated[AuthenticatedAccount, Depends(require_ready_account)],
        request: Request,
        session: Session,
        ctx: Ctx,
    ) -> Caller:
        now = ctx.now()
        retry = request.app.state.identity.limiter.hit(
            f"notifications:{scope}:{auth.account.id}", per_minute, 60, now
        )
        if retry is not None:
            raise rate_limited(retry)
        state = await safety_of(session, auth.account.id, now)
        return Caller(auth=auth, restricted=state.suspended)

    return Depends(dependency)


Reader = Annotated[Caller, _caller("read", 120)]
Writer = Annotated[Caller, _caller("write", 60)]
DeviceWriter = Annotated[Caller, _caller("device", 20)]


# ---- center ----


@notifications_router.get("/notifications", summary="My notification center (newest first)")
async def list_notifications(
    caller: Reader,
    session: Session,
    ctx: Ctx,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> s.NotificationPage:
    return await service.list_notifications(
        session, ctx, caller.account_id, cursor, limit, ctx.now(),
        restricted_to_account=caller.restricted,
    )  # fmt: skip


@notifications_router.get("/notifications/unread-count", summary="Unread notifications (capped)")
async def get_unread_count(caller: Reader, session: Session, ctx: Ctx) -> s.UnreadCount:
    return await service.unread_count(
        session, ctx, caller.account_id, restricted_to_account=caller.restricted
    )


@notifications_router.put("/notifications/read-all", summary="Mark all my notifications read")
async def read_all(
    caller: Writer, session: Session, ctx: Ctx, body: Annotated[s.ReadAllIn, Body()]
) -> s.ReadAllOut:
    return await service.mark_all_read(
        session, ctx, caller.account_id, body, ctx.now(), restricted_to_account=caller.restricted
    )


@notifications_router.get("/notifications/{notificationId}", summary="One of my notifications")
async def get_notification(
    caller: Reader,
    session: Session,
    ctx: Ctx,
    notification_id: Annotated[UUID, Path(alias="notificationId")],
) -> s.NotificationView:
    return await service.get_notification(
        session, ctx, caller.account_id, notification_id, ctx.now(),
        restricted_to_account=caller.restricted,
    )  # fmt: skip


@notifications_router.put(
    "/notifications/{notificationId}/read", summary="Mark one notification read (idempotent)"
)
async def read_one(
    caller: Writer,
    session: Session,
    ctx: Ctx,
    notification_id: Annotated[UUID, Path(alias="notificationId")],
) -> s.NotificationView:
    return await service.mark_read(
        session, ctx, caller.account_id, notification_id, ctx.now(),
        restricted_to_account=caller.restricted,
    )  # fmt: skip


# ---- preferences ----


@notifications_router.get("/notification-preferences", summary="My notification preferences")
async def get_preferences(caller: Reader, session: Session, ctx: Ctx) -> s.NotificationPreferences:
    return await service.get_preferences(session, ctx, caller.account_id, ctx.now())


@notifications_router.put(
    "/notification-preferences", summary="Update my preferences (expectedVersion, 409 on conflict)"
)
async def put_preferences(
    caller: Writer,
    session: Session,
    ctx: Ctx,
    body: Annotated[s.NotificationPreferencesIn, Body()],
) -> s.NotificationPreferences:
    return await service.update_preferences(session, ctx, caller.account_id, body, ctx.now())


@notifications_router.put(
    "/notification-preferences/pause", summary="Pause non-critical push (0 resumes)"
)
async def put_pause(
    caller: Writer, session: Session, ctx: Ctx, body: Annotated[s.PauseIn, Body()]
) -> s.NotificationPreferences:
    return await service.pause(session, ctx, caller.account_id, body, ctx.now())


# ---- devices ----


@notifications_router.put(
    "/devices", summary="Register (or refresh) this device's push token for my account"
)
async def register_device(
    caller: DeviceWriter,
    session: Session,
    ctx: Ctx,
    body: Annotated[s.DeviceRegistrationIn, Body()],
) -> s.DeviceView:
    return await service.register_device(
        session, ctx, caller.account_id, caller.session_id, body, ctx.now()
    )


@notifications_router.get("/devices", summary="My registered devices (never their tokens)")
async def list_devices(caller: Reader, session: Session, ctx: Ctx) -> s.DeviceList:
    return await service.list_devices(session, ctx, caller.account_id, caller.session_id, ctx.now())


@notifications_router.patch("/devices/{deviceId}", summary="Update one of my devices")
async def update_device(
    caller: DeviceWriter,
    session: Session,
    ctx: Ctx,
    device_id: Annotated[UUID, Path(alias="deviceId")],
    body: Annotated[s.DeviceUpdateIn, Body()],
) -> s.DeviceView:
    return await service.update_device(
        session, ctx, caller.account_id, caller.session_id, device_id, body, ctx.now()
    )


@notifications_router.delete(
    "/devices/{deviceId}", status_code=204, summary="Remove one of my devices"
)
async def delete_device(
    caller: DeviceWriter,
    session: Session,
    ctx: Ctx,
    device_id: Annotated[UUID, Path(alias="deviceId")],
) -> Response:
    await service.delete_device(session, ctx, caller.account_id, device_id, ctx.now())
    return Response(status_code=204)


# ---- administration (aggregates only) ----


@notifications_admin_router.get("/stats", summary="Delivery health (aggregates, no people)")
async def ops_stats(
    _actor: Annotated[AdminActor, require_admin(perm.STATS_READ)], session: Session, ctx: Ctx
) -> s.NotificationOpsStats:
    return await service.ops_stats(session, ctx, ctx.now())
