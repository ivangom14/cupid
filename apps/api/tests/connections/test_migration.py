"""Migration 0007: reversible, upgrade from 0006 keeps existing data, no drift, lock constraint."""

import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

from cupid_api.core.config import Settings
from cupid_api.core.db import Base
from cupid_api.modules.connections.infrastructure import models as _models  # noqa: F401
from cupid_api.modules.evaluations.infrastructure import models as _ev_models  # noqa: F401
from cupid_api.modules.matchmaking.infrastructure import models as _mm_models  # noqa: F401

API_ROOT = Path(__file__).resolve().parents[2]
URL = Settings().test_database_url.get_secret_value()
NEW_TABLES = {
    "connection_opportunities",
    "connection_participants",
    "matches",
    "connection_evidence",
    "connection_operations",
    "connection_events",
}

pytestmark = pytest.mark.db


def _cfg() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = URL
    return cfg


def _tables() -> set[str]:
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn:
            return set(sa.inspect(conn).get_table_names())
    finally:
        engine.dispose()


def _pair_columns() -> set[str]:
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn:
            return {c["name"] for c in sa.inspect(conn).get_columns("matchmaking_pairs")}
    finally:
        engine.dispose()


def test_head_0006_head_is_reversible() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    assert _tables() >= NEW_TABLES and "recommendation_lock" in _pair_columns()
    command.downgrade(cfg, "0006")
    assert not (NEW_TABLES & _tables())
    assert "recommendation_lock" not in _pair_columns()
    command.upgrade(cfg, "head")
    assert _tables() >= NEW_TABLES and "recommendation_lock" in _pair_columns()


def test_upgrade_from_0006_keeps_pairs_assignments_and_cycles() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0006")
    low, high = sorted([uuid.uuid4(), uuid.uuid4()])
    cupid = uuid.uuid4()
    engine = sa.create_engine(URL)
    try:
        with engine.begin() as conn:
            conn.execute(sa.text("TRUNCATE accounts CASCADE"))
            for who in (low, high, cupid):
                conn.execute(sa.text("INSERT INTO accounts (id) VALUES (:a)"), {"a": who})
            pair = uuid.uuid4()
            conn.execute(
                sa.text(
                    "INSERT INTO matchmaking_pairs (id, account_low, account_high, status, bucket,"
                    " score, engine_version, low_profile_version, high_profile_version,"
                    " low_preferences_version, high_preferences_version, evaluation_cycle)"
                    " VALUES (:id, :l, :h, 'active', 'explore', 10, 'mm-1', 1, 1, 1, 1, 2)"
                ),
                {"id": pair, "l": low, "h": high},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO matchmaking_assignments (id, pair_id, cupid_account_id, status,"
                    " pair_revision, engine_version, expires_at, evaluation_cycle) VALUES"
                    " (gen_random_uuid(), :p, :c, 'assigned', 1, 'mm-1',"
                    " now() + interval '1 day', 2)"
                ),
                {"p": pair, "c": cupid},
            )
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            row = conn.execute(
                sa.text("SELECT evaluation_cycle, recommendation_lock FROM matchmaking_pairs")
            ).one()
            assert tuple(row) == (2, None)  # existing pairs start unlocked
            assert (
                conn.execute(sa.text("SELECT count(*) FROM matchmaking_assignments")).scalar_one()
                == 1
            )
            for table in NEW_TABLES:
                assert conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
        with engine.begin() as conn, pytest.raises(sa.exc.IntegrityError):
            conn.execute(sa.text("UPDATE matchmaking_pairs SET recommendation_lock = 'bogus'"))
        command.downgrade(cfg, "0006")  # keeps the pair and its assignment
        with engine.connect() as conn:
            assert conn.execute(sa.text("SELECT count(*) FROM matchmaking_pairs")).scalar_one() == 1
            assert (
                conn.execute(sa.text("SELECT count(*) FROM matchmaking_assignments")).scalar_one()
                == 1
            )
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(sa.text("TRUNCATE accounts CASCADE"))
        engine.dispose()


def test_no_drift_between_models_and_migration() -> None:
    command.upgrade(_cfg(), "head")
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn:
            diffs = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    finally:
        engine.dispose()
    mine = [d for d in diffs if "spatial_ref_sys" not in repr(d)]  # PostGIS' own table
    assert mine == [], mine
