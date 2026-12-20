"""Static administrative panel served by the API at `/admin/` (ADR 0022 §9).

Only when `ADMIN_PANEL_ENABLED` (development/test by default). Strict CSP, no framing, no cache:
the panel is plain HTML + ES modules from `apps/admin` and talks to `/api/v1/admin/*` only."""

from typing import Any

from fastapi import FastAPI
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from cupid_api.core.config import Settings

PANEL_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' blob:; script-src 'self'; style-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "Cache-Control": "no-store",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class PanelFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Any:
        response = await super().get_response(path, scope)
        for key, value in PANEL_HEADERS.items():
            response.headers[key] = value
        return response


def mount_admin_panel(app: FastAPI, settings: Settings) -> bool:
    """Mount the panel; False when disabled or the directory does not exist."""
    if not settings.admin_panel_enabled or not settings.admin_panel_dir.is_dir():
        return False
    app.mount(
        "/admin",
        PanelFiles(directory=settings.admin_panel_dir, html=True, follow_symlink=False),
        name="admin-panel",
    )
    return True
