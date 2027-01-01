"""`require_admin`: the administrative gate (ADR 0022 §9). On EVERY request it reads the database:
valid token, active account, not suspended, a grant in force that carries the permission, the
second factor (ADR 0034) and, for high-impact routes, a recent sign-in. A refusal of an
authenticated person is audited (`result='denied'`, rate-limited so the log cannot be flooded).
Revoking a grant (or suspending the moderator) cuts access on the very next request."""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.core.logging import request_id_var
from cupid_api.modules.identity.application.dependencies import current_account
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.moderation.application import audit, grants, mfa
from cupid_api.modules.moderation.application.actor import AdminActor
from cupid_api.modules.moderation.application.context import ModerationContext
from cupid_api.modules.moderation.domain.errors import (
    ModerationError,
    admin_forbidden,
    mfa_not_enrolled,
    mfa_required,
    rate_limited,
)
from cupid_api.modules.moderation.domain.mfa import ATTEMPTS_PER_MINUTE
from cupid_api.modules.moderation.domain.permissions import permissions_of
from cupid_api.modules.safety.application.policy import safety_of

logger = logging.getLogger("cupid_api.moderation")
_DENIED_AUDITS_PER_HOUR = 20


def get_ctx(request: Request) -> ModerationContext:
    ctx: ModerationContext = request.app.state.moderation
    return ctx


Ctx = Annotated[ModerationContext, Depends(get_ctx)]
Db = Annotated[AsyncSession, Depends(get_session)]


async def _audit_denied(
    request: Request, ctx: ModerationContext, account_id: Any, permission: str | None, why: str
) -> None:
    now = ctx.now()
    limiter = request.app.state.identity.limiter
    if limiter.hit(f"admin-denied:{account_id}", _DENIED_AUDITS_PER_HOUR, 3600, now) is not None:
        return
    try:
        async with request.app.state.sessionmaker() as session:
            await audit.append(
                session,
                now=now,
                action="admin.denied",
                resource_kind="admin_api",
                resource_id=request.url.path[:200],
                actor_kind="system",
                actor_id=account_id,
                reason=f"{why}:{permission or 'any'}",
                result="denied",
                correlation_id=request_id_var.get(),
            )
            await session.commit()
    except Exception as exc:  # never turn an audit hiccup into a different answer
        # B-05: the type only (a traceback may carry PostgreSQL DETAIL with row data).
        logger.error(
            "could not audit a denied administrative request",
            extra={"error_type": type(exc).__name__},
        )


async def _roles_or_refuse(
    request: Request,
    ctx: ModerationContext,
    session: AsyncSession,
    account_id: uuid.UUID,
    permission: str | None,
    now: datetime,
) -> tuple[frozenset[str], frozenset[str]]:
    """Rate limit and a role in force (with `permission`) on a non-suspended account."""
    retry = request.app.state.identity.limiter.hit(
        f"admin:{account_id}", ctx.settings.admin_requests_per_minute, 60, now
    )
    if retry is not None:
        raise rate_limited(retry)
    roles = await grants.roles_of(session, account_id)
    perms = permissions_of(roles)
    suspended = (await safety_of(session, account_id, now)).suspended
    if not roles or suspended or (permission is not None and permission not in perms):
        why = "suspended" if suspended and roles else ("no_role" if not roles else "permission")
        await _audit_denied(request, ctx, account_id, permission, why)
        raise admin_forbidden()
    return roles, perms


async def _require_second_factor(
    request: Request,
    ctx: ModerationContext,
    session: AsyncSession,
    account_id: uuid.UUID,
    session_id: uuid.UUID,
    permission: str | None,
    now: datetime,
) -> None:
    """ADR 0034: required in the enforced environments and for any account with an active
    factor; then this sign-in session must have been elevated recently."""
    settings = ctx.settings
    state = await mfa.factor_status(session, account_id)
    enforced = settings.app_env in settings.admin_mfa_enforced_envs
    if not enforced and state != "active":
        return
    if state is None:
        await _audit_denied(request, ctx, account_id, permission, "mfa_not_enrolled")
        raise mfa_not_enrolled()
    if (
        state != "active"
        or await mfa.elevated_until(session, settings, account_id, session_id, now) is None
    ):
        await _audit_denied(request, ctx, account_id, permission, "mfa")
        raise mfa_required()


def require_admin(permission: str | None, *, high_impact: bool = False) -> Any:
    """Dependency factory: `permission=None` only requires some administrative role."""

    async def dependency(
        request: Request,
        auth: Annotated[AuthenticatedAccount, Depends(current_account)],
        session: Db,
        ctx: Ctx,
    ) -> AdminActor:
        settings = ctx.settings
        now = ctx.now()
        account_id = auth.account.id
        roles, perms = await _roles_or_refuse(request, ctx, session, account_id, permission, now)
        await _require_second_factor(
            request, ctx, session, account_id, auth.session.id, permission, now
        )
        actor = AdminActor(
            account_id=account_id,
            roles=roles,
            permissions=perms,
            session_started_at=auth.session.created_at,
            request_id=request_id_var.get(),
        )
        if high_impact:
            try:
                actor.require_recent_login(now, settings.admin_reauth_window_minutes)
            except ModerationError:
                await _audit_denied(request, ctx, account_id, permission, "reauthentication")
                raise
        return actor

    return Depends(dependency)


@dataclass(frozen=True)
class MfaCallerInfo:
    account_id: uuid.UUID
    session_id: uuid.UUID  # from the access token, never from the client
    request_id: str | None


def require_mfa_caller() -> Any:
    """The second-factor routes: a role in force, but (obviously) no elevation yet."""

    async def dependency(
        request: Request,
        auth: Annotated[AuthenticatedAccount, Depends(current_account)],
        session: Db,
        ctx: Ctx,
    ) -> MfaCallerInfo:
        now = ctx.now()
        account_id = auth.account.id
        await _roles_or_refuse(request, ctx, session, account_id, None, now)
        if request.method == "POST":
            retry = request.app.state.identity.limiter.hit(
                f"admin-mfa:{account_id}", ATTEMPTS_PER_MINUTE, 60, now
            )
            if retry is not None:
                raise rate_limited(retry)
        return MfaCallerInfo(account_id, auth.session.id, request_id_var.get())

    return Depends(dependency)
