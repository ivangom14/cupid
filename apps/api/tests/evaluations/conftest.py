"""Evaluations tests: the matchmaking test bed (real PostgreSQL, memory mail, fake clock)."""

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
async def clean_evaluation_registry(clean_tables: None) -> None:  # noqa: F811
    """`evaluation_policies` and `evaluation_audit` hang from no account: empty them per test."""
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE evaluation_policies, evaluation_audit"))
    await engine.dispose()
