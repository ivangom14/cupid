"""Connections tests (Phase 7): the matchmaking/evaluations test bed (real PostgreSQL, fake clock).

Shared by subagents A and B (read-only for them; the orchestrator owns it). `connection_events`
hangs from no account, so it is emptied per test (the other tables cascade from `accounts`).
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
async def clean_connection_registry(clean_tables: None) -> None:  # noqa: F811
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE connection_events, evaluation_policies, evaluation_audit")
        )
    await engine.dispose()
