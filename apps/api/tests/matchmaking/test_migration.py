"""Migration 0005: reversible, keeps every earlier table's data, no drift with the models."""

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
from cupid_api.modules.matchmaking.infrastructure import models as _models  # noqa: F401

API_ROOT = Path(__file__).resolve().parents[2]
URL = Settings().test_database_url.get_secret_value()
NEW_TABLES = {
    "matchmaking_candidates",
    "matchmaking_pairs",
    "matchmaking_assignments",
    "matchmaking_exposure",
    "dev_synthetic_accounts",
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


def test_base_head_base_head() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    assert _tables() >= NEW_TABLES
    command.downgrade(cfg, "base")
    assert not (NEW_TABLES & _tables())
    command.upgrade(cfg, "head")
    assert _tables() >= NEW_TABLES


def test_upgrade_from_0004_keeps_accounts_profiles_photos_and_preferences() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0004")
    assert not (NEW_TABLES & _tables())
    account = uuid.uuid4()
    engine = sa.create_engine(URL)
    try:
        with engine.begin() as conn:
            conn.execute(sa.text("TRUNCATE accounts CASCADE"))
            conn.execute(
                sa.text(
                    "INSERT INTO accounts (id, email, age_status, birth_date)"
                    " VALUES (:a, 'ana@example.com', 'declared', '1992-03-10')"
                ),
                {"a": account},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO profiles (account_id, first_name, locality_id, gender, is_seeking)"
                    " VALUES (:a, 'Ana', '28079', 'woman', true)"
                ),
                {"a": account},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO search_preferences (account_id, genders, age_min, age_max,"
                    " max_distance_km) VALUES (:a, ARRAY['man'], 25, 40, 50)"
                ),
                {"a": account},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO profile_photos (id, account_id, client_upload_id, status, position,"
                    " storage_key, width, height, byte_size, ready_at) VALUES (gen_random_uuid(),"
                    " :a, gen_random_uuid(), 'ready', 0, :k, 1, 1, 1, now())"
                ),
                {"a": account, "k": "a" * 32},
            )
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            counts = {
                t: conn.execute(sa.text(f"SELECT count(*) FROM {t}")).scalar_one()
                for t in ("accounts", "profiles", "search_preferences", "profile_photos")
            }
            assert counts == dict.fromkeys(counts, 1)
            for table in NEW_TABLES:
                assert conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
        command.downgrade(cfg, "0004")  # drops ONLY the new tables
        with engine.connect() as conn:
            assert conn.execute(sa.text("SELECT count(*) FROM profile_photos")).scalar_one() == 1
            assert conn.execute(sa.text("SELECT count(*) FROM accounts")).scalar_one() == 1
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
    mine = [d for d in diffs if "matchmaking" in repr(d) or "dev_synthetic" in repr(d)]
    assert mine == []


def test_constraints_are_enforced_by_the_database() -> None:
    command.upgrade(_cfg(), "head")
    engine = sa.create_engine(URL)
    try:
        with engine.connect() as conn, conn.begin() as outer:
            a, b = sorted([uuid.uuid4(), uuid.uuid4()])
            for who in (a, b):
                conn.execute(sa.text("INSERT INTO accounts (id) VALUES (:a)"), {"a": who})

            def pair(low: uuid.UUID, high: uuid.UUID, **extra: Any) -> None:
                values: dict[str, Any] = {
                    "id": uuid.uuid4(),
                    "l": low,
                    "h": high,
                    "bucket": "explore",
                    "score": 10,
                    "status": "active",
                    "reason": None,
                    **extra,
                }
                conn.execute(
                    sa.text(
                        "INSERT INTO matchmaking_pairs (id, account_low, account_high, status,"
                        " invalid_reason, bucket, score, engine_version, low_profile_version,"
                        " high_profile_version, low_preferences_version, high_preferences_version)"
                        " VALUES (:id, :l, :h, :status, :reason, :bucket, :score, 'mm-1', 1, 1, 1, 1)"
                    ),
                    values,
                )

            bad: list[tuple[uuid.UUID, uuid.UUID, dict[str, Any]]] = [
                (b, a, {}),  # non-canonical order
                (a, a, {}),  # self pair
                (a, b, {"score": 1001}),
                (a, b, {"bucket": "random"}),
                (a, b, {"status": "invalidated"}),  # invalidated needs a reason
            ]
            for low, high, extra in bad:
                with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():
                    pair(low, high, **extra)
            pair(a, b)
            with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():  # UNIQUE (low, high)
                pair(a, b)
            outer.rollback()
    finally:
        engine.dispose()
