"""Application factory."""

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from cupid_api.api.v1.router import build_api_router
from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.core.config import Settings, get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.core.errors import register_exception_handlers
from cupid_api.core.logging import configure_logging
from cupid_api.core.middleware import (
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from cupid_api.core.public_pages import mount_public_pages
from cupid_api.modules.chat.bootstrap import install_chat
from cupid_api.modules.chat.realtime.install import realtime_lifespan
from cupid_api.modules.connections.bootstrap import (
    connections_lifespan,
    connections_retention_lifespan,
    install_connections,
)
from cupid_api.modules.evaluations.bootstrap import evaluations_lifespan, install_evaluations
from cupid_api.modules.identity.bootstrap import build_identity_container
from cupid_api.modules.identity.presentation.cookies import CLIENT_HEADER
from cupid_api.modules.identity.presentation.errors import register_identity_exception_handlers
from cupid_api.modules.identity.retention import identity_retention_lifespan
from cupid_api.modules.matchmaking.bootstrap import install_matchmaking, matchmaking_lifespan
from cupid_api.modules.moderation.bootstrap import (
    install_moderation,
    moderation_retention_lifespan,
)
from cupid_api.modules.moderation.presentation.panel import mount_admin_panel
from cupid_api.modules.notifications.bootstrap import (
    install_notifications,
    notifications_lifespan,
)
from cupid_api.modules.photos.bootstrap import install_photos, photos_lifespan
from cupid_api.modules.profiles.bootstrap import install_profiles
from cupid_api.modules.reputation.bootstrap import install_reputation, reputation_lifespan
from cupid_api.modules.safety.bootstrap import install_safety, safety_lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with (
            photos_lifespan(app),
            matchmaking_lifespan(app),
            evaluations_lifespan(app),
            connections_lifespan(app),
            safety_lifespan(app),
            realtime_lifespan(app),
            reputation_lifespan(app),
            notifications_lifespan(app),
            identity_retention_lifespan(app),
            moderation_retention_lifespan(app),
            connections_retention_lifespan(app),
        ):
            yield
        await engine.dispose()

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.api_version,
        # B-04: the schema is not published in production (staging keeps it for review).
        openapi_url=None if settings.app_env == "production" else "/api/v1/openapi.json",
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        lifespan=lifespan,
        separate_input_output_schemas=False,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = create_sessionmaker(engine)
    app.state.identity = build_identity_container(settings)
    # Phase 5: profiles/photos publish changes here (before commit); matchmaking listens.
    app.state.account_changes = AccountChangeHub()

    # Last added = outermost.
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=settings.request_body_max_bytes,
        # Photo bytes stream to the photos service, which enforces the photo size limit itself.
        exempt=(re.compile(r"^/api/v1/me/photos/[^/]+/content$"),),
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        # The web client sends the HttpOnly refresh cookie to /auth/refresh|logout only.
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
            "X-Request-ID",
            CLIENT_HEADER,
        ],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    register_identity_exception_handlers(app)
    install_safety(app, settings, app.state.identity)  # first: others register resolvers/listeners
    install_profiles(app, settings, app.state.identity)
    install_photos(app, settings, app.state.identity)
    install_matchmaking(app, settings, app.state.identity)  # after profiles/photos (listener order)
    install_evaluations(app, settings, app.state.identity)  # after matchmaking (listener order)
    install_connections(app, settings, app.state.identity)  # after evaluations (listener first)
    # Phase 9: after connections (it reads its facade and registers its resolver in safety) and
    # before moderation (a reported message is captured through chat).
    install_chat(app, settings, app.state.identity)
    install_moderation(app, settings, app.state.identity)  # after connections (deletion listener)
    # Phase 10: last; it only reads the others through their `application` facades.
    install_reputation(app, settings, app.state.identity)
    # Phase 12: after everything; it only reads the others through their `application` facades.
    install_notifications(app, settings, app.state.identity)
    app.include_router(build_api_router(settings))
    mount_admin_panel(app, settings)  # static panel at /admin/ (development/test by default)
    mount_public_pages(app, settings)  # Phase 15: /legal, /cuenta (also in production)
    return app


app = create_app()
