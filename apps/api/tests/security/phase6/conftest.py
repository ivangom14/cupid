"""Phase 6 security suite: reuses the matchmaking bed (real PostgreSQL, fake clock, media in tmp)."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.identity.conftest import TEST_DB, clean_tables  # noqa: F401
from tests.matchmaking.conftest import bed, make_bed  # noqa: F401


@pytest.fixture(autouse=True)
async def clean_evaluation_registry(clean_tables: None) -> None:  # noqa: F811
    """`evaluation_policies` and `evaluation_audit` hang from no account: empty them per test."""
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE evaluation_policies, evaluation_audit"))
    await engine.dispose()
