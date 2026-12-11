"""Phase 4 security suite: reuses identity + photos fixtures (real PostgreSQL, real photo storage)."""

from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.identity.conftest import (  # noqa: F401 - fixtures re-exported for this package
    ORIGIN,
    PASSWORD,
    TEST_DB,
    Harness,
    HarnessFactory,
    clean_tables,
    make_harness,
    migrated_database,
)
from tests.photos.conftest import (  # noqa: F401 - fixtures re-exported for this package
    ana,
    ben,
    make_photo_harness,
    media_root,
    ph,
)
from tests.photos.helpers import Session

__all__ = ["ORIGIN", "PASSWORD", "Harness", "Session", "bearer", "ph", "sql", "stored_files"]

ME = "/api/v1/me"
CONSENT = {"kind": "sensitive_profile_data", "version": "2026-12-dev"}


async def sql(query: str, **params: Any) -> list[tuple[Any, ...]]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(query), params)
        rows = [tuple(r) for r in result.all()] if result.returns_rows else []
    await engine.dispose()
    return rows


def bearer(token: str, **extra: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", **extra}


async def consent(h: Harness, token: str, granted: bool = True) -> httpx.Response:
    return await h.put(
        "/api/v1/account/consents", {"decisions": [{**CONSENT, "granted": granted}]}, token=token
    )


def stored_files(root: Path) -> list[Path]:
    """Every file under the media root (sync on purpose: tiny directory walk)."""
    return [p for p in root.rglob("*") if p.is_file()] if root.exists() else []
