"""Migration 0010: reversible, no drift, ledger insert-only, checks."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

from cupid_api.core.config import Settings
from cupid_api.core.db import Base
from cupid_api.main import app as _app  # noqa: F401  (registers every model)

API_ROOT = Path(__file__).resolve().parents[3]
URL = Settings().test_database_url.get_secret_value()
NEW_TABLES = {
    "cupid_reputation",
    "reputation_badges",
    "reputation_feedback",
    "reputation_anomalies",
    "reputation_dirty",
    "reputation_cursors",
    "reputation_snapshots",
    "reputation_ledger",
    "reputation_ranking_runs",
    "reputation_ranking_entries",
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


def test_head_0009_head_is_reversible() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    assert _tables() >= NEW_TABLES
    command.downgrade(cfg, "0009")
    assert not (NEW_TABLES & _tables())
    command.upgrade(cfg, "head")
    assert _tables() >= NEW_TABLES


def test_no_drift_between_models_and_migration() -> None:
    command.upgrade(_cfg(), "head")
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn:
            diffs = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    finally:
        engine.dispose()
    mine = [d for d in diffs if "spatial_ref_sys" not in repr(d)]
    assert mine == [], mine


def test_the_ledger_is_insert_only_and_checks_hold() -> None:
    command.upgrade(_cfg(), "head")
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn:
            outer = conn.begin()
            conn.execute(sa.text("INSERT INTO accounts (id) VALUES (:a)"), {"a": _A})
            conn.execute(
                sa.text(
                    "INSERT INTO reputation_ledger (account_id, kind, actor, policy_version,"
                    " occurred_at) VALUES (:a, 'frozen', 'system', 'rep-1', now())"
                ),
                {"a": _A},
            )
            for statement in (
                "UPDATE reputation_ledger SET actor = 'x'",
                "INSERT INTO reputation_ledger (account_id, kind, actor, policy_version,"
                f" occurred_at) VALUES ('{_A}', 'bogus', 'system', 'r', now())",
                "INSERT INTO reputation_badges (account_id, badge_id, granted_at,"
                f" catalog_version, policy_version, revoked_at) VALUES ('{_A}', 'x', now(), 'b',"
                " 'r', now())",
                "INSERT INTO cupid_reputation (account_id, handle, level, policy_version,"
                f" catalog_version) VALUES ('{_A}', gen_random_uuid(), 7, 'r', 'b')",
            ):
                nested = conn.begin_nested()
                with pytest.raises(sa.exc.DBAPIError):
                    conn.execute(sa.text(statement))
                nested.rollback()
            outer.rollback()
    finally:
        engine.dispose()


_A = "11111111-1111-1111-1111-111111111111"
