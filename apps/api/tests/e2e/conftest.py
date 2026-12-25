"""End-to-end journey (Phase 13): the matchmaking test bed (real PostgreSQL, memory mail, fake
clock, media in tmp). Registries without an account FK are emptied per test."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.identity.conftest import (  # noqa: F401  (fixtures are registered by import)
    TEST_DB,
    clean_tables,
    make_harness,
    migrated_database,
)
from tests.matchmaking.conftest import bed, make_bed  # noqa: F401


@pytest.fixture(autouse=True)
async def clean_registries(clean_tables: None) -> None:  # noqa: F811
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE connection_events, safety_events, evaluation_policies, evaluation_audit,"
                " evasion_key_versions"
            )
        )
    await engine.dispose()
