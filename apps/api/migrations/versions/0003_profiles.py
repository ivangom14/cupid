"""profiles: localities catalog, profiles, interests/lifestyle/traits, prompts, preferences, drafts

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10

Upgrade needs PostGIS (`CREATE EXTENSION` requires a superuser or a trusted-extension setup: in
Docker/CI the database user is the superuser; elsewhere create it once beforehand).
Downgrade drops every table created here, so ALL profile data is lost (profiles, interests,
lifestyle, traits, prompts, search preferences, onboarding drafts and the localities catalog).
Accounts, sessions and consents (0002) are untouched. The `postgis` extension is kept.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.types import UserDefinedType

from cupid_api.modules.profiles.infrastructure.localities_loader import sync_localities

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TZ = sa.DateTime(timezone=True)
NOW = sa.text("now()")
GENDERS = "'woman', 'man', 'nonbinary', 'another'"
STEPS = "'basics', 'photos', 'about', 'preferences', 'prompts', 'preview'"


class Geography(UserDefinedType):  # type: ignore[type-arg]
    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "geography(Point,4326)"


def _profile_fk() -> sa.Column[object]:
    return sa.Column(
        "account_id",
        sa.Uuid,
        sa.ForeignKey("profiles.account_id", ondelete="CASCADE"),
        primary_key=True,
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "localities",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("province", sa.Text, nullable=False),
        sa.Column("province_code", sa.CHAR(2), nullable=False),
        sa.Column("country", sa.CHAR(2), nullable=False, server_default="ES"),
        sa.Column("population", sa.Integer, nullable=False, server_default="0"),
        sa.Column("search_name", sa.Text, nullable=False),
        sa.Column("location", Geography(), nullable=False),
        sa.CheckConstraint("id ~ '^[0-9]{5}$'", name="id_ine"),
    )
    op.create_index(
        "ix_localities_search_name",
        "localities",
        ["search_name"],
        postgresql_ops={"search_name": "text_pattern_ops"},
    )
    op.create_index("ix_localities_population", "localities", [sa.text("population DESC")])
    op.create_index("ix_localities_location", "localities", ["location"], postgresql_using="gist")

    op.create_table(
        "profiles",
        sa.Column(
            "account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("first_name", sa.Text),
        sa.Column("locality_id", sa.Text, sa.ForeignKey("localities.id", ondelete="RESTRICT")),
        sa.Column("gender", sa.Text),
        sa.Column("bio", sa.Text, nullable=False, server_default=""),
        sa.Column("occupation", sa.Text),
        sa.Column("is_cupid", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("is_seeking", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("created_at", TZ, nullable=False, server_default=NOW),
        sa.Column("updated_at", TZ, nullable=False, server_default=NOW),
        sa.CheckConstraint("is_cupid OR is_seeking", name="role"),
        sa.CheckConstraint(
            "first_name IS NULL OR char_length(first_name) BETWEEN 1 AND 30", name="first_name"
        ),
        sa.CheckConstraint("char_length(bio) <= 300", name="bio"),
        sa.CheckConstraint(
            "occupation IS NULL OR char_length(occupation) BETWEEN 1 AND 50", name="occupation"
        ),
        sa.CheckConstraint(f"gender IS NULL OR gender IN ({GENDERS})", name="gender"),
        sa.CheckConstraint("version >= 1", name="version"),
    )
    op.create_index("ix_profiles_locality_id", "profiles", ["locality_id"])
    op.create_index(
        "ix_profiles_gender_seeking",
        "profiles",
        ["gender"],
        postgresql_where=sa.text("is_seeking"),
    )

    for table, column, last in (
        ("profile_interests", "interest_id", 9),
        ("profile_lifestyle", "lifestyle_id", 5),
        ("profile_traits", "trait_id", 2),
    ):
        op.create_table(
            table,
            _profile_fk(),
            sa.Column(column, sa.Text, primary_key=True),
            sa.Column("position", sa.SmallInteger, nullable=False),
            sa.UniqueConstraint("account_id", "position"),
            sa.CheckConstraint(f"position BETWEEN 0 AND {last}", name="position"),
        )
        op.create_index(f"ix_{table}_{column}", table, [column])

    op.create_table(
        "profile_prompts",
        _profile_fk(),
        sa.Column("question_id", sa.Text, primary_key=True),
        sa.Column("answer", sa.Text, nullable=False),
        sa.Column("position", sa.SmallInteger, nullable=False),
        sa.UniqueConstraint("account_id", "position"),
        sa.CheckConstraint("position BETWEEN 0 AND 2", name="position"),
        sa.CheckConstraint("char_length(answer) BETWEEN 1 AND 140", name="answer"),
    )

    op.create_table(
        "search_preferences",
        _profile_fk(),
        sa.Column(
            "genders", ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'::text[]")
        ),
        sa.Column("any_gender", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("age_min", sa.SmallInteger, nullable=False),
        sa.Column("age_max", sa.SmallInteger, nullable=False),
        sa.Column("max_distance_km", sa.SmallInteger, nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("updated_at", TZ, nullable=False, server_default=NOW),
        sa.CheckConstraint("age_min >= 18 AND age_min <= age_max AND age_max <= 99", name="age"),
        sa.CheckConstraint("max_distance_km BETWEEN 1 AND 300", name="distance"),
        sa.CheckConstraint("NOT (any_gender AND cardinality(genders) > 0)", name="any_gender"),
        sa.CheckConstraint(f"genders <@ ARRAY[{GENDERS}]::text[]", name="genders"),
        sa.CheckConstraint("version >= 1", name="version"),
    )
    op.create_index(
        "ix_search_preferences_genders", "search_preferences", ["genders"], postgresql_using="gin"
    )

    op.create_table(
        "onboarding_drafts",
        sa.Column(
            "account_id",
            sa.Uuid,
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("step", sa.Text, nullable=False),
        sa.Column("values", JSONB, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False, server_default="1"),
        sa.Column("updated_at", TZ, nullable=False, server_default=NOW),
        sa.CheckConstraint(f"step IN ({STEPS})", name="step"),
        sa.CheckConstraint('pg_column_size("values") <= 32768', name="values_size"),
        sa.CheckConstraint("revision >= 1", name="revision"),
    )

    sync_localities(op.get_bind())


def downgrade() -> None:
    # Everything created in upgrade() goes away (see module docstring); PostGIS stays installed.
    op.drop_table("onboarding_drafts")
    op.drop_table("search_preferences")
    op.drop_table("profile_prompts")
    op.drop_table("profile_traits")
    op.drop_table("profile_lifestyle")
    op.drop_table("profile_interests")
    op.drop_table("profiles")
    op.drop_table("localities")
