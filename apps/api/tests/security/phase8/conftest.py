"""Phase 8 security suite: the connections bed (real PostgreSQL, fake clock, media in tmp) with the
real safety/moderation modules wired. Registries that hang from no account are emptied per test."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.modules.photos.application.queries import configure_publication_policy
from tests.identity.conftest import TEST_DB, clean_tables  # noqa: F401
from tests.matchmaking.conftest import bed, make_bed  # noqa: F401


@pytest.fixture(autouse=True)
async def clean_phase8_registry(clean_tables: None) -> None:  # noqa: F811
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE connection_events, safety_events, evaluation_policies,"
                " evaluation_audit, moderation_audit_log, admin_grants"
            )
        )
    await engine.dispose()
    configure_publication_policy("post_review")
