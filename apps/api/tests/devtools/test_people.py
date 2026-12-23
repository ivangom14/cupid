"""Test people for the owner's accounts (`devtools.people`) on real PostgreSQL."""

import uuid
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.devtools import people
from cupid_api.devtools.matchmaking.common import (
    GuardError,
    Person,
    PhotoFactory,
    hash_password,
    insert_people,
    utcnow,
)
from tests.identity.conftest import make_settings

PASSWORD = "synthetic-test-pass-42"


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
async def sm(settings: Settings) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_engine(settings)
    yield create_sessionmaker(engine)
    await engine.dispose()


async def scalar(sm: async_sessionmaker[AsyncSession], sql: str, **params: object) -> int:
    async with sm() as session:
        value = await session.scalar(sa.text(sql), params)
        await session.rollback()
    return int(value or 0)


async def owner_account(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path, email: str
) -> uuid.UUID:
    """A complete, UNMARKED account: what the owner creates in the app."""
    person = Person(
        uuid.uuid4(), email, "Prueba", date(1992, 5, 1), "28079", cupid=True, seeking=True,
        gender="man", genders=("woman",), age_min=25, age_max=45, km=50,
        interests=("running", "books", "hiking"), bio="Cuenta de prueba.", photos=3,
        sensitive_consent=True, preferences=True, identity="hugo",
    )  # fmt: skip
    async with sm() as session:
        await insert_people(
            session, [person], dataset="owner", seed=1,
            password_hash=await hash_password(settings, PASSWORD), photos="files",
            factory=PhotoFactory(tmp_path / "media"), now=utcnow(), rng_seed="owner",
        )  # fmt: skip
        await session.execute(sa.text("DELETE FROM dev_synthetic_accounts WHERE dataset='owner'"))
        await session.commit()
    return person.account_id


# ----------------------------------------------------------------------------------- pure
def test_readable_emails_without_accents_and_numbered_by_round() -> None:
    assert people.slug("María") == "maria"
    assert people.slug("Álvaro") == "alvaro"
    assert people.email_of(0, "example.com") == "maria1@example.com"
    assert people.email_of(1, "example.com") == "javier1@example.com"
    assert people.email_of(2, "example.com") == "elena1@example.com"
    assert people.email_of(len(people.NAMES), "example.com") == "maria2@example.com"
    emails = [people.email_of(n, "example.com") for n in range(people.MAX_COUNT)]
    assert len(set(emails)) == people.MAX_COUNT


def test_para_accepts_commas_and_spaces_and_rejects_garbage() -> None:
    assert people.parse_emails(["A@x.com, b@y.org  a@x.com"]) == ["a@x.com", "b@y.org"]
    with pytest.raises(GuardError):
        people.parse_emails(["no-es-un-correo"])


def test_age_window_respects_every_owner_limit() -> None:
    def t(lo: int, hi: int) -> people.Target:
        return people.Target("x@x.com", uuid.uuid4(), "28079", lo, hi, True)

    assert people.age_window([]) == (24, 42)
    assert people.age_window([t(25, 45), t(30, 50)]) == (30, 45)
    assert people.age_window([t(20, 25), t(40, 50)]) == (20, 25)  # no overlap: the first one


def test_people_have_broad_preferences_and_complete_profiles() -> None:
    p = people.build_person(
        3, date(2026, 12, 22), domain="example.com", city="28079", ages=(30, 40)
    )
    assert p.email == "pablo1@example.com" and p.first_name == "Pablo"
    assert p.any_gender and p.cupid and p.seeking and p.sensitive_consent and p.photos == 3
    assert 30 <= 2026 - p.birth_date.year <= 40


# ------------------------------------------------------------------------------ database
async def test_setup_reaches_the_owner_in_cupido_and_para_ti_and_clean_undoes_it(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    owner = await owner_account(settings, sm, tmp_path, "yo.prueba@example.org")
    result = await people.setup(
        settings, 12, PASSWORD, emails=["Yo.Prueba@example.org"], domain="example.com",
        interested=True, media_root=tmp_path / "media",
    )  # fmt: skip
    assert result.created == 12
    marked = "SELECT account_id FROM dev_synthetic_accounts WHERE dataset = 'personas'"
    assert await scalar(sm, f"SELECT count(*) FROM accounts WHERE id IN ({marked})") == 12
    assert await scalar(sm, "SELECT count(*) FROM accounts WHERE email = 'maria1@example.com'") == 1
    # The owner was never marked nor deleted; their pairs were backed through real votes.
    assert (
        await scalar(sm, f"SELECT count(*) FROM ({marked}) m WHERE account_id = :o", o=owner) == 0
    )
    backed = result.backed["yo.prueba@example.org"]
    assert backed > 0 and result.recommendations["yo.prueba@example.org"] == min(backed, 10)
    assert result.interested == result.recommendations["yo.prueba@example.org"]
    assert await scalar(sm, "SELECT count(*) FROM matches") == 0  # never a match by itself
    # Pairs among the synthetic people are left for the Cupids: no vote touched them.
    among = (
        f"SELECT mp.id FROM matchmaking_pairs mp WHERE mp.account_low IN ({marked}) "
        f"AND mp.account_high IN ({marked})"
    )
    assert result.pool > 0
    assert await scalar(sm, f"SELECT count(*) FROM evaluations WHERE pair_id IN ({among})") == 0
    exposure = "SELECT coalesce(sum(assigned), 0) FROM matchmaking_exposure WHERE account_id = :o"
    assert 0 < await scalar(sm, exposure, o=owner) <= 150

    # Re-running with a higher count only adds the missing people.
    again = await people.setup(
        settings, 14, PASSWORD, emails=["yo.prueba@example.org"], domain="example.com",
        interested=False, media_root=tmp_path / "media",
    )  # fmt: skip
    assert (again.created, again.existing) == (2, 12)

    dry = await people.remove_dataset(settings, "personas", tmp_path / "media", apply=False)
    assert dry["accounts"]["accounts"] == 14
    assert await scalar(sm, f"SELECT count(*) FROM ({marked}) m") == 14
    await people.remove_dataset(settings, "personas", tmp_path / "media", apply=True)
    assert await scalar(sm, f"SELECT count(*) FROM ({marked}) m") == 0
    assert await scalar(sm, "SELECT count(*) FROM accounts WHERE id = :o", o=owner) == 1
    assert await scalar(sm, exposure, o=owner) == 0  # the weekly cap is given back
    assert await scalar(sm, "SELECT count(*) FROM connection_opportunities") == 0


async def test_guards_unknown_synthetic_and_taken_emails(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    async with sm() as session:
        with pytest.raises(GuardError):
            await people.load_targets(session, ["nadie@example.org"], utcnow().date())
    await people.setup(
        settings, 2, PASSWORD, emails=[], domain="example.com", interested=False,
        media_root=tmp_path / "media",
    )  # fmt: skip
    async with sm() as session:
        with pytest.raises(GuardError):
            await people.load_targets(session, ["maria1@example.com"], utcnow().date())
    # An existing account outside the dataset with one of the e-mails is never overwritten.
    await owner_account(settings, sm, tmp_path, "elena1@example.com")
    with pytest.raises(GuardError):
        await people.setup(
            settings, 3, PASSWORD, emails=[], domain="example.com", interested=False,
            media_root=tmp_path / "media",
        )  # fmt: skip


def test_cli_refuses_bad_count_domain_and_dataset(settings: Settings) -> None:
    url = settings.database_url.get_secret_value()
    assert people.main(["--database-url", url, "setup", "--count", "0", "--yes"]) == 2
    assert people.main(["--database-url", url, "setup", "--domain", "x", "--yes"]) == 2
    assert people.main(["--database-url", url, "purge-dataset", "Mal Nombre"]) == 2
    assert people.main(["--database-url", url, "setup", "--count", "3"]) == 2  # without --yes


async def test_an_owner_that_is_not_a_candidate_is_told_why_and_nothing_is_created(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    owner = await owner_account(settings, sm, tmp_path, "solo.cupido@example.org")
    async with sm() as session:
        await session.execute(
            sa.text("UPDATE profiles SET is_seeking = false WHERE account_id = :o"), {"o": owner}
        )
        await session.commit()
    async with sm() as session:
        reasons = await people.why_not_candidate(session, owner, utcnow().date())
        await session.rollback()
    assert any("Busco pareja" in r for r in reasons)
    with pytest.raises(GuardError):
        await people.setup(
            settings, 3, PASSWORD, emails=["solo.cupido@example.org"], domain="example.com",
            interested=False, media_root=tmp_path / "media",
        )  # fmt: skip
    marked = "SELECT count(*) FROM dev_synthetic_accounts WHERE dataset = 'personas'"
    assert await scalar(sm, marked) == 0
    async with sm() as session:
        await session.execute(
            sa.text("DELETE FROM profile_photos WHERE account_id = :o"), {"o": owner}
        )
        await session.execute(
            sa.text("UPDATE profiles SET is_seeking = true WHERE account_id = :o"), {"o": owner}
        )
        await session.commit()
    async with sm() as session:
        reasons = await people.why_not_candidate(session, owner, utcnow().date())
        await session.rollback()
    assert any("foto" in r for r in reasons)
