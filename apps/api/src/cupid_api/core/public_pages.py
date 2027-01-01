"""Public static pages (Phase 15, ADR 0036): legal texts and the web account-deletion page.

Served from `PUBLIC_PAGES_DIR` (`apps/public-web`) in every environment, production included
(store requirement), unless `PUBLIC_PAGES_ENABLED=false`. Plain HTML/CSS/JS of our own: strict
CSP, no third parties, no framing, no referrer. A missing folder is skipped, never an error.
"""

import logging

from fastapi import FastAPI
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from cupid_api.core.config import Settings

logger = logging.getLogger("cupid_api.public_pages")

# `assets` holds the shared stylesheet of the pages.
SECTIONS = ("legal", "cuenta", "assets")
PUBLIC_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


class PublicFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        for key, value in PUBLIC_HEADERS.items():
            response.headers[key] = value
        return response


REQUIRED_ENVS = frozenset({"staging", "production"})


def mount_public_pages(app: FastAPI, settings: Settings) -> list[str]:
    """Mount the existing sections; returns their names."""
    if not settings.public_pages_enabled:
        return []
    mounted: list[str] = []
    for section in SECTIONS:
        directory = settings.public_pages_dir / section
        if not directory.is_dir():
            if settings.app_env in REQUIRED_ENVS:
                # Google Play's web deletion and the public legal pages must exist once deployed.
                msg = (
                    f"PUBLIC_PAGES_ENABLED but {section!r} is missing under PUBLIC_PAGES_DIR: set "
                    "PUBLIC_PAGES_DIR to the copied apps/public-web or PUBLIC_PAGES_ENABLED=false"
                )
                raise RuntimeError(msg)
            logger.info("public pages section not available", extra={"section": section})
            continue
        app.mount(
            f"/{section}",
            PublicFiles(directory=directory, html=True, follow_symlink=False),
            name=f"public-{section}",
        )
        mounted.append(section)
    return mounted
