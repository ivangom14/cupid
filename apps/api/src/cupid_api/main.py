"""Application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from cupid_api.api.v1.router import build_api_router
from cupid_api.core.config import Settings, get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.core.errors import register_exception_handlers
from cupid_api.core.logging import configure_logging
from cupid_api.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from cupid_api.modules.identity.bootstrap import build_identity_container
from cupid_api.modules.identity.presentation.cookies import CLIENT_HEADER
from cupid_api.modules.identity.presentation.errors import register_identity_exception_handlers
from cupid_api.modules.profiles.application.service import ProfileService
from cupid_api.modules.profiles.infrastructure.memory_store import InMemoryProfileStore
from cupid_api.modules.profiles.presentation.routers import register_profile_exception_handlers


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.api_version,
        openapi_url="/api/v1/openapi.json",
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        lifespan=lifespan,
        separate_input_output_schemas=False,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = create_sessionmaker(engine)
    app.state.identity = build_identity_container(settings)

    # Last added = outermost.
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
            "X-Dev-User-Id",
            CLIENT_HEADER,
        ],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    register_identity_exception_handlers(app)
    if settings.dev_sandbox_enabled:
        logging.getLogger("cupid_api.sandbox").warning(
            "Development sandbox enabled: /api/v1/me/* trusts X-Dev-User-Id (NOT authentication)."
        )
        app.state.profile_service = ProfileService(InMemoryProfileStore())
        register_profile_exception_handlers(app)
    app.include_router(build_api_router(settings))
    return app


app = create_app()
