from fastapi import APIRouter

from cupid_api.core.config import Settings
from cupid_api.health.router import router as health_router
from cupid_api.modules.identity.presentation.routers import (
    account_router,
    auth_router,
    legal_router,
)
from cupid_api.modules.profiles.presentation.routers import catalog_router, me_router


def build_api_router(settings: Settings) -> APIRouter:
    """`/me/*` (development sandbox) is mounted only when `settings.dev_sandbox_enabled`."""
    api_router = APIRouter(prefix="/api/v1")
    api_router.include_router(health_router)
    api_router.include_router(catalog_router)
    api_router.include_router(legal_router)
    api_router.include_router(auth_router)
    api_router.include_router(account_router)
    if settings.dev_sandbox_enabled:
        api_router.include_router(me_router)
    return api_router
