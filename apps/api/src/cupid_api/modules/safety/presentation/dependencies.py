"""Route guard of every authenticated member route (Phase 8, ADR 0021 §3).

`member(capability)` = `require_ready_account` + suspension (403 `account_suspended`) + the
capability (403 `capability_restricted`). Both answers describe the CALLER'S OWN state, so they
reveal nothing about anybody else. Services repeat the check under the safety locks (defence in
depth); this guard only gives the early, cheap refusal.
"""

from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application.dependencies import require_ready_account
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.safety.application.policy import safety_of
from cupid_api.modules.safety.domain.errors import account_suspended, capability_restricted
from cupid_api.modules.safety.domain.vocabulary import Capability


def member(capability: Capability | None = None) -> Any:
    """A FastAPI dependency (`Depends(...)`) resolving to the authenticated, unrestricted caller."""

    async def dependency(
        auth: Annotated[AuthenticatedAccount, Depends(require_ready_account)],
        request: Request,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> AuthenticatedAccount:
        state = await safety_of(session, auth.account.id, request.app.state.identity.clock.now())
        if state.suspended:
            raise account_suspended()
        if capability is not None and not state.allows(capability):
            raise capability_restricted()
        return auth

    return Depends(dependency)


async def authenticated_member(
    auth: Annotated[AuthenticatedAccount, Depends(require_ready_account)],
) -> AuthenticatedAccount:
    """The caller of routes that stay open to a SUSPENDED account (safety, reports, measures)."""
    return auth
