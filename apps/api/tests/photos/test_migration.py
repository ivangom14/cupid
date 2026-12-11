"""Migration 0004: reversible, no drift between the model and the database."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

from cupid_api.core.config import Settings
from cupid_api.core.db import Base
from cupid_api.modules.photos.infrastructure import models as _models  # noqa: F401

API_ROOT = Path(__file__).resolve().parents[2]
URL = Settings().test_database_url.get_secret_value()


def _cfg() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = URL
    return cfg


def _has_table() -> bool:
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn:
            return sa.inspect(conn).has_table("profile_photos")
    finally:
        engine.dispose()


@pytest.mark.db
def test_downgrade_and_upgrade_are_safe_and_idempotent() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    assert _has_table()
    command.downgrade(cfg, "0003")
    assert not _has_table()
    command.upgrade(cfg, "head")
    assert _has_table()


@pytest.mark.db
def test_no_drift_between_model_and_migration() -> None:
    command.upgrade(_cfg(), "head")
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn:
            diffs = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    finally:
        engine.dispose()
    mine = [d for d in diffs if "profile_photos" in repr(d)]
    assert mine == []


@pytest.mark.db
def test_constraints_enforced_by_the_database() -> None:
    command.upgrade(_cfg(), "head")
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn, conn.begin() as outer:
            account = conn.execute(
                sa.text("INSERT INTO accounts (id) VALUES (gen_random_uuid()) RETURNING id")
            ).scalar_one()

            def insert(status: str, position: int | None, key: str) -> None:
                conn.execute(
                    sa.text(
                        "INSERT INTO profile_photos (id, account_id, client_upload_id, status,"
                        " position, storage_key, width, height, byte_size, ready_at, deleted_at)"
                        " VALUES (gen_random_uuid(), :a, gen_random_uuid(), :s, :p, :k,"
                        " 1, 1, 1, now(), now())"
                    ),
                    {"a": account, "s": status, "p": position, "k": key},
                )

            bad = [
                ("ready", None, "a" * 32),  # ready needs a position
                ("pending_upload", 0, "b" * 32),  # position only for ready
                ("ready", 6, "c" * 32),  # range
                ("sold", None, "d" * 32),  # unknown state
                ("pending_upload", None, "NOT-HEX"),  # key format
            ]
            for status, position, key in bad:
                with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():
                    insert(status, position, key)
            insert("ready", 0, "e" * 32)
            with (
                pytest.raises(sa.exc.IntegrityError),
                conn.begin_nested(),
            ):  # UNIQUE (account, position)
                insert("ready", 0, "f" * 32)
            outer.rollback()  # leave the test database untouched
    finally:
        engine.dispose()
