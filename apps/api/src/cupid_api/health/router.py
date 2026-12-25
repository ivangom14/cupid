import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.config import Settings
from cupid_api.core.db import get_session
from cupid_api.core.jobs import jobs_of
from cupid_api.health.schemas import LivenessResponse, ReadinessChecks, ReadinessResponse

router = APIRouter(prefix="/health", tags=["health"])
logger = logging.getLogger("cupid_api.health")


@router.get("", summary="Liveness probe (no dependencies checked)")
async def liveness(request: Request) -> LivenessResponse:
    settings: Settings = request.app.state.settings
    return LivenessResponse(
        status="ok",
        service="cupii-api",
        version=settings.api_version,
        environment=settings.app_env,
    )


@router.get(
    "/ready",
    summary="Readiness probe (database; reports background jobs)",
    responses={503: {"model": ReadinessResponse, "description": "A dependency is unavailable"}},
)
async def readiness(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ReadinessResponse:
    settings: Settings = request.app.state.settings
    try:
        async with asyncio.timeout(settings.db_ready_timeout):
            await session.execute(text("SELECT 1"))
    except Exception as exc:
        # Only the exception type is logged; details stay internal.
        logger.warning("readiness database check failed", extra={"error_type": type(exc).__name__})
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="unavailable",
            checks=ReadinessChecks(database="unavailable"),
            jobs=jobs_of(request.app).statuses(),
        )
    return ReadinessResponse(
        status="ok", checks=ReadinessChecks(database="ok"), jobs=jobs_of(request.app).statuses()
    )
