"""FastAPI dependencies other modules use to require an authenticated account.

`current_account`: valid Bearer access token + live session (401 otherwise).
`require_ready_account`: additionally no pending requirements (403 `account_requirements_pending`);
Phase 4 uses it for the real `/me/*`. The development sandbox never goes through these.
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.application.service import AuthenticatedAccount, IdentityService
from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode

_bearer = HTTPBearer(auto_error=False, description="Short-lived access token (JWT).")


def get_container(request: Request) -> IdentityContainer:
    container: IdentityContainer = request.app.state.identity
    return container


async def get_identity_service(
    session: Annotated[AsyncSession, Depends(get_session)],
    container: Annotated[IdentityContainer, Depends(get_container)],
) -> IdentityService:
    return IdentityService(session, container)


async def current_account(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> AuthenticatedAccount:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AuthError(401, AuthErrorCode.NOT_AUTHENTICATED, "Authentication required.")
    return await service.authenticate(credentials.credentials)


async def require_ready_account(
    auth: Annotated[AuthenticatedAccount, Depends(current_account)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> AuthenticatedAccount:
    if (await service.snapshot(auth.account)).requirements:
        raise AuthError(
            403,
            AuthErrorCode.ACCOUNT_REQUIREMENTS_PENDING,
            "Complete the pending account requirements first.",
        )
    return auth
