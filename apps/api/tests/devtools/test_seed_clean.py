"""Synthetic data tools (seed, clean, guards, scenario) against real PostgreSQL (`cupid_test`)."""

import argparse
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings, get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.devtools.matchmaking import clean as clean_tool
from cupid_api.devtools.matchmaking import scenario as scenario_tool
from cupid_api.devtools.matchmaking import seed as seed_tool
from cupid_api.devtools.matchmaking.common import GuardError, check_target
from cupid_api.modules.identity.infrastructure.hasher import Argon2PasswordHasher
from cupid_api.modules.photos.infrastructure.storage import LocalFileStorage
from cupid_api.modules.profiles.domain.catalog import PhotoVariant
from tests.identity.conftest import TEST_DB, make_settings
from tests.settings_helpers import DEV_TEST_SECRET

PASSWORD = "synthetic-test-pass-42"


def plan(
    dataset: str = "t1", users: int = 60, seed: int = 5, photos: str = "rows"
) -> seed_tool.SeedPlan:
    return seed_tool.SeedPlan(
        dataset=dataset, seed=seed, users=users, cupid_only=0.10, both=0.15, cities=8,
        city_mode="madrid_dense", pref_mode="mixed", photos=photos,
    )  # fmt: skip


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


async def seed(
    settings: Settings,
    tmp_path: Path,
    dataset: str = "t1",
    users: int = 60,
    seed: int = 5,
    photos: str = "rows",
) -> dict[str, int]:
    return await seed_tool.seed_dataset(
        settings,
        plan(dataset, users, seed, photos),
        password=PASSWORD,
        media_root=tmp_path / "media",
        log=False,
    )


async def add_foreign_account(sm: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    """A normal (NOT synthetic) account that no tool may ever touch."""
    account_id = uuid.uuid4()
    async with sm() as session:
        await session.execute(
            sa.text(
                "INSERT INTO accounts (id, email, status) VALUES (:i, 'real-user@example.com', 'active')"
            ),
            {"i": account_id},
        )
        await session.commit()
    return account_id


# ------------------------------------------------------------------------------------ seed
async def test_seed_creates_marked_verified_accounts_and_indexes(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    counts = await seed(settings, tmp_path)
    assert counts["created"] == 60 and counts["existing"] == 0
    assert (
        await scalar(
            sm, "SELECT count(*) FROM dev_synthetic_accounts WHERE dataset='t1' AND seed=5"
        )
        == 60
    )
    assert (
        await scalar(sm, "SELECT count(*) FROM accounts WHERE email LIKE 'mm-t1-%@example.com'")
        == 60
    )
    assert (
        await scalar(
            sm,
            "SELECT count(*) FROM accounts WHERE age_status='declared' AND email_verified_at IS NOT NULL",
        )
        == 60
    )
    seekers = await scalar(sm, "SELECT count(*) FROM profiles WHERE is_seeking")
    assert seekers > 0
    # sensitive consent exists for every seeker, and for nobody else
    assert (
        await scalar(
            sm,
            "SELECT count(DISTINCT account_id) FROM consent_records WHERE kind='sensitive_profile_data'",
        )
        == seekers
    )
    assert await scalar(sm, "SELECT count(*) FROM search_preferences") == seekers
    # eligible seekers (photos + preferences + consent) are indexed through the application API
    indexed = await scalar(sm, "SELECT count(*) FROM matchmaking_candidates")
    assert indexed == counts["indexed"] > 0
    assert indexed <= seekers
    # one shared Argon2id hash: the printed password verifies against every account
    async with sm() as session:
        hashes = (
            await session.execute(
                sa.text("SELECT DISTINCT password_hash FROM password_credentials")
            )
        ).all()
    assert len(hashes) == 1
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost_kib=8, parallelism=1)
    assert await hasher.verify(hashes[0][0], PASSWORD)
    assert hashes[0][0].startswith("$argon2id$")
    # rows-only photos are `ready` rows WITHOUT files
    assert await scalar(sm, "SELECT count(*) FROM profile_photos WHERE status='ready'") > 0
    assert not (tmp_path / "media").exists()


async def test_seed_is_idempotent_and_deterministic(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    first = await seed(settings, tmp_path)
    ids = {r[0] for r in await _all(sm, "SELECT id FROM accounts")}
    second = await seed(settings, tmp_path)
    assert second["created"] == 0 and second["existing"] == 60 and second["indexed"] == 0
    assert await scalar(sm, "SELECT count(*) FROM accounts") == 60
    assert await scalar(sm, "SELECT count(*) FROM matchmaking_candidates") == first["indexed"]
    assert {r[0] for r in await _all(sm, "SELECT id FROM accounts")} == ids
    # a different seed of the SAME dataset is refused (no silent mix)
    with pytest.raises(GuardError):
        await seed(settings, tmp_path, seed=6)
    # another dataset coexists
    await seed(settings, tmp_path, dataset="t2", seed=5, users=20)
    assert await scalar(sm, "SELECT count(*) FROM dev_synthetic_accounts") == 80


async def _all(sm: async_sessionmaker[AsyncSession], sql: str) -> list[tuple[Any, ...]]:
    async with sm() as session:
        rows = (await session.execute(sa.text(sql))).all()
        await session.rollback()
    return [tuple(r) for r in rows]


async def test_seed_with_photos_uses_the_real_pipeline(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    await seed(settings, tmp_path, users=12, photos="files")
    storage = LocalFileStorage(tmp_path / "media")
    keys = [r[0] for r in await _all(sm, "SELECT storage_key FROM profile_photos")]
    assert keys
    for key in keys:
        full = storage.open(key, PhotoVariant.FULL)
        thumb = storage.open(key, PhotoVariant.THUMB)
        assert full is not None and thumb is not None
        assert full[:4] == b"RIFF" and full[8:12] == b"WEBP" and b"EXIF" not in full[:200]
    # framing is metadata (normalised crop), never baked
    assert await scalar(sm, "SELECT count(*) FROM profile_photos WHERE crop_x IS NULL") == 0


# ----------------------------------------------------------------------------------- clean
async def test_clean_removes_only_its_dataset_and_files(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    await seed(settings, tmp_path, dataset="keep", users=12, photos="files")
    await seed(settings, tmp_path, dataset="drop", seed=9, users=12, photos="files")
    foreign = await add_foreign_account(sm)
    media = tmp_path / "media"
    storage = LocalFileStorage(media)
    drop_keys = [
        r[0]
        for r in await _all(
            sm,
            "SELECT storage_key FROM profile_photos p JOIN dev_synthetic_accounts d "
            "ON d.account_id = p.account_id WHERE d.dataset = 'drop'",
        )
    ]
    keep_keys = [
        r[0]
        for r in await _all(
            sm,
            "SELECT storage_key FROM profile_photos p JOIN dev_synthetic_accounts d "
            "ON d.account_id = p.account_id WHERE d.dataset = 'keep'",
        )
    ]
    assert drop_keys and keep_keys
    # dry-run: counts, deletes nothing
    dry = await clean_tool.clean_dataset(sm, "drop", media, apply=False)
    assert dry["accounts"] == 12 and dry["photoFilesRemoved"] == 0
    assert await scalar(sm, "SELECT count(*) FROM accounts") == 25
    done = await clean_tool.clean_dataset(sm, "drop", media, apply=True)
    assert done["accounts"] == 12 and done["photoFilesRemoved"] == len(drop_keys)
    assert await scalar(sm, "SELECT count(*) FROM dev_synthetic_accounts WHERE dataset='drop'") == 0
    assert (
        await scalar(sm, "SELECT count(*) FROM dev_synthetic_accounts WHERE dataset='keep'") == 12
    )
    assert await scalar(sm, "SELECT count(*) FROM accounts WHERE id = :i", i=foreign) == 1
    assert all(not storage.exists(k, PhotoVariant.FULL) for k in drop_keys)
    assert all(storage.exists(k, PhotoVariant.FULL) for k in keep_keys)
    # an unknown dataset deletes nothing; the foreign account is never selectable by any dataset
    assert (await clean_tool.clean_dataset(sm, "nothing", media, apply=True))["accounts"] == 0
    assert await scalar(sm, "SELECT count(*) FROM accounts") == 13


async def test_clean_recounts_pairs_of_surviving_people(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    await seed(settings, tmp_path, dataset="a", users=80)
    await seed(settings, tmp_path, dataset="b", seed=6, users=80)
    from cupid_api.devtools.matchmaking.common import make_context, utcnow
    from cupid_api.modules.matchmaking.application.generation import run_generation

    await run_generation(sm, make_context(settings), utcnow(), max_seeds=200, reconcile=False)
    assert await scalar(sm, "SELECT count(*) FROM matchmaking_pairs") > 0
    await clean_tool.clean_dataset(sm, "a", tmp_path / "media", apply=True)
    stale = await scalar(
        sm,
        "SELECT count(*) FROM matchmaking_candidates c WHERE c.active_pair_count <> "
        "(SELECT count(*) FROM matchmaking_pairs p WHERE p.status='active' AND "
        "(p.account_low = c.account_id OR p.account_high = c.account_id))",
    )
    assert stale == 0


# ---------------------------------------------------------------------------------- guards
def settings_for(env: Any, url: str) -> Settings:
    return Settings.model_construct(app_env=env, database_url=SecretStr(url))


@pytest.mark.parametrize("env", ["staging", "production"])
def test_refuses_deployed_environments(env: str) -> None:
    with pytest.raises(GuardError):
        check_target(settings_for(env, "postgresql+psycopg://u:p@127.0.0.1:5432/cupid"))


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://u:p@db.example.com:5432/cupid",
        "postgresql+psycopg://u:p@10.0.0.5:5432/cupid",
        "postgresql+psycopg://u:p@127.0.0.1:5432/cupid_prod",
        "postgresql+psycopg://u:p@127.0.0.1:5432/production",
        "postgresql+psycopg://u:p@127.0.0.1:5432/other",
    ],
)
def test_refuses_databases_that_do_not_look_like_development(url: str) -> None:
    with pytest.raises(GuardError):
        check_target(settings_for("development", url))


def test_accepts_development_and_test_databases() -> None:
    for name in ("cupid", "cupid_test", "cupid_bench", "cupid_e2e5"):
        label = check_target(
            settings_for("development", f"postgresql+psycopg://u:p@localhost:5432/{name}")
        )
        assert name in label and "p@" not in label  # the target is shown, the password never


@pytest.fixture
def dev_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("DATABASE_URL", TEST_DB)
    monkeypatch.setenv("APP_ENV", "development")
    # Phase 13 (B-03): development needs its own secret (the built-in one is test-only).
    monkeypatch.setenv("AUTH_TOKEN_SECRET", DEV_TEST_SECRET.get_secret_value())
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    os.environ.pop("DATABASE_URL", None)


async def test_dry_run_and_missing_yes_write_nothing(
    sm: async_sessionmaker[AsyncSession], dev_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    base = ["--users", "30", "--dataset", "dry", "--no-photo-files"]
    assert await seed_tool._run(seed_tool.parse_args([*base, "--dry-run"])) == 0
    out = capsys.readouterr().out
    assert "DRY-RUN" in out and "cupid_test" in out  # target shown
    assert await scalar(sm, "SELECT count(*) FROM accounts") == 0
    assert await seed_tool._run(seed_tool.parse_args(base)) == 2  # no --yes
    assert await scalar(sm, "SELECT count(*) FROM accounts") == 0
    # clean needs --yes too
    assert (
        await clean_tool._run(
            argparse.Namespace(
                dataset="dry", dry_run=False, yes=False, media_root=None, database_url=None
            )
        )
        == 2
    )


async def test_seed_requires_a_photo_mode(dev_env: None) -> None:
    with pytest.raises(GuardError):
        seed_tool.plan_of(seed_tool.parse_args(["--users", "10"]))


async def test_production_refuses_before_connecting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@127.0.0.1:1/cupid_test")
    get_settings.cache_clear()
    try:
        with pytest.raises(GuardError):
            await seed_tool._run(
                seed_tool.parse_args(["--users", "5", "--no-photo-files", "--yes"])
            )
    except Exception as exc:  # staging needs more secrets: Settings itself refuses, also fine
        assert "AUTH_TOKEN_SECRET" in str(exc) or "auth_token_secret" in str(exc)
    finally:
        get_settings.cache_clear()


# --------------------------------------------------------------------------------- scenario
async def test_scenario_setup_and_changes_go_through_application_services(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    media = tmp_path / "media"
    result = await scenario_tool.setup(settings, PASSWORD, media_root=media)
    assert result["created"] == len(scenario_tool.ROSTER) and result["pairs"] > 0
    again = await scenario_tool.setup(settings, PASSWORD, media_root=media)
    assert again["created"] == 0  # idempotent
    names = {
        r[0]: r[1] for r in await _all(sm, "SELECT p.first_name, p.account_id FROM profiles p")
    }
    indexed = {r[0] for r in await _all(sm, "SELECT account_id FROM matchmaking_candidates")}
    for hidden in ("Carlos", "Lucas", "Darío", "Inés", "Sofía"):
        assert names[hidden] not in indexed, hidden
    assert names["Nuria"] in indexed and names["Pedro"] in indexed
    # no pair ever includes a person who is not visible
    bad = await scalar(
        sm,
        "SELECT count(*) FROM matchmaking_pairs p WHERE p.account_low = ANY(:h) OR p.account_high = ANY(:h)",
        h=[names[n] for n in ("Carlos", "Lucas", "Darío", "Inés", "Sofía")],
    )
    assert bad == 0
    before = await scalar(sm, "SELECT count(*) FROM matchmaking_pairs WHERE status='active'")
    await scenario_tool.set_seeking(settings, "Lucía", seeking=False)  # real ProfileService
    after = await scalar(sm, "SELECT count(*) FROM matchmaking_pairs WHERE status='active'")
    assert after < before
    assert (
        await scalar(
            sm,
            "SELECT count(*) FROM matchmaking_candidates WHERE account_id = :i",
            i=names["Lucía"],
        )
        == 0
    )
    # new candidates are published through the hub and indexed
    await scenario_tool.add_candidates(settings, 2, PASSWORD, media)
    assert (
        await scalar(
            sm,
            "SELECT count(*) FROM matchmaking_candidates c JOIN profiles p USING (account_id) WHERE p.first_name IN ('Ariadna','Bruno')",
        )
        == 2
    )
