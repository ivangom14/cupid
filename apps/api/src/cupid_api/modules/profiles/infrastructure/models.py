"""SQLAlchemy models of the profiles module (mirror migration 0003_profiles).

`profiles` holds only what the user typed or chose: the birth date lives in `accounts` (single
source of truth) and the age is always computed. Catalog ids (interests, traits...) are validated
in the application; the CHECKs below cover only small, stable enumerations and limits.
"""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from cupid_api.core.db import Base

_TZ = sa.DateTime(timezone=True)
_NOW = sa.text("now()")

GENDERS_SQL = "'woman', 'man', 'nonbinary', 'another'"
STEPS_SQL = "'basics', 'photos', 'about', 'preferences', 'prompts', 'preview'"
DRAFT_MAX_BYTES = 32768


class Geography(UserDefinedType[Any]):
    """PostGIS `geography(Point, 4326)` (no extra dependency: written and read with raw SQL)."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        return "geography(Point,4326)"


class LocalityModel(Base):
    __tablename__ = "localities"

    id: Mapped[str] = mapped_column(sa.Text, primary_key=True)  # INE code (5 digits)
    name: Mapped[str] = mapped_column(sa.Text, nullable=False)
    province: Mapped[str] = mapped_column(sa.Text, nullable=False)
    province_code: Mapped[str] = mapped_column(sa.CHAR(2), nullable=False)
    country: Mapped[str] = mapped_column(sa.CHAR(2), nullable=False, server_default="ES")
    population: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    search_name: Mapped[str] = mapped_column(sa.Text, nullable=False)
    location: Mapped[Any] = mapped_column(Geography, nullable=False)  # approximate centre

    __table_args__ = (
        sa.CheckConstraint("id ~ '^[0-9]{5}$'", name="id_ine"),
        sa.Index(
            "ix_localities_search_name",
            "search_name",
            postgresql_ops={"search_name": "text_pattern_ops"},
        ),
        sa.Index("ix_localities_population", sa.text("population DESC")),
        sa.Index("ix_localities_location", "location", postgresql_using="gist"),
    )


class ProfileModel(Base):
    __tablename__ = "profiles"

    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    first_name: Mapped[str | None] = mapped_column(sa.Text)
    locality_id: Mapped[str | None] = mapped_column(
        sa.Text, sa.ForeignKey("localities.id", ondelete="RESTRICT")
    )
    gender: Mapped[str | None] = mapped_column(sa.Text)  # sensitive
    bio: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="")
    occupation: Mapped[str | None] = mapped_column(sa.Text)
    is_cupid: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.true())
    is_seeking: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.false())
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint("is_cupid OR is_seeking", name="role"),
        sa.CheckConstraint(
            "first_name IS NULL OR char_length(first_name) BETWEEN 1 AND 30", name="first_name"
        ),
        sa.CheckConstraint("char_length(bio) <= 300", name="bio"),
        sa.CheckConstraint(
            "occupation IS NULL OR char_length(occupation) BETWEEN 1 AND 50", name="occupation"
        ),
        sa.CheckConstraint(f"gender IS NULL OR gender IN ({GENDERS_SQL})", name="gender"),
        sa.CheckConstraint("version >= 1", name="version"),
        sa.Index("ix_profiles_locality_id", "locality_id"),
        # Phase 5: candidates are searched among those who look for a partner, by gender.
        sa.Index("ix_profiles_gender_seeking", "gender", postgresql_where=sa.text("is_seeking")),
    )


def _profile_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        sa.Uuid, sa.ForeignKey("profiles.account_id", ondelete="CASCADE"), primary_key=True
    )


class ProfileInterestModel(Base):
    __tablename__ = "profile_interests"

    account_id: Mapped[uuid.UUID] = _profile_fk()
    interest_id: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    position: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)

    __table_args__ = (
        sa.UniqueConstraint("account_id", "position"),
        sa.CheckConstraint("position BETWEEN 0 AND 9", name="position"),
        sa.Index("ix_profile_interests_interest_id", "interest_id"),
    )


class ProfileLifestyleModel(Base):
    __tablename__ = "profile_lifestyle"

    account_id: Mapped[uuid.UUID] = _profile_fk()
    lifestyle_id: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    position: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)

    __table_args__ = (
        sa.UniqueConstraint("account_id", "position"),
        sa.CheckConstraint("position BETWEEN 0 AND 5", name="position"),
        sa.Index("ix_profile_lifestyle_lifestyle_id", "lifestyle_id"),
    )


class ProfileTraitModel(Base):
    __tablename__ = "profile_traits"

    account_id: Mapped[uuid.UUID] = _profile_fk()
    trait_id: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    position: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)

    __table_args__ = (
        sa.UniqueConstraint("account_id", "position"),
        sa.CheckConstraint("position BETWEEN 0 AND 2", name="position"),
        sa.Index("ix_profile_traits_trait_id", "trait_id"),
    )


class ProfilePromptModel(Base):
    __tablename__ = "profile_prompts"

    account_id: Mapped[uuid.UUID] = _profile_fk()
    question_id: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    answer: Mapped[str] = mapped_column(sa.Text, nullable=False)
    position: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)

    __table_args__ = (
        sa.UniqueConstraint("account_id", "position"),
        sa.CheckConstraint("position BETWEEN 0 AND 2", name="position"),
        sa.CheckConstraint("char_length(answer) BETWEEN 1 AND 140", name="answer"),
    )


class SearchPreferencesModel(Base):
    """Private search limits (strict). An empty `genders` is NOT «anyone»: `any_gender` is."""

    __tablename__ = "search_preferences"

    account_id: Mapped[uuid.UUID] = _profile_fk()
    genders: Mapped[list[str]] = mapped_column(
        ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'::text[]")
    )
    any_gender: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.false())
    age_min: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    age_max: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    max_distance_km: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False)
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint("age_min >= 18 AND age_min <= age_max AND age_max <= 99", name="age"),
        sa.CheckConstraint("max_distance_km BETWEEN 1 AND 300", name="distance"),
        sa.CheckConstraint("NOT (any_gender AND cardinality(genders) > 0)", name="any_gender"),
        sa.CheckConstraint(
            f"genders <@ ARRAY[{GENDERS_SQL}]::text[]",
            name="genders",
        ),
        sa.CheckConstraint("version >= 1", name="version"),
        sa.Index("ix_search_preferences_genders", "genders", postgresql_using="gin"),
    )


class OnboardingDraftModel(Base):
    """Wizard values exactly as typed. Never queried by content, never published."""

    __tablename__ = "onboarding_drafts"

    account_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    step: Mapped[str] = mapped_column(sa.Text, nullable=False)
    values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    revision: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False, server_default=_NOW)

    __table_args__ = (
        sa.CheckConstraint(f"step IN ({STEPS_SQL})", name="step"),
        sa.CheckConstraint(f'pg_column_size("values") <= {DRAFT_MAX_BYTES}', name="values_size"),
        sa.CheckConstraint("revision >= 1", name="revision"),
    )
