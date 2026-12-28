"""0015_pair_quips: the model mirrors the migration."""

from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.core.db import Base
from cupid_api.modules.matchmaking.infrastructure import quip_models  # noqa: F401
from tests.identity.conftest import TEST_DB

pytestmark = pytest.mark.db

API_ROOT = Path(__file__).resolve().parents[3]


async def test_model_matches_the_migrated_table() -> None:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)

    def diff(conn: Any) -> list[Any]:
        return list(compare_metadata(MigrationContext.configure(conn), Base.metadata))

    async with engine.connect() as conn:
        diffs = await conn.run_sync(diff)
    await engine.dispose()
    assert [d for d in diffs if "matchmaking_pair_quips" in str(d)] == []


def test_downgrade_and_upgrade_again() -> None:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = TEST_DB
    command.downgrade(cfg, "0014")
    command.upgrade(cfg, "head")
