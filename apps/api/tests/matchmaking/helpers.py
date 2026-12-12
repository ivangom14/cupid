"""Matchmaking test bed: real PostgreSQL, real identity/profile/photo flows when HTTP matters and a
fast SQL path for bulk people. Everything fictitious (names, `@example.com`)."""

import uuid
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.identity.domain import documents
from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.matchmaking.application.assignment import TopUp, top_up
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.generation import (
    GenerationReport,
    run_generation,
)
from cupid_api.modules.matchmaking.application.sync import Refresh, refresh_candidate
from cupid_api.modules.profiles.domain.catalog import InterestId
from tests.identity.conftest import Harness

MADRID = "28079"
GETAFE = "28065"
ALCOBENDAS = "28006"
BARCELONA = "08019"
SEVILLA = "41091"
CONSENT_VERSION = documents.BY_KIND[ConsentKind.SENSITIVE_PROFILE_DATA].version
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 fake-image-bytes"
INTERESTS = [i.value for i in InterestId]


@dataclass
class Bed:
    """One app + the helpers tests use to build a population and drive the engine."""

    h: Harness
    counter: int = 0
    people: dict[str, uuid.UUID] = field(default_factory=dict)

    @property
    def ctx(self) -> MatchmakingContext:
        ctx: MatchmakingContext = self.h.app.state.matchmaking
        return ctx

    @property
    def sm(self) -> async_sessionmaker[AsyncSession]:
        sm: async_sessionmaker[AsyncSession] = self.h.app.state.sessionmaker
        return sm

    @property
    def now(self) -> datetime:
        return self.h.clock.now()

    def config(self, **changes: Any) -> None:
        self.ctx.config = replace(self.ctx.config, **changes)

    # ------------------------------------------------------------------ people (fast SQL path)
    async def person(
        self,
        name: str,
        *,
        gender: str = "woman",
        born: date = date(1992, 3, 10),
        city: str = MADRID,
        seeking: bool = True,
        cupid: bool = True,
        genders: tuple[str, ...] = ("man",),
        any_gender: bool = False,
        age: tuple[int, int] = (25, 45),
        km: int = 50,
        photos: int = 1,
        consent: bool = True,
        first_name: str | None = None,
        interests: tuple[str, ...] = ("running", "books"),
        lifestyle: tuple[str, ...] = (),
        traits: tuple[str, ...] = (),
        index: bool = True,
        status: str = "active",
        bio: str = "Me gusta caminar.",
    ) -> uuid.UUID:
        """A complete (by default seeking) person inserted directly; indexed unless `index=False`."""
        account_id = uuid.uuid4()
        async with self.sm() as s:
            await s.execute(
                sa.text(
                    "INSERT INTO accounts (id, email, status, age_status, birth_date,"
                    " email_verified_at, age_declared_at) VALUES (:id, :e, :st, 'declared', :b,"
                    " now(), now())"
                ),
                {
                    "id": account_id,
                    "e": f"{name.lower()}-{account_id.hex[:6]}@example.com",
                    "st": status,
                    "b": born,
                },
            )
            if consent:
                await s.execute(
                    sa.text(
                        "INSERT INTO consent_records (account_id, kind, version, status)"
                        " VALUES (:a, 'sensitive_profile_data', :v, 'accepted')"
                    ),
                    {"a": account_id, "v": CONSENT_VERSION},
                )
            await s.execute(
                sa.text(
                    "INSERT INTO profiles (account_id, first_name, locality_id, gender, bio,"
                    " occupation, is_cupid, is_seeking) VALUES (:a, :n, :c, :g, :bio, 'Docente',"
                    " :cupid, :seeking)"
                ),
                {
                    "a": account_id,
                    "n": first_name or name,
                    "c": city,
                    "g": gender,
                    "bio": bio,
                    "cupid": cupid or not seeking,
                    "seeking": seeking,
                },
            )
            for table, column, values in (
                ("profile_interests", "interest_id", interests),
                ("profile_lifestyle", "lifestyle_id", lifestyle),
                ("profile_traits", "trait_id", traits),
            ):
                for position, value in enumerate(values):
                    await s.execute(
                        sa.text(
                            f"INSERT INTO {table} (account_id, {column}, position)"
                            " VALUES (:a, :v, :p)"
                        ),
                        {"a": account_id, "v": value, "p": position},
                    )
            if genders or any_gender:
                await s.execute(
                    sa.text(
                        "INSERT INTO search_preferences (account_id, genders, any_gender,"
                        " age_min, age_max, max_distance_km) VALUES (:a, :g, :any, :lo, :hi, :km)"
                    ),
                    {
                        "a": account_id,
                        "g": [] if any_gender else list(genders),
                        "any": any_gender,
                        "lo": age[0],
                        "hi": age[1],
                        "km": km,
                    },
                )
            for position in range(photos):
                await s.execute(
                    sa.text(
                        "INSERT INTO profile_photos (id, account_id, client_upload_id, status,"
                        " position, storage_key, width, height, byte_size, ready_at)"
                        " VALUES (gen_random_uuid(), :a, gen_random_uuid(), 'ready', :p, :k,"
                        " 800, 1000, 100, now())"
                    ),
                    {"a": account_id, "p": position, "k": uuid.uuid4().hex},
                )
            await s.commit()
        self.people[name] = account_id
        if index:
            await self.refresh(account_id)
        return account_id

    async def refresh(self, account_id: uuid.UUID) -> Refresh:
        async with self.sm() as s:
            outcome = await refresh_candidate(s, self.ctx, account_id, self.now)
            await s.commit()
        return outcome

    async def sql(self, statement: str, **params: Any) -> list[Any]:
        async with self.sm() as s:
            result = await s.execute(sa.text(statement), params)
            rows = list(result.all()) if result.returns_rows else []  # type: ignore[attr-defined]
            await s.commit()
        return rows

    async def scalar(self, statement: str, **params: Any) -> Any:
        rows = await self.sql(statement, **params)
        return rows[0][0] if rows else None

    # ------------------------------------------------------------------ engine drivers
    async def generate(
        self, max_seeds: int | None = 50, reconcile: bool = False
    ) -> GenerationReport:
        return await run_generation(
            self.sm, self.ctx, self.now, max_seeds=max_seeds, reconcile=reconcile
        )

    async def assign(self, cupid_id: uuid.UUID, want: int = 3) -> TopUp:
        async with self.sm() as s:
            return await top_up(self.sm, s, self.ctx, cupid_id, want, self.now)

    async def pair_rows(self, status: str | None = None) -> list[Any]:
        where = "WHERE status = :s" if status else ""
        return await self.sql(
            f"SELECT * FROM matchmaking_pairs {where} ORDER BY account_low, account_high",
            **({"s": status} if status else {}),
        )

    async def pair_status(self, a: uuid.UUID, b: uuid.UUID) -> Any:
        low, high = sorted((a, b))
        rows = await self.sql(
            "SELECT * FROM matchmaking_pairs WHERE account_low = :l AND account_high = :h",
            l=low,
            h=high,
        )
        return rows[0] if rows else None

    async def make_pair(self, a: uuid.UUID, b: uuid.UUID, *, score: int = 500) -> uuid.UUID:
        """Insert an ACTIVE canonical pair directly (the engine's own output, hand-made)."""
        low, high = sorted((a, b))
        pair_id = uuid.uuid4()
        await self.sql(
            "INSERT INTO matchmaking_pairs (id, account_low, account_high, bucket, score,"
            " engine_version, low_profile_version, high_profile_version,"
            " low_preferences_version, high_preferences_version)"
            " VALUES (:id, :l, :h, 'explore', :sc, 'mm-1', 1, 1, 1, 1)",
            id=pair_id,
            l=low,
            h=high,
            sc=score,
        )
        await self.sql(
            "UPDATE matchmaking_candidates c SET active_pair_count = (SELECT count(*) FROM"
            " matchmaking_pairs p WHERE p.status = 'active' AND"
            " (p.account_low = c.account_id OR p.account_high = c.account_id))"
        )
        return pair_id

    async def assignments(self, cupid_id: uuid.UUID | None = None) -> list[Any]:
        if cupid_id is None:
            return await self.sql("SELECT * FROM matchmaking_assignments ORDER BY assigned_at")
        return await self.sql(
            "SELECT * FROM matchmaking_assignments WHERE cupid_account_id = :c ORDER BY assigned_at",
            c=cupid_id,
        )

    async def exposure(self, account_id: uuid.UUID) -> tuple[int, int]:
        rows = await self.sql(
            "SELECT COALESCE(sum(assigned), 0), COALESCE(sum(viewed), 0)"
            " FROM matchmaking_exposure WHERE account_id = :a",
            a=account_id,
        )
        return int(rows[0][0]), int(rows[0][1])

    # ------------------------------------------------------------------ real API users
    async def api_user(
        self, email: str = "cupido@example.com", first_name: str = "Cupido"
    ) -> "ApiUser":
        result = await self.h.ready_user(email)
        token = result["tokens"]["accessToken"]
        r = await self.h.client.patch(
            "/api/v1/me/profile",
            json={"basics": {"firstName": first_name}},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200, r.text
        return ApiUser(self, token, uuid.UUID(result["account"]["id"]), email)


@dataclass
class ApiUser:
    bed: Bed
    token: str
    id: uuid.UUID
    email: str

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    async def get(self, path: str) -> Any:
        return await self.bed.h.client.get(f"/api/v1{path}", headers=self.headers())

    async def post(self, path: str, body: Any = None) -> Any:
        return await self.bed.h.client.post(f"/api/v1{path}", json=body, headers=self.headers())

    async def request(self, want: int = 2) -> Any:
        return await self.post("/cupid/assignments", {"want": want})


async def assert_engine_invariants(bed: Bed) -> None:
    """Every ACTIVE pair is compatible (domain `check_pair` on the indexed facts), canonical, unique,
    and the stored counters equal the real counts."""
    from cupid_api.modules.matchmaking.domain.compatibility import check_pair
    from cupid_api.modules.matchmaking.infrastructure.models import CandidateModel
    from cupid_api.modules.matchmaking.infrastructure.search import facts_of_row
    from cupid_api.modules.profiles.application.matchmaking_facts import locality_distances_km

    today = bed.now.date()
    async with bed.sm() as s:
        rows = {
            r.account_id: facts_of_row(r)
            for r in (await s.scalars(sa.select(CandidateModel))).all()
        }
        pairs = (await s.execute(sa.text("SELECT * FROM matchmaking_pairs"))).all()
        distances = await locality_distances_km(
            s,
            [
                (rows[p.account_low].locality_id, rows[p.account_high].locality_id)
                for p in pairs
                if p.status == "active"
            ],
        )
        seen: set[tuple[uuid.UUID, uuid.UUID]] = set()
        counts: dict[uuid.UUID, int] = {}
        for p in pairs:
            assert p.account_low < p.account_high
            assert (p.account_low, p.account_high) not in seen
            seen.add((p.account_low, p.account_high))
            if p.status != "active":
                continue
            low, high = rows[p.account_low], rows[p.account_high]
            verdict = check_pair(low, high, distances[(low.locality_id, high.locality_id)], today)
            assert verdict.ok, verdict.reasons
            for member in (p.account_low, p.account_high):
                counts[member] = counts.get(member, 0) + 1
        for account_id in rows:
            stored = await s.scalar(
                sa.text(
                    "SELECT active_pair_count FROM matchmaking_candidates WHERE account_id = :a"
                ),
                {"a": account_id},
            )
            assert stored == counts.get(account_id, 0), (account_id, stored, counts.get(account_id))


async def write_photo_files(bed: Bed) -> dict[uuid.UUID, str]:
    """Store fake WebP bytes for every ready photo row (so media can be served); account -> key."""
    from cupid_api.modules.profiles.domain.catalog import PhotoVariant

    rows = await bed.sql(
        "SELECT account_id, storage_key FROM profile_photos WHERE status = 'ready'"
    )
    storage = bed.h.app.state.photos.storage
    keys: dict[uuid.UUID, str] = {}
    for row in rows:
        for variant in PhotoVariant:
            storage.put_atomic(row.storage_key, variant, WEBP + variant.value.encode())
        keys[row.account_id] = row.storage_key
    return keys


def json_keys(node: Any) -> set[str]:
    """Every object key anywhere in a JSON document."""
    found: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(key)
            found |= json_keys(value)
    elif isinstance(node, list):
        for value in node:
            found |= json_keys(value)
    return found
