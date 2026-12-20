"""HTTP routers of the moderation module (Phase 8, contract 08 §B4-§B5)."""

from fastapi import APIRouter

from cupid_api.modules.moderation.presentation.admin_routers import admin_router
from cupid_api.modules.moderation.presentation.user_routers import measures_router, reports_router


def moderation_routers() -> list[APIRouter]:
    """User routes (`/reports`, `/me/measures`) and admin routes (`/admin/*`)."""
    return [reports_router, measures_router, admin_router]
