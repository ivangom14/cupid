"""Migration 0006: reversible, keeps pairs and assignments (cycle 1), no drift, constraints."""

import uuid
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
from cupid_api.modules.evaluations.infrastructure import models as _models  # noqa: F401
from cupid_api.modules.matchmaking.infrastructure import models as _mm_models  # noqa: F401

API_ROOT = Path(__file__).resolve().parents[2]
URL = Settings().test_database_url.get_secret_value()
NEW_TABLES = {
    "evaluations",
    "evaluation_pair_cycles",
    "evaluation_cupid_daily",
    "evaluation_policies",
    "evaluation_signals",
    "evaluation_audit",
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


def test_head_0005_head_is_reversible() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    assert _tables() >= NEW_TABLES
    command.downgrade(cfg, "0005")
    assert not (NEW_TABLES & _tables())
    command.upgrade(cfg, "head")
    assert _tables() >= NEW_TABLES


def _insert_pair(conn: sa.Connection, low: uuid.UUID, high: uuid.UUID) -> uuid.UUID:
    pair = uuid.uuid4()
    conn.execute(
        sa.text(
            "INSERT INTO matchmaking_pairs (id, account_low, account_high, status, bucket, score,"
            " engine_version, low_profile_version, high_profile_version, low_preferences_version,"
            " high_preferences_version) VALUES (:id, :l, :h, 'active', 'explore', 10, 'mm-1',"
            " 1, 1, 1, 1)"
        ),
        {"id": pair, "l": low, "h": high},
    )
    return pair


def test_upgrade_from_0005_puts_existing_pairs_and_assignments_in_cycle_1() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0005")
    low, high = sorted([uuid.uuid4(), uuid.uuid4()])
    cupid = uuid.uuid4()
    engine = sa.create_engine(URL)
    try:
        with engine.begin() as conn:
            conn.execute(sa.text("TRUNCATE accounts CASCADE"))
            for who in (low, high, cupid):
                conn.execute(sa.text("INSERT INTO accounts (id) VALUES (:a)"), {"a": who})
            pair = _insert_pair(conn, low, high)
            conn.execute(
                sa.text(
                    "INSERT INTO matchmaking_assignments (id, pair_id, cupid_account_id, status,"
                    " pair_revision, engine_version, expires_at) VALUES (gen_random_uuid(), :p,"
                    " :c, 'assigned', 1, 'mm-1', now() + interval '1 day')"
                ),
                {"p": pair, "c": cupid},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO matchmaking_exposure (account_id, period_start, assigned, viewed)"
                    " VALUES (:a, current_date, 3, 2)"
                ),
                {"a": low},
            )
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            row = conn.execute(
                sa.text(
                    "SELECT evaluation_cycle, evaluation_open, evaluation_priority"
                    " FROM matchmaking_pairs"
                )
            ).one()
            assert tuple(row) == (1, True, 0)
            assert (
                conn.execute(
                    sa.text("SELECT evaluation_cycle FROM matchmaking_assignments")
                ).scalar_one()
                == 1
            )
            exposure = conn.execute(
                sa.text("SELECT assigned, viewed, evaluated FROM matchmaking_exposure")
            ).one()
            assert tuple(exposure) == (3, 2, 0)
            for table in NEW_TABLES:
                assert conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
        command.downgrade(cfg, "0005")  # keeps the pair and its (cycle 1) assignment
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
    assert mine == []


def _vote(conn: sa.Connection, **extra: Any) -> None:
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "op": uuid.uuid4(),
        "cycle": 1,
        "decision": "fit",
        "status": "valid",
        "reason": None,
        "inv_at": None,
        "invalidated_by": None,
        "assignment": None,
        **extra,
    }
    conn.execute(
        sa.text(
            "INSERT INTO evaluations (id, cupid_account_id, operation_id, cycle, decision,"
            " created_at, policy_version, cycle_policy_version,"
            " engine_version, status, invalid_reason, invalidated_at, invalidated_by,"
            " pair_id, member_low, member_high, assignment_id)"
            " VALUES (:id, :cupid, :op, :cycle, :decision, now(), 'sup-1', 'cyc-1', 'mm-1',"
            " :status, :reason, :inv_at, :invalidated_by, :pair, :low, :high, :assignment)"
        ),
        values,
    )


def test_constraints_are_enforced_by_the_database() -> None:
    command.upgrade(_cfg(), "head")
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn, conn.begin() as outer:
            low, high, cupid = (uuid.uuid4() for _ in range(3))
            low, high = sorted([low, high])
            for who in (low, high, cupid):
                conn.execute(sa.text("INSERT INTO accounts (id) VALUES (:a)"), {"a": who})
            pair = _insert_pair(conn, low, high)
            assignment = uuid.uuid4()
            conn.execute(
                sa.text(
                    "INSERT INTO matchmaking_assignments (id, pair_id, cupid_account_id, status,"
                    " pair_revision, engine_version, expires_at) VALUES (:i, :p, :c, 'assigned',"
                    " 1, 'mm-1', now() + interval '1 hour')"
                ),
                {"i": assignment, "p": pair, "c": cupid},
            )
            base: dict[str, Any] = {
                "cupid": cupid,
                "pair": pair,
                "low": low,
                "high": high,
                "assignment": assignment,
            }
            bad: list[dict[str, Any]] = [
                {"decision": "maybe"},
                {"cycle": 0},
                {"status": "invalidated"},  # needs a reason and a date
                {"reason": "fraud_confirmed"},  # a valid vote has no reason
                {"cupid": low},  # no self-evaluation, even by direct SQL
                {"cupid": high},
                {"cupid": None},  # anonymous votes must be invalidated
                {"assignment": None},  # a vote on a pair always names its assignment
            ]
            for extra in bad:
                with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():
                    _vote(conn, **{**base, **extra})
            op = uuid.uuid4()
            _vote(conn, **base, op=op)
            with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():  # same operation
                _vote(conn, **base, op=op)
            with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():  # one vote per cycle
                _vote(conn, **base)
            outer.rollback()
    finally:
        engine.dispose()
