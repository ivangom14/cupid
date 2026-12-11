"""Photo tests: real PostgreSQL (`cupid_test`), media root in `tmp_path`, maintenance disabled."""

from pathlib import Path
from typing import Any

import pytest

from cupid_api.modules.photos.application.container import PhotosContainer
from tests.identity.conftest import (  # noqa: F401  (fixtures reused: DB, clean tables, harness)
    Harness,
    HarnessFactory,
    clean_tables,
    make_harness,
    migrated_database,
)
from tests.photos.helpers import Session


@pytest.fixture
def media_root(tmp_path: Path) -> Path:
    return tmp_path / "media"


@pytest.fixture
def make_photo_harness(make_harness: HarnessFactory, media_root: Path) -> Any:  # noqa: F811
    def factory(**overrides: Any) -> Harness:
        values: dict[str, Any] = {
            "media_root": media_root,
            "photo_maintenance_interval_seconds": 0,
            "photo_uploads_per_hour": 1000,
        }
        values.update(overrides)
        return make_harness(**values)

    return factory


@pytest.fixture
def ph(make_photo_harness: Any) -> Harness:
    h: Harness = make_photo_harness()
    return h


@pytest.fixture
async def ana(ph: Harness) -> Session:
    return await Session.create(ph, "ana@example.com")


@pytest.fixture
async def ben(ph: Harness) -> Session:
    return await Session.create(ph, "ben@example.com")


def container_of(h: Harness) -> PhotosContainer:
    c: PhotosContainer = h.app.state.photos
    return c
