"""Migration 0014 (simplified profile): legacy data seeded at 0013 is mapped by the upgrade."""

import json
import uuid
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from cupid_api.core.config import Settings

API_ROOT = Path(__file__).resolve().parents[1]
URL = Settings().test_database_url.get_secret_value()
A, B = uuid.UUID(int=1), uuid.UUID(int=2)

pytestmark = pytest.mark.db


def _cfg() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = URL
    return cfg


def _seed(conn: sa.Connection) -> uuid.UUID:
    def run(sql: str, **params: Any) -> None:
        conn.execute(sa.text(sql), params)

    run("TRUNCATE accounts CASCADE")
    for account in (A, B):
        run(
            "INSERT INTO accounts (id, email, status, age_status, birth_date) "
            "VALUES (:a, :e, 'active', 'declared', '1990-05-17')",
            a=account,
            e=f"{account.int}@example.com",
        )
        run("INSERT INTO profiles (account_id, first_name) VALUES (:a, 'Ana')", a=account)
    # A: duplicates after mapping, a discarded id, an unknown id and more than 5 results.
    legacy = [
        "dogs", "padel", "running", "indie_film", "birdwatching",
        "martian", "poetry", "wine", "design", "guitar",
    ]  # fmt: skip
    for position, interest in enumerate(legacy):
        run("INSERT INTO profile_interests VALUES (:a, :i, :p)", a=A, i=interest, p=position)
    run("INSERT INTO profile_interests VALUES (:a, 'cats', 0)", a=B)  # only discarded ids
    run("INSERT INTO profile_lifestyle VALUES (:a, 'early_bird', 0)", a=A)
    run("INSERT INTO profile_traits VALUES (:a, 'calm', 0)", a=A)
    run("INSERT INTO profile_prompts VALUES (:a, 'sunday', 'Paseo', 0)", a=A)
    run(
        "INSERT INTO matchmaking_candidates (account_id, gender, birth_date, any_gender,"
        " age_min, age_max, max_distance_km, locality_id, location, interests, lifestyle,"
        " profile_version, preferences_version) SELECT :a, 'woman', '1990-05-17', true, 18, 99,"
        " 50, id, location, ARRAY['padel','running'], ARRAY['early_bird'], 1, 1"
        " FROM localities WHERE id = '28079'",
        a=A,
    )
    values = {
        "bio": "hola",
        "interests": ["padel", "running", "dogs", "martian", "books"],
        "lifestyle": ["early_bird"],
        "traits": ["calm"],
        "prompts": [{"questionId": "sunday", "answer": "x"}],
    }
    run(
        'INSERT INTO onboarding_drafts (account_id, step, "values") '
        "VALUES (:a, 'prompts', CAST(:v AS jsonb))",
        a=A,
        v=json.dumps(values),
    )
    run(
        'INSERT INTO onboarding_drafts (account_id, step, "values") '
        "VALUES (:a, 'basics', '{}'::jsonb)",
        a=B,
    )
    pair = uuid.uuid4()
    run(
        "INSERT INTO matchmaking_pairs (id, account_low, account_high, bucket, score,"
        " engine_version, low_profile_version, high_profile_version, low_preferences_version,"
        " high_preferences_version) VALUES (:id, :a, :b, 'affinity', 0, 'mm-1', 1, 1, 1, 1)",
        id=pair,
        a=A,
        b=B,
    )
    baseline = {
        "photos": ["p1"],
        "bio": ["abc"],
        "tags": ["padel", "running", "calm", "early_bird", "books"],
        "prompts": ["deadbeef"],
        "locality": "28079",
    }
    run(
        "INSERT INTO evaluation_pair_cycles (pair_id, cycle, policy_version,"
        " cycle_policy_version, baseline_low) VALUES (:p, 1, 'sup-1', 'cyc-1',"
        " CAST(:b AS jsonb))",
        p=pair,
        b=json.dumps(baseline),
    )
    for field, cleared in (("answer:sunday", False), ("answer:date", True), ("bio", False)):
        run(
            "INSERT INTO profile_moderation_notices (id, account_id, field, cleared_at) "
            "VALUES (:i, :a, :f, CASE WHEN :c THEN now() END)",
            i=uuid.uuid4(),
            a=A,
            f=field,
            c=cleared,
        )
    return pair


def test_upgrade_maps_legacy_data_and_downgrade_recreates_empty_structures() -> None:
    cfg = _cfg()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0013")
    engine = sa.create_engine(URL)
    try:
        with engine.begin() as conn:
            _seed(conn)
        command.upgrade(cfg, "0014")
        with engine.connect() as conn:

            def rows(sql: str) -> list[tuple[Any, ...]]:
                return [tuple(r) for r in conn.execute(sa.text(sql)).all()]

            assert rows(
                "SELECT account_id, interest_id, position FROM profile_interests "
                "ORDER BY account_id, position"
            ) == [
                (A, "sport", 0),
                (A, "film_series", 1),
                (A, "nature", 2),
                (A, "reading", 3),
                (A, "food", 4),  # art_culture and music are past the limit of 5
            ]
            assert rows("SELECT interests FROM matchmaking_candidates") == [
                (["film_series", "food", "nature", "reading", "sport"],)
            ]
            assert rows(
                'SELECT account_id, step, "values" FROM onboarding_drafts ORDER BY account_id'
            ) == [
                (A, "preview", {"bio": "hola", "interests": ["sport", "reading"]}),
                (B, "basics", {}),
            ]
            assert rows("SELECT baseline_low, baseline_high FROM evaluation_pair_cycles") == [
                (
                    {
                        "photos": ["p1"],
                        "bio": ["abc"],
                        "tags": ["reading", "sport"],
                        "locality": "28079",
                    },
                    None,
                )
            ]
            assert rows("SELECT field FROM profile_moderation_notices ORDER BY field") == [
                ("answer:date",),
                ("bio",),
            ]
            tables = set(sa.inspect(conn).get_table_names())
            assert not tables & {"profile_prompts", "profile_lifestyle", "profile_traits"}
            columns = {c["name"] for c in sa.inspect(conn).get_columns("matchmaking_candidates")}
            assert not columns & {"lifestyle", "traits"}
        command.downgrade(cfg, "0013")
        with engine.connect() as conn:
            tables = set(sa.inspect(conn).get_table_names())
            assert {"profile_prompts", "profile_lifestyle", "profile_traits"} <= tables
            assert conn.execute(sa.text("SELECT count(*) FROM profile_prompts")).scalar_one() == 0
        command.upgrade(cfg, "head")
        with engine.connect() as conn:  # the mapping is idempotent for already-new ids
            count = conn.execute(sa.text("SELECT count(*) FROM profile_interests")).scalar_one()
            assert count == 5
        with engine.begin() as conn:
            conn.execute(sa.text("TRUNCATE accounts CASCADE"))
    finally:
        engine.dispose()
