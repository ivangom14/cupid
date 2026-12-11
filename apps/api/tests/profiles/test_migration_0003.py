"""Migration 0003 (profiles): round trips, data preservation, no drift, catalog load."""

import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from cupid_api.core.config import Settings
from cupid_api.modules.profiles.domain.localities import normalize_search
from cupid_api.modules.profiles.infrastructure.localities_loader import (
    CSV_PATH,
    read_localities,
    sync_localities,
)

API_ROOT = Path(__file__).resolve().parents[2]
URL = Settings().test_database_url.get_secret_value()
PROFILE_TABLES = {
    "localities",
    "profiles",
    "profile_interests",
    "profile_lifestyle",
    "profile_traits",
    "profile_prompts",
    "search_preferences",
    "onboarding_drafts",
}

pytestmark = pytest.mark.db


def _cfg() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = URL
    return cfg


def _tables() -> set[str]:
    engine = sa.create_engine(URL)
    try:
        return set(sa.inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_round_trips_between_base_and_head() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    assert _tables() >= PROFILE_TABLES
    command.downgrade(cfg, "base")
    assert not (PROFILE_TABLES & _tables())
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0002")
    assert not (PROFILE_TABLES & _tables())
    assert "accounts" in _tables()
    command.upgrade(cfg, "0003")
    assert _tables() >= PROFILE_TABLES
    command.downgrade(cfg, "0002")
    command.upgrade(cfg, "head")


def test_upgrade_from_0002_keeps_accounts_sessions_and_consents() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0002")
    account = uuid.uuid4()
    engine = sa.create_engine(URL)
    try:
        with engine.begin() as conn:
            conn.execute(sa.text("TRUNCATE accounts CASCADE"))
            conn.execute(
                sa.text(
                    "INSERT INTO accounts (id, email, status, age_status, birth_date) "
                    "VALUES (:a, 'migracion@example.com', 'active', 'declared', '1990-05-17')"
                ),
                {"a": account},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_sessions (id, account_id, client_type, absolute_expires_at) "
                    "VALUES (gen_random_uuid(), :a, 'web', now() + interval '1 day')"
                ),
                {"a": account},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO consent_records (account_id, kind, version, status) "
                    "VALUES (:a, 'sensitive_profile_data', '2026-12-dev', 'accepted')"
                ),
                {"a": account},
            )
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            row = conn.execute(
                sa.text("SELECT email, birth_date FROM accounts WHERE id = :a"), {"a": account}
            ).one()
            assert row.email == "migracion@example.com"
            assert str(row.birth_date) == "1990-05-17"
            for table in ("auth_sessions", "consent_records"):
                count = conn.execute(
                    sa.text(f"SELECT count(*) FROM {table} WHERE account_id = :a"), {"a": account}
                ).scalar_one()
                assert count == 1, table
            assert conn.execute(sa.text("SELECT count(*) FROM profiles")).scalar_one() == 0
        # Downgrade drops profile data only; accounts survive.
        with engine.begin() as conn:
            conn.execute(sa.text("INSERT INTO profiles (account_id) VALUES (:a)"), {"a": account})
        command.downgrade(cfg, "0002")
        with engine.connect() as conn:
            assert conn.execute(sa.text("SELECT count(*) FROM accounts")).scalar_one() == 1
        command.upgrade(cfg, "head")
    finally:
        engine.dispose()


def test_no_drift_between_models_and_migrations() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    command.check(cfg)  # raises if autogenerate would emit operations


def test_catalog_is_loaded_idempotently() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    expected = list(read_localities())
    assert len(expected) > 8000
    engine = sa.create_engine(URL)
    try:
        with engine.begin() as conn:
            assert conn.execute(sa.text("SELECT count(*) FROM localities")).scalar_one() == len(
                expected
            )
            assert sync_localities(conn) == len(expected)  # second run: upsert, no duplicates
            assert conn.execute(sa.text("SELECT count(*) FROM localities")).scalar_one() == len(
                expected
            )
            conn.execute(
                sa.text("UPDATE localities SET name = 'X', population = 1 WHERE id = '28079'")
            )
            sync_localities(conn)
            madrid = conn.execute(
                sa.text(
                    "SELECT name, province, province_code, population, search_name, "
                    "ST_Y(location::geometry), ST_X(location::geometry) "
                    "FROM localities WHERE id = '28079'"
                )
            ).one()
        assert madrid[0] == "Madrid"
        assert madrid[1] == "Madrid" and madrid[2] == "28"
        assert madrid[3] > 3_000_000
        assert madrid[4] == "madrid"
        assert 40.3 < madrid[5] < 40.6 and -3.8 < madrid[6] < -3.5
    finally:
        engine.dispose()


def test_csv_is_consistent() -> None:
    rows = list(read_localities())
    ids = [r["id"] for r in rows]
    assert ids == sorted(ids)
    assert len(set(ids)) == len(ids)
    assert all(len(i) == 5 and i.isdigit() for i in ids)
    assert {r["province_code"] for r in rows} == {f"{n:02d}" for n in range(1, 53)}
    assert all(r["id"][:2] == r["province_code"] for r in rows)
    assert all(r["search_name"] == normalize_search(r["name"]) for r in rows)
    assert all(27.0 < r["lat"] < 44.5 and -19 < r["lon"] < 5 for r in rows)
    assert (CSV_PATH.parent / "README.md").read_text(encoding="utf-8").count(
        "Creative Commons Attribution 4.0"
    ) >= 1
