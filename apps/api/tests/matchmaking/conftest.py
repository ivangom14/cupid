"""Matchmaking tests: real PostgreSQL (`cupid_test`), memory mail, fake clock, media in tmp."""

from pathlib import Path
from typing import Any

import pytest

from tests.identity.conftest import (  # noqa: F401  (fixtures are registered by import)
    Harness,
    HarnessFactory,
    clean_tables,
    make_harness,
    migrated_database,
)
from tests.matchmaking.helpers import Bed


@pytest.fixture
def make_bed(make_harness: HarnessFactory, tmp_path: Path) -> Any:  # noqa: F811
    def factory(**overrides: Any) -> Bed:
        values: dict[str, Any] = {
            "media_root": tmp_path / "media",
            "photo_maintenance_interval_seconds": 0,
            "photo_uploads_per_hour": 1000,
            "matchmaking_generation_interval_seconds": 0,
            "rate_limit_enabled": False,
        }
        values.update(overrides)
        return Bed(make_harness(**values))

    return factory


@pytest.fixture
def bed(make_bed: Any) -> Bed:
    created: Bed = make_bed()
    return created
