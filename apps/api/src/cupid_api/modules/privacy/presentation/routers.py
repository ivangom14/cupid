"""`POST /account/data-export` (GDPR art. 15 and 20)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.db import get_session
from cupid_api.modules.identity.application import privacy_facts as identity_privacy
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.application.dependencies import current_account, get_container
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from cupid_api.modules.identity.presentation.schemas import AuthProblem
from cupid_api.modules.privacy.application.export import build_sections
from cupid_api.modules.privacy.presentation.schemas import DataExport, DataExportRequest

_P: dict[str, Any] = {"model": AuthProblem}

privacy_router = APIRouter(
    prefix="/account", tags=["privacy"], responses={401: _P, 403: _P, 422: _P, 429: _P}
)


@privacy_router.post(
    "/data-export", summary="Download a copy of your own data (JSON attachment, 3 per 24 h)"
)
async def data_export(
    body: DataExportRequest,
    response: Response,
    auth: Annotated[AuthenticatedAccount, Depends(current_account)],
    session: Annotated[AsyncSession, Depends(get_session)],
    container: Annotated[IdentityContainer, Depends(get_container)],
) -> DataExport:
    """`current_account`, not `require_ready_account`: the right of access does not depend on
    pending requirements or restrictions."""
    account_id = auth.account.id
    await identity_privacy.confirm_data_export(session, container, auth, body.password)
    now = container.clock.now()
    sections = await build_sections(session, account_id, now)
    identity_privacy.record_data_export(session, account_id, now)
    await session.commit()
    response.headers["Content-Disposition"] = (
        f'attachment; filename="cupii-datos-{now.date().isoformat()}.json"'
    )
    response.headers["Cache-Control"] = "no-store"
    return DataExport(generated_at=now, sections=sections)
