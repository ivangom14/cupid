"""Notification tests (Phase 12): the matchmaking test bed with the in-memory push provider.

Real PostgreSQL, fake clock, nothing ever leaves the process. Cursors are reset per test with a
floor in the past (the migration creates them at the END of each source).
"""

from typing import Any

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
from tests.matchmaking.conftest import make_bed  # noqa: F401
from tests.matchmaking.helpers import Bed

ID_SOURCES = ("connection_events", "security_events", "reputation_ledger", "ranking")
AT_SOURCES = ("chat", "moderation_actions", "moderation_appeals")


@pytest.fixture(autouse=True)
async def clean_notification_registry(clean_tables: None) -> None:  # noqa: F811
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE connection_events, safety_events, evaluation_policies, evaluation_audit,"
                " reputation_cursors, reputation_ranking_runs, reputation_spotlight_runs,"
                " notification_cursors, moderation_actions CASCADE"
            )
        )
        for source in ID_SOURCES:
            await conn.execute(
                text(
                    "INSERT INTO notification_cursors (source, position, position_at,"
                    " floor_position, floor_at) VALUES (:s, 0, '2000-01-01', 0, '2000-01-01')"
                ),
                {"s": source},
            )
        for source in AT_SOURCES:
            await conn.execute(
                text(
                    "INSERT INTO notification_cursors (source, position_at, floor_at)"
                    " VALUES (:s, '2000-01-01', '2000-01-01')"
                ),
                {"s": source},
            )
    await engine.dispose()


@pytest.fixture
def bed(make_bed: Any) -> Bed:  # noqa: F811
    created: Bed = make_bed(push_provider="fake")
    return created
