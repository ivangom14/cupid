"""Reputation tests (Phase 10): the matchmaking test bed (real PostgreSQL, fake clock).

`connection_events`, `safety_events` and the reputation tables that hang from no account are
emptied per test (the others cascade from `accounts`).
"""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.identity.conftest import (  # noqa: F401  (fixtures are registered by import)
    TEST_DB,
    Harness,
    HarnessFactory,
    clean_tables,
    make_harness,
    migrated_database,
)
from tests.matchmaking.conftest import bed, make_bed  # noqa: F401


@pytest.fixture(autouse=True)
async def clean_reputation_registry(clean_tables: None) -> None:  # noqa: F811
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE connection_events, safety_events, evaluation_policies, evaluation_audit,"
                " reputation_cursors, reputation_ranking_runs, reputation_spotlight_runs CASCADE"
            )
        )
    await engine.dispose()
