"""Migrations 0010 and 0011: reversible, no drift, data kept, ledger insert-only, checks."""

from pathlib import Path
from typing import Any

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

REWARD_TABLES = {
    "reputation_rewards",
    "reputation_spotlight_runs",
    "reputation_spotlight_entries",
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


def test_0011_keeps_phase_10_data_queues_the_cupids_and_is_reversible() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0010")
    assert not (REWARD_TABLES & _tables())
    engine = sa.create_engine(URL)

    def run(statement: str) -> list[Any]:
        with engine.begin() as conn:
            result = conn.execute(sa.text(statement), {"a": _A})
            return list(result.all()) if result.returns_rows else []

    kept = (
        "SELECT (SELECT count(*) FROM cupid_reputation WHERE account_id = :a),"
        " (SELECT count(*) FROM reputation_badges WHERE account_id = :a),"
        " (SELECT string_agg(kind, ',' ORDER BY id) FROM reputation_ledger WHERE account_id = :a)"
    )
    try:
        run("DELETE FROM accounts WHERE id = :a")
        run("INSERT INTO accounts (id) VALUES (:a)")
        run(
            "INSERT INTO cupid_reputation (account_id, handle, level, policy_version,"
            " catalog_version) VALUES (:a, gen_random_uuid(), 3, 'rep-1', 'badges-1')"
        )
        run(
            "INSERT INTO reputation_badges (account_id, badge_id, granted_at, catalog_version,"
            " policy_version) VALUES (:a, 'good_eye', now(), 'badges-1', 'rep-1')"
        )
        run(
            "INSERT INTO reputation_ledger (account_id, kind, actor, policy_version, occurred_at)"
            " VALUES (:a, 'level_changed', 'system', 'rep-1', now())"
        )
        command.upgrade(cfg, "head")
        assert _tables() >= REWARD_TABLES
        assert tuple(run(kept)[0]) == (1, 1, "level_changed")
        assert len(run("SELECT 1 FROM reputation_dirty WHERE account_id = :a")) == 1
        opt_in = run("SELECT spotlight_opt_in FROM cupid_reputation WHERE account_id = :a")
        assert opt_in[0][0] is False
        # Phase 11 rows: downgrade removes exactly them.
        run(
            "INSERT INTO reputation_ledger (account_id, kind, actor, policy_version, occurred_at)"
            " VALUES (:a, 'reward_granted', 'system', 'rep-1', now())"
        )
        run("INSERT INTO reputation_cursors (source) VALUES ('spotlight')")
        command.downgrade(cfg, "0010")
        assert tuple(run(kept)[0]) == (1, 1, "level_changed")
        assert not run("SELECT 1 FROM reputation_cursors WHERE source = 'spotlight'")
        command.upgrade(cfg, "head")
    finally:
        command.upgrade(cfg, "head")
        run("DELETE FROM accounts WHERE id = :a")
        engine.dispose()


def test_reward_checks_hold() -> None:
    command.upgrade(_cfg(), "head")
    engine = sa.create_engine(URL)
    columns = (
        "INSERT INTO reputation_rewards (id, account_id, reward_id, unlocked_at, catalog_version,"
        " policy_version"
    )
    values = f" VALUES (gen_random_uuid(), '{_A}', 'x', now(), 'r', 'p'"
    try:
        with engine.connect() as conn:
            outer = conn.begin()
            conn.execute(sa.text("INSERT INTO accounts (id) VALUES (:a)"), {"a": _A})
            conn.execute(sa.text(f"{columns}){values})"))
            for statement in (
                f"{columns}){values})",  # one per (cupid, reward, occurrence)
                f"{columns}, occurrence, revoked_at){values}, 'a', now())",
                f"{columns}, occurrence, ends_at){values}, 'b', now())",
                f"{columns}, occurrence, revoked_at, revoke_reason){values}, 'c', now(), 'other')",
            ):
                nested = conn.begin_nested()
                with pytest.raises(sa.exc.DBAPIError):
                    conn.execute(sa.text(statement))
                nested.rollback()
            outer.rollback()
    finally:
        engine.dispose()
