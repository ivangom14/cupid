"""simplified profile: flat interests catalog; lifestyle, traits and prompts removed

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-27

Contract S1 §1. Data is mapped in SQL (safe on an empty database; unknown ids are dropped):

- old interest ids -> the flat `interests-2` ids (by their old category), deduplicated keeping the
  first order, truncated to 5 and renumbered 0..4;
- the matchmaking index takes the migrated interests of each profile;
- onboarding drafts lose `lifestyle`/`traits`/`prompts`, their interests are mapped and the step
  `prompts` becomes `preview`;
- evaluation cycle baselines keep only mapped interest tags and lose `prompts`;
- OPEN profile moderation notices of `answer:*` fields are deleted (evidence and audit rows are
  historical and are NOT touched).

DATA LOSS: `profile_prompts`, `profile_lifestyle`, `profile_traits`, the index columns
`lifestyle`/`traits` and the original interest ids are gone for good. `downgrade` only recreates
the empty structures (interest rows keep the new ids).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# new id -> old ids (frozen here: a migration never imports the application's catalog). Every new
# id also maps to itself, so re-running after a downgrade keeps the data.
_MAPPING: dict[str, str] = {
    "sport": "sport running cycling swimming padel football yoga skating climbing gym surfing",
    "music": "music live_music guitar dance flamenco singing festivals",
    "travel": "travel getaways beach languages",
    "food": "food market_cooking specialty_coffee wine baking tapas",
    "film_series": "film_series indie_film series documentaries classic_film",
    "art_culture": "art_culture museums theatre podcasts history city_walks "
    "photography illustration ceramics painting design",
    "nature": "nature hiking mountains gardening camping beach_walks birdwatching",
    "technology": "technology video_games programming science gadgets",
    "reading": "reading books poetry comics book_clubs",
    "plans": "plans board_games volunteering karaoke friends_plans",
}

_OLD_STEPS = "'basics', 'photos', 'about', 'preferences', 'prompts', 'preview'"
_NEW_STEPS = "'basics', 'photos', 'about', 'preferences', 'preview'"


def _create_map() -> None:
    op.execute("CREATE TEMPORARY TABLE _interest_map (old_id text PRIMARY KEY, new_id text)")
    values = ", ".join(
        f"('{old}', '{new}')" for new, olds in _MAPPING.items() for old in olds.split()
    )
    op.execute(f"INSERT INTO _interest_map (old_id, new_id) VALUES {values}")  # noqa: S608


def _map_profile_interests() -> None:
    op.drop_constraint(op.f("ck_profile_interests_position"), "profile_interests", type_="check")
    op.execute(
        "CREATE TEMPORARY TABLE _new_interests AS "
        "SELECT account_id, new_id, "
        "row_number() OVER (PARTITION BY account_id ORDER BY first_position) - 1 AS position "
        "FROM (SELECT p.account_id, m.new_id, min(p.position) AS first_position "
        "      FROM profile_interests p JOIN _interest_map m ON m.old_id = p.interest_id "
        "      GROUP BY p.account_id, m.new_id) AS mapped"
    )
    op.execute("DELETE FROM profile_interests")
    op.execute(
        "INSERT INTO profile_interests (account_id, interest_id, position) "
        "SELECT account_id, new_id, position FROM _new_interests WHERE position < 5"
    )
    op.execute("DROP TABLE _new_interests")
    op.create_check_constraint(
        op.f("ck_profile_interests_position"), "profile_interests", "position BETWEEN 0 AND 4"
    )


def _map_drafts() -> None:
    op.drop_constraint(op.f("ck_onboarding_drafts_step"), "onboarding_drafts", type_="check")
    op.execute("UPDATE onboarding_drafts SET step = 'preview' WHERE step = 'prompts'")
    op.execute(
        "UPDATE onboarding_drafts SET \"values\" = \"values\" - 'lifestyle' - 'traits' "
        "- 'prompts' WHERE jsonb_typeof(\"values\") = 'object'"
    )
    op.execute(
        'UPDATE onboarding_drafts SET "values" = jsonb_set("values", \'{interests}\', COALESCE(('
        "  SELECT jsonb_agg(x.new_id ORDER BY x.first_position) FROM ("
        "    SELECT m.new_id, min(e.position) AS first_position "
        "    FROM jsonb_array_elements_text(\"values\" -> 'interests') "
        "      WITH ORDINALITY AS e(old_id, position) "
        "    JOIN _interest_map m ON m.old_id = e.old_id "
        "    GROUP BY m.new_id ORDER BY first_position LIMIT 5"
        "  ) AS x), '[]'::jsonb)) "
        "WHERE jsonb_typeof(\"values\" -> 'interests') = 'array'"
    )
    op.create_check_constraint(
        op.f("ck_onboarding_drafts_step"), "onboarding_drafts", f"step IN ({_NEW_STEPS})"
    )


def _map_baselines() -> None:
    for column in ("baseline_low", "baseline_high"):
        op.execute(
            f"UPDATE evaluation_pair_cycles SET {column} = jsonb_set("  # noqa: S608
            f"{column} - 'prompts', '{{tags}}', COALESCE(("
            "  SELECT jsonb_agg(DISTINCT m.new_id ORDER BY m.new_id) "
            "  FROM jsonb_array_elements_text("
            f"    CASE WHEN jsonb_typeof({column} -> 'tags') = 'array' "
            f"         THEN {column} -> 'tags' ELSE '[]'::jsonb END) AS t(old_id) "
            "  JOIN _interest_map m ON m.old_id = t.old_id), '[]'::jsonb)) "
            f"WHERE jsonb_typeof({column}) = 'object'"
        )


def upgrade() -> None:
    _create_map()
    _map_profile_interests()
    # Same arrays the engine writes: the migrated interests of the profile, sorted.
    op.execute(
        "UPDATE matchmaking_candidates c SET interests = ARRAY("
        "SELECT p.interest_id FROM profile_interests p WHERE p.account_id = c.account_id "
        "ORDER BY p.interest_id)"
    )
    _map_drafts()
    _map_baselines()
    op.execute(
        "DELETE FROM profile_moderation_notices "
        "WHERE cleared_at IS NULL AND starts_with(field, 'answer:')"
    )
    op.execute("DROP TABLE _interest_map")

    op.drop_table("profile_prompts")
    op.drop_table("profile_traits")
    op.drop_table("profile_lifestyle")
    op.drop_column("matchmaking_candidates", "traits")
    op.drop_column("matchmaking_candidates", "lifestyle")


def _account_fk() -> sa.Column[object]:
    return sa.Column(
        "account_id",
        sa.Uuid,
        sa.ForeignKey("profiles.account_id", ondelete="CASCADE"),
        primary_key=True,
    )


def downgrade() -> None:
    empty = sa.text("'{}'::text[]")
    for name in ("lifestyle", "traits"):
        op.add_column(
            "matchmaking_candidates",
            sa.Column(name, ARRAY(sa.Text), nullable=False, server_default=empty),
        )
    for table, column, last in (
        ("profile_lifestyle", "lifestyle_id", 5),
        ("profile_traits", "trait_id", 2),
    ):
        op.create_table(
            table,
            _account_fk(),
            sa.Column(column, sa.Text, primary_key=True),
            sa.Column("position", sa.SmallInteger, nullable=False),
            sa.UniqueConstraint("account_id", "position"),
            sa.CheckConstraint(f"position BETWEEN 0 AND {last}", name="position"),
        )
        op.create_index(f"ix_{table}_{column}", table, [column])
    op.create_table(
        "profile_prompts",
        _account_fk(),
        sa.Column("question_id", sa.Text, primary_key=True),
        sa.Column("answer", sa.Text, nullable=False),
        sa.Column("position", sa.SmallInteger, nullable=False),
        sa.UniqueConstraint("account_id", "position"),
        sa.CheckConstraint("position BETWEEN 0 AND 2", name="position"),
        sa.CheckConstraint("char_length(answer) BETWEEN 1 AND 140", name="answer"),
    )
    op.drop_constraint(op.f("ck_onboarding_drafts_step"), "onboarding_drafts", type_="check")
    op.create_check_constraint(
        op.f("ck_onboarding_drafts_step"), "onboarding_drafts", f"step IN ({_OLD_STEPS})"
    )
    op.drop_constraint(op.f("ck_profile_interests_position"), "profile_interests", type_="check")
    op.create_check_constraint(
        op.f("ck_profile_interests_position"), "profile_interests", "position BETWEEN 0 AND 9"
    )
