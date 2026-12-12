# ruff: noqa: E501, S101, S311, SIM117  (dev tool: seeded PRNG, long SQL lines, CLI output)
"""Shared plumbing of the synthetic-data tools (Phase 5, DEVELOPMENT ONLY).

These tools write straight into tables of several modules (accounts, consents, profiles, photos,
matchmaking marks) with bulk `COPY`. That is acceptable ONLY because they are development tools,
never imported by the product, and every account they create is marked in
`dev_synthetic_accounts(dataset, seed)`. Everything is fictitious: first names from a short list,
`mm-<dataset>-<n>@example.com` addresses, demo photos from `apps/mobile/assets/demo-photos`.

Guards (`check_target`): refuse with `APP_ENV` staging/production, refuse a database that does
not look like a development/test one (loopback host, name `cupid*`, nothing like prod/staging)
and always print the target database so the operator sees where it writes.
"""

import asyncio
import json
import os
import re
import secrets
import sys
import uuid
from collections.abc import AsyncIterator, Iterable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings, get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity.domain.documents import BY_KIND, DOCUMENT_VERSION
from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.identity.infrastructure.hasher import Argon2PasswordHasher
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.sync import Refresh, refresh_candidate
from cupid_api.modules.matchmaking.bootstrap import build_context
from cupid_api.modules.photos.application.ports import ProcessedImage
from cupid_api.modules.photos.infrastructure.processing import process_image
from cupid_api.modules.photos.infrastructure.storage import LocalFileStorage, new_storage_key
from cupid_api.modules.profiles.domain.catalog import PhotoVariant

DEPLOYED_ENVS = ("staging", "production")
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "db", "postgres"})
_DB_NAME = re.compile(r"^cupid[a-z0-9_]*$")
_DB_FORBIDDEN = re.compile(r"prod|staging|live", re.IGNORECASE)
DATASET_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
REPO_ROOT = Path(__file__).resolve().parents[6]
MANIFEST = REPO_ROOT / "apps" / "mobile" / "assets" / "demo-photos" / "manifest.json"
CHUNK = 2000

FIRST_NAMES = (
    "Ana", "Bruno", "Carla", "Dani", "Elena", "Fran", "Gema", "Hugo", "Inés", "Joel", "Kira",
    "Leo", "Marta", "Nico", "Olga", "Pablo", "Quim", "Rita", "Sergi", "Tania", "Uxía", "Víctor",
    "Wanda", "Xavi", "Yara", "Zoe", "Álex", "Berta", "Cèlia", "Dídac", "Eva", "Fede", "Greta",
    "Íker", "Jana", "Lola", "Mario", "Noa", "Óscar", "Paula", "Raúl", "Sonia", "Telmo", "Vera",
)  # fmt: skip
OCCUPATIONS = (
    "Docente", "Enfermera", "Ingeniero", "Diseñadora", "Carpintero", "Periodista", "Cocinera",
    "Arquitecto", "Fisioterapeuta", "Programadora", "Librero", "Veterinaria", "Electricista",
)  # fmt: skip
BIOS = (
    "Me gusta caminar sin prisa y cocinar para los amigos.",
    "Fines de semana de mercadillo, café largo y alguna excursión.",
    "Siempre hay un libro en mi mochila.",
    "Aprendiendo a hacer pan; los resultados varían.",
    "Prefiero un plan pequeño y bueno a una fiesta enorme.",
    "Curioso con casi todo, sobre todo con la gente.",
)
ANSWERS = (
    "Un paseo largo y una cena improvisada.",
    "Cualquier plan que acabe con risas.",
    "Música en directo y conversación sin móvil.",
    "Un mercado, un vermut y ninguna prisa.",
)
_PROMPT_IDS = ("sunday", "date", "laugh", "talk", "win", "know")


# ------------------------------------------------------------------------------------ guards
class GuardError(SystemExit):
    """A safety guard refused the operation (exit code 2, message on stderr)."""

    def __init__(self, message: str) -> None:
        sys.stderr.write(f"RECHAZADO: {message}\n")
        super().__init__(2)


def describe_target(settings: Settings) -> str:
    url = make_url(settings.database_url.get_secret_value())
    return f"{url.host}:{url.port or 5432}/{url.database} (APP_ENV={settings.app_env})"


def check_target(settings: Settings) -> str:
    """Raise `GuardError` unless this looks like a development/test database; returns its label."""
    if settings.app_env in DEPLOYED_ENVS:
        raise GuardError(
            f"APP_ENV={settings.app_env}: las herramientas sintéticas solo en desarrollo."
        )
    url = make_url(settings.database_url.get_secret_value())
    host = (url.host or "").lower()
    name = url.database or ""
    if host not in LOCAL_HOSTS:
        raise GuardError(f"el host de la BD ({host!r}) no es local; solo {sorted(LOCAL_HOSTS)}.")
    if not _DB_NAME.fullmatch(name) or _DB_FORBIDDEN.search(name):
        raise GuardError(
            f"la BD {name!r} no parece de desarrollo o pruebas (cupid*, sin prod/live)."
        )
    return describe_target(settings)


def load_settings(database_url: str | None = None) -> Settings:
    """Settings from the environment (`.env`); `--database-url` overrides DATABASE_URL."""
    if database_url:
        os.environ["DATABASE_URL"] = database_url
        get_settings.cache_clear()
    return get_settings()


def check_dataset(dataset: str) -> str:
    if not DATASET_RE.fullmatch(dataset):
        raise GuardError("--dataset: minúsculas, dígitos y guiones (máx. 31), p. ej. `dev`.")
    return dataset


def synthetic_password() -> tuple[str, bool]:
    """`SYNTHETIC_PASSWORD` when set, else a random one. Returns `(password, generated)`."""
    given = os.environ.get("SYNTHETIC_PASSWORD")
    if given:
        return given, False
    return secrets.token_urlsafe(12), True


async def hash_password(settings: Settings, password: str) -> str:
    hasher = Argon2PasswordHasher(
        time_cost=settings.password_hash_time_cost,
        memory_cost_kib=settings.password_hash_memory_cost_kib,
        parallelism=settings.password_hash_parallelism,
    )
    return await hasher.hash(password)


@asynccontextmanager
async def open_db(
    settings: Settings,
) -> AsyncIterator[tuple[AsyncEngine, async_sessionmaker[AsyncSession]]]:
    engine = create_engine(settings)
    try:
        yield engine, create_sessionmaker(engine)
    finally:
        await engine.dispose()


# ----------------------------------------------------------------------------------- COPY
async def copy_rows(
    session: AsyncSession, table: str, columns: Sequence[str], rows: Iterable[Sequence[Any]]
) -> int:
    """Bulk-load rows with PostgreSQL `COPY` inside the session's transaction."""
    conn = await session.connection()
    raw = await conn.get_raw_connection()
    pg = raw.driver_connection
    inner: Any = getattr(pg, "_connection", pg)  # SQLAlchemy's asyncpg-style adapter wraps psycopg
    count = 0
    async with inner.cursor() as cur:
        async with cur.copy(f"COPY {table} ({', '.join(columns)}) FROM STDIN") as copy:
            for row in rows:
                await copy.write_row(row)
                count += 1
    return count


# ------------------------------------------------------------------------------- photo assets
@dataclass(frozen=True, slots=True)
class DemoPhoto:
    identity: str
    path: Path
    focus: tuple[float, float]
    width: int
    height: int


def demo_photos() -> dict[str, list[DemoPhoto]]:
    """Authorized synthetic demo photos (`status == generated`), grouped by fictitious identity."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    base = MANIFEST.parent
    out: dict[str, list[DemoPhoto]] = {}
    for identity, data in manifest["identities"].items():
        photos = [
            DemoPhoto(
                identity,
                base / p["file"],
                (p["focus"]["x"], p["focus"]["y"]),
                p["width"],
                p["height"],
            )
            for p in data["photos"]
            if p.get("status") == "generated" and (base / p["file"]).is_file()
        ]
        if photos:
            out[identity] = photos
    return out


def crop_for(
    width: int, height: int, focus: tuple[float, float]
) -> tuple[float, float, float, float]:
    """Normalised 4:5 crop (x, y, w, h) around `focus` (ADR 0012: metadata, never baked)."""
    aspect = 0.8
    if width / height > aspect:
        ch, cw = 1.0, aspect * height / width
    else:
        cw, ch = 1.0, width / (aspect * height)
    x = min(max(focus[0] - cw / 2, 0.0), 1.0 - cw)
    y = min(max(focus[1] - ch / 2, 0.0), 1.0 - ch)
    return round(x, 6), round(y, 6), round(cw, 6), round(ch, 6)


class PhotoFactory:
    """Writes demo photos through the REAL pipeline (Pillow re-encode + `LocalFileStorage`).

    Each source file is processed once; every person gets their own storage key and files (the
    product deletes by key, so keys are never shared)."""

    def __init__(self, media_root: Path) -> None:
        self.storage = LocalFileStorage(media_root)
        self.catalog = demo_photos()
        self._processed: dict[Path, ProcessedImage] = {}

    def processed(self, photo: DemoPhoto) -> ProcessedImage:
        if photo.path not in self._processed:
            self._processed[photo.path] = process_image(photo.path.read_bytes(), "image/webp")
        return self._processed[photo.path]

    def write(self, photo: DemoPhoto) -> tuple[str, ProcessedImage]:
        image = self.processed(photo)
        key = new_storage_key()
        self.storage.put_atomic(key, PhotoVariant.FULL, image.full)
        self.storage.put_atomic(key, PhotoVariant.THUMB, image.thumb)
        return key, image


# ------------------------------------------------------------------------------------- people
@dataclass
class Person:
    """One fictitious account to insert. `photos` = number of ready photos."""

    account_id: uuid.UUID
    email: str
    first_name: str | None
    birth_date: date
    city: str
    cupid: bool = True
    seeking: bool = False
    gender: str | None = None
    genders: tuple[str, ...] = ()
    any_gender: bool = False
    age_min: int = 18
    age_max: int = 99
    km: int = 50
    interests: tuple[str, ...] = ()
    lifestyle: tuple[str, ...] = ()
    traits: tuple[str, ...] = ()
    bio: str = ""
    occupation: str | None = None
    prompts: tuple[tuple[str, str], ...] = ()
    photos: int = 0
    sensitive_consent: bool = False
    preferences: bool = False
    identity: str | None = None  # demo photo identity (with real files)
    extra: dict[str, Any] = field(default_factory=dict)


def synthetic_id(dataset: str, seed: int, n: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"cupii-synthetic:{dataset}:{seed}:{n}")


def _bool(value: bool) -> str:
    return "t" if value else "f"


async def insert_people(
    session: AsyncSession,
    persons: Sequence[Person],
    *,
    dataset: str,
    seed: int,
    password_hash: str,
    photos: str,
    factory: PhotoFactory | None,
    now: datetime,
    rng_seed: str,
) -> None:
    """Insert `persons` (accounts to marks) in the caller's transaction with `COPY`.

    `photos`: `files` (real pipeline, needs `factory`) or `rows` (ready rows WITHOUT files, only
    for benchmarks: media requests for them answer 404)."""
    import random

    rng = random.Random(f"photos|{rng_seed}")
    doc_version = DOCUMENT_VERSION
    sensitive_version = BY_KIND[ConsentKind.SENSITIVE_PROFILE_DATA].version
    await copy_rows(
        session,
        "accounts",
        (
            "id",
            "email",
            "email_verified_at",
            "status",
            "age_status",
            "birth_date",
            "age_declared_at",
        ),
        ((p.account_id, p.email, now, "active", "declared", p.birth_date, now) for p in persons),
    )
    await copy_rows(
        session,
        "password_credentials",
        ("account_id", "password_hash"),
        ((p.account_id, password_hash) for p in persons),
    )
    consents: list[tuple[Any, ...]] = []
    for p in persons:
        for kind in ("terms_of_use", "privacy_notice", "adult_declaration"):
            consents.append((p.account_id, kind, doc_version, "accepted"))
        if p.sensitive_consent:
            consents.append((p.account_id, "sensitive_profile_data", sensitive_version, "accepted"))
    await copy_rows(
        session, "consent_records", ("account_id", "kind", "version", "status"), consents
    )
    await copy_rows(
        session,
        "profiles",
        (
            "account_id",
            "first_name",
            "locality_id",
            "gender",
            "bio",
            "occupation",
            "is_cupid",
            "is_seeking",
        ),
        (
            (
                p.account_id,
                p.first_name,
                p.city,
                p.gender,
                p.bio,
                p.occupation,
                _bool(p.cupid or not p.seeking),
                _bool(p.seeking),
            )
            for p in persons
        ),
    )
    for table, column, attr in (
        ("profile_interests", "interest_id", "interests"),
        ("profile_lifestyle", "lifestyle_id", "lifestyle"),
        ("profile_traits", "trait_id", "traits"),
    ):
        await copy_rows(
            session,
            table,
            ("account_id", column, "position"),
            (
                (p.account_id, value, pos)
                for p in persons
                for pos, value in enumerate(getattr(p, attr))
            ),
        )
    await copy_rows(
        session,
        "profile_prompts",
        ("account_id", "question_id", "answer", "position"),
        ((p.account_id, q, a, pos) for p in persons for pos, (q, a) in enumerate(p.prompts)),
    )
    await copy_rows(
        session,
        "search_preferences",
        ("account_id", "genders", "any_gender", "age_min", "age_max", "max_distance_km"),
        (
            (p.account_id, list(p.genders), _bool(p.any_gender), p.age_min, p.age_max, p.km)
            for p in persons
            if p.preferences
        ),
    )
    photo_rows: list[tuple[Any, ...]] = []
    for p in persons:
        if p.photos <= 0:
            continue
        pool: list[DemoPhoto] = []
        if photos == "files":
            assert factory is not None
            identity = p.identity or rng.choice(sorted(factory.catalog))
            pool = factory.catalog[identity]
        for position in range(min(p.photos, 6)):
            if photos == "files":
                source = pool[position % len(pool)]
                key, image = await asyncio.to_thread(factory.write, source)  # type: ignore[union-attr]
                width, height, size = image.width, image.height, len(image.full)
                crop = crop_for(width, height, source.focus)
            else:
                key = new_storage_key()
                width, height, size = 960, 1280, 60_000
                crop = (0.0, 0.0, 1.0, 0.9375)
            photo_rows.append(
                (
                    uuid.uuid4(), p.account_id, uuid.uuid4(), "ready", position, key,
                    "image/webp", width, height, size, *crop, now, now, now,
                )
            )  # fmt: skip
    await copy_rows(
        session,
        "profile_photos",
        (
            "id", "account_id", "client_upload_id", "status", "position", "storage_key", "mime_type",
            "width", "height", "byte_size", "crop_x", "crop_y", "crop_width", "crop_height",
            "created_at", "updated_at", "ready_at",
        ),
        photo_rows,
    )  # fmt: skip
    await copy_rows(
        session,
        "dev_synthetic_accounts",
        ("account_id", "dataset", "seed"),
        ((p.account_id, dataset, seed) for p in persons),
    )


# --------------------------------------------------------------------------------- the index
async def index_people(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: MatchmakingContext,
    ids: Sequence[uuid.UUID],
    now: datetime,
    *,
    concurrency: int = 4,
    batch: int = 200,
    progress: bool = False,
) -> dict[str, int]:
    """Bring the candidate index in line with the source of truth through the matchmaking
    application API (`refresh_candidate`, the same code the hub and the reconciler run), in
    batches of `batch` people per transaction and `concurrency` batches at once."""
    totals: dict[str, int] = {}
    done = 0
    lock = asyncio.Lock()
    chunks = [ids[i : i + batch] for i in range(0, len(ids), batch)]
    queue: asyncio.Queue[Sequence[uuid.UUID]] = asyncio.Queue()
    for chunk in chunks:
        queue.put_nowait(chunk)

    async def worker() -> None:
        nonlocal done
        while True:
            try:
                chunk = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            async with sessionmaker() as session:
                local: dict[str, int] = {}
                for account_id in chunk:
                    outcome: Refresh = await refresh_candidate(session, ctx, account_id, now)
                    local[outcome.value] = local.get(outcome.value, 0) + 1
                await session.commit()
            async with lock:
                for k, v in local.items():
                    totals[k] = totals.get(k, 0) + v
                done += len(chunk)
                if progress and (done % 5000 < batch):
                    sys.stderr.write(f"  índice: {done}/{len(ids)}\n")

    await asyncio.gather(*(worker() for _ in range(max(1, concurrency))))
    return totals


def _index_shard(database_url: str, ids: list[uuid.UUID], now: datetime) -> dict[str, int]:
    """Worker process: its own engine and context, refreshes its share of people."""
    os.environ["DATABASE_URL"] = database_url
    get_settings.cache_clear()
    settings = get_settings()

    async def go() -> dict[str, int]:
        async with open_db(settings) as (_engine, sm):
            return await index_people(sm, make_context(settings), ids, now, concurrency=1)

    return asyncio.run(go())


async def index_people_parallel(
    settings: Settings, ids: Sequence[uuid.UUID], now: datetime, *, workers: int
) -> dict[str, int]:
    """`index_people` spread over `workers` processes (the refresh is client-CPU bound: one
    Python process indexes about 120 people/s, so 100,000 people need processes, not tasks)."""
    if workers <= 1 or len(ids) < 2000:
        async with open_db(settings) as (_engine, sm):
            return await index_people(
                sm, make_context(settings), ids, now, concurrency=2, progress=True
            )
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    url = settings.database_url.get_secret_value()
    shards = [list(ids[i::workers]) for i in range(workers)]
    loop = asyncio.get_running_loop()
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        parts = await asyncio.gather(
            *(loop.run_in_executor(pool, _index_shard, url, shard, now) for shard in shards)
        )
    totals: dict[str, int] = {}
    for part in parts:
        for key, value in part.items():
            totals[key] = totals.get(key, 0) + value
    return totals


async def unindexed_seekers(
    session: AsyncSession, dataset: str, seed: int | None = None
) -> list[uuid.UUID]:
    """Synthetic seekers of `dataset` that are not in the candidate index yet."""
    stmt = sa.text(
        "SELECT d.account_id FROM dev_synthetic_accounts d "
        "JOIN profiles p ON p.account_id = d.account_id AND p.is_seeking "
        "LEFT JOIN matchmaking_candidates c ON c.account_id = d.account_id "
        "WHERE d.dataset = :ds AND c.account_id IS NULL AND (CAST(:seed AS int) IS NULL OR d.seed = :seed) "
        "ORDER BY d.account_id"
    )
    rows = await session.execute(stmt, {"ds": dataset, "seed": seed})
    return [r[0] for r in rows.all()]


async def spread_join_dates(
    session: AsyncSession, dataset: str, seed: int, now: datetime, new_share: float
) -> None:
    """Index rows get `joined_at = now`: make most synthetic people «old» (8-200 days) so the
    «new profile» bucket is not everyone. Deterministic by account id."""
    await session.execute(
        sa.text(
            "UPDATE matchmaking_candidates c SET joined_at = CAST(:now AS timestamptz) - "
            "((8 + (abs(hashtextextended(c.account_id::text, :seed)) % 193)) * interval '1 day') "
            "FROM dev_synthetic_accounts d WHERE d.account_id = c.account_id AND d.dataset = :ds "
            "AND (abs(hashtextextended(c.account_id::text, :seed + 1)) % 1000) >= :newper"
        ),
        {"now": now, "seed": seed, "ds": dataset, "newper": int(new_share * 1000)},
    )


def utcnow() -> datetime:
    return datetime.now(UTC)


def make_context(settings: Settings) -> MatchmakingContext:
    return build_context(settings)


__all__ = [
    "CHUNK",
    "DATASET_RE",
    "GuardError",
    "Person",
    "PhotoFactory",
    "Refresh",
    "check_dataset",
    "check_target",
    "copy_rows",
    "demo_photos",
    "describe_target",
    "hash_password",
    "index_people",
    "index_people_parallel",
    "insert_people",
    "load_settings",
    "make_context",
    "open_db",
    "spread_join_dates",
    "synthetic_id",
    "synthetic_password",
    "unindexed_seekers",
    "utcnow",
]
