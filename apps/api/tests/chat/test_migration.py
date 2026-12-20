"""Migration 0009: fills the conversations of ACTIVE matches, widens the evidence CHECK, and is
fully reversible without touching Phase 1-8 data."""

import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from cupid_api.core.config import Settings

API_ROOT = Path(__file__).resolve().parents[2]
URL = Settings().test_database_url.get_secret_value()

pytestmark = pytest.mark.db


def _cfg() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = URL
    return cfg


def _evidence_check(conn: sa.Connection) -> str:
    return str(
        conn.execute(
            sa.text(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint"
                " WHERE conname = 'ck_moderation_evidence_kind'"
            )
        ).scalar_one()
    )


def test_upgrade_backfills_active_matches_and_downgrade_is_clean() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0008")
    engine = sa.create_engine(URL)
    people = sorted(uuid.uuid4() for _ in range(4))
    active, ended = uuid.uuid4(), uuid.uuid4()
    try:
        with engine.begin() as conn:
            conn.execute(sa.text("TRUNCATE accounts CASCADE"))
            for who in people:
                conn.execute(sa.text("INSERT INTO accounts (id) VALUES (:a)"), {"a": who})
            for mid, (low, high), status in (
                (active, (people[0], people[1]), "active"),
                (ended, (people[2], people[3]), "ended"),
            ):
                conn.execute(
                    sa.text(
                        "INSERT INTO matches (id, account_low, account_high, status, rules_version,"
                        " end_reason, ended_at) VALUES (:i, :l, :h, :s, 'x',"
                        " CASE WHEN :s = 'ended' THEN 'safety' END,"
                        " CASE WHEN :s = 'ended' THEN now() END)"
                    ),
                    {"i": mid, "l": low, "h": high, "s": status},
                )
            assert "message_snapshot" not in _evidence_check(conn)
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            rows = conn.execute(sa.text("SELECT match_id, last_seq FROM chat_conversations")).all()
            assert [(r.match_id, r.last_seq) for r in rows] == [(active, 0)]
            assert "message_snapshot" in _evidence_check(conn)
            assert conn.execute(sa.text("SELECT count(*) FROM matches")).scalar_one() == 2
        command.downgrade(cfg, "0008")
        with engine.connect() as conn:
            names = set(sa.inspect(conn).get_table_names())
            assert not {"chat_conversations", "chat_messages"} & names
            assert "message_snapshot" not in _evidence_check(conn)
            assert conn.execute(sa.text("SELECT count(*) FROM matches")).scalar_one() == 2
            uniques = {u["name"] for u in sa.inspect(conn).get_unique_constraints("matches")}
            assert "uq_matches_id_members" not in uniques
    finally:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            conn.execute(sa.text("TRUNCATE accounts CASCADE"))
        engine.dispose()
