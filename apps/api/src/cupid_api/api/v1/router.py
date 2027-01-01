from fastapi import APIRouter

from cupid_api.core.config import Settings
from cupid_api.health.router import router as health_router
from cupid_api.modules.chat.presentation.routers import conversations_router
from cupid_api.modules.connections.presentation.routers import (
    connection_media_router,
    connections_router,
    impact_router,
    matches_router,
    recommendations_router,
)
from cupid_api.modules.evaluations.presentation.routers import evaluations_router
from cupid_api.modules.identity.presentation.routers import (
    account_router,
    auth_router,
    deletion_router,
    legal_router,
)
from cupid_api.modules.matchmaking.presentation.routers import (
    assignment_media_router,
    cupid_router,
)
from cupid_api.modules.moderation.presentation.routers import moderation_routers
from cupid_api.modules.notifications.presentation.routers import (
    notifications_admin_router,
    notifications_router,
)
from cupid_api.modules.photos.presentation.routers import media_router, photos_router
from cupid_api.modules.privacy.presentation.routers import privacy_router
from cupid_api.modules.profiles.presentation.routers import catalog_router, me_router
from cupid_api.modules.reputation.presentation.routers import feedback_router, reputation_router
from cupid_api.modules.safety.presentation.routers import safety_routers


def build_api_router(settings: Settings) -> APIRouter:
    """Phase 4: `/me/*` is authenticated and persisted (the dev sandbox was retired, ADR 0015)."""
    api_router = APIRouter(prefix="/api/v1")
    api_router.include_router(health_router)
    api_router.include_router(catalog_router)
    api_router.include_router(legal_router)
    api_router.include_router(auth_router)
    api_router.include_router(account_router)
    api_router.include_router(deletion_router)  # Phase 15: public web deletion
    api_router.include_router(me_router)
    api_router.include_router(photos_router)
    api_router.include_router(media_router)
    api_router.include_router(cupid_router)
    api_router.include_router(evaluations_router)
    api_router.include_router(assignment_media_router)
    api_router.include_router(recommendations_router)
    api_router.include_router(matches_router)
    api_router.include_router(connections_router)
    api_router.include_router(impact_router)
    api_router.include_router(connection_media_router)
    api_router.include_router(conversations_router)  # Phase 9
    api_router.include_router(reputation_router)  # Phase 10
    api_router.include_router(feedback_router)  # Phase 10
    for router in (*safety_routers(), *moderation_routers()):  # Phase 8
        api_router.include_router(router)
    api_router.include_router(notifications_router)  # Phase 12
    api_router.include_router(notifications_admin_router)  # Phase 12 (require_admin)
    api_router.include_router(privacy_router)  # Phase 15
    return api_router
