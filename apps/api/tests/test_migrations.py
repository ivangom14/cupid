from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from cupid_api.core.config import Settings

API_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.db
def test_upgrade_head_then_downgrade_base() -> None:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = Settings().test_database_url.get_secret_value()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
