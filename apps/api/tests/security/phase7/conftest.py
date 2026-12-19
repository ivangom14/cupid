"""Phase 7 security suite: the connections bed (real PostgreSQL, fake clock, media in tmp)."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.identity.conftest import TEST_DB, clean_tables  # noqa: F401
from tests.matchmaking.conftest import bed, make_bed  # noqa: F401


@pytest.fixture(autouse=True)
async def clean_connection_registry(clean_tables: None) -> None:  # noqa: F811
    """`connection_events` and the evaluation registries hang from no account: empty per test."""
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE connection_events, evaluation_policies, evaluation_audit")
        )
    await engine.dispose()
