"""Moderation test bed (Phase 8B): real PostgreSQL (`TEST_DATABASE_URL`), the identity harness,
fake resolvers for the safety handles (matchmaking/connections register the real ones), grants
created through the same module function the CLI uses. Synthetic, innocuous data only."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from cupid_api.modules.moderation.application import grants
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from cupid_api.modules.photos.application.queries import configure_publication_policy
from cupid_api.modules.safety.application.ports import ResolvedTarget, TargetRef
from cupid_api.modules.safety.domain.vocabulary import BlockSource, TargetKind
from tests.identity.conftest import (  # noqa: F401  (fixtures are registered by import)
    Harness,
    HarnessFactory,
    clean_tables,
    make_harness,
    migrated_database,
)
from tests.photos.helpers import Session


@dataclass
class User:
    h: Harness
    token: str
    id: uuid.UUID
    email: str

    async def get(self, path: str, **kw: Any) -> Any:
        return await self.h.get(path, token=self.token, **kw)

    async def post(self, path: str, body: Any = None) -> Any:
        return await self.h.post(path, body, token=self.token)

    @property
    def photos(self) -> Session:
        return Session(self.h, self.token)


class FakeResolver:
    """Stands in for the real resolvers: `handles[(kind, id, side)] = (actor, subject)`."""

    kinds = frozenset({TargetKind.ASSIGNMENT_MEMBER, TargetKind.RECOMMENDATION, TargetKind.MATCH})

    def __init__(self) -> None:
        self.handles: dict[
            tuple[TargetKind, uuid.UUID, str | None], tuple[uuid.UUID, uuid.UUID]
        ] = {}
        self.released: list[tuple[uuid.UUID, uuid.UUID]] = []

    def link(
        self, kind: TargetKind, actor: User, subject: User, side: str | None = None
    ) -> dict[str, Any]:
        handle = uuid.uuid4()
        self.handles[(kind, handle, side)] = (actor.id, subject.id)
        body: dict[str, Any] = {"kind": kind.value, "id": str(handle)}
        if side:
            body["side"] = side
        return body

    async def resolve(
        self, session: Any, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> ResolvedTarget | None:
        found = self.handles.get((ref.kind, ref.id, ref.side))
        if found is None or found[0] != actor_id:
            return None
        return ResolvedTarget(found[1], ref.kind, ref.id, True, BlockSource.PROFILE)

    async def release(
        self, session: Any, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> None:
        self.released.append((actor_id, ref.id))


@dataclass
class World:
    h: Harness
    resolver: FakeResolver
    users: dict[str, User] = field(default_factory=dict)
    counter: int = 0

    async def user(self, name: str) -> User:
        if name not in self.users:
            email = f"{name}@example.com"
            result = await self.h.ready_user(email)
            self.users[name] = User(
                self.h, result["tokens"]["accessToken"], uuid.UUID(result["account"]["id"]), email
            )
        return self.users[name]

    async def grant(self, user: User, role: AdminRole) -> None:
        async with self.h.app.state.sessionmaker() as session:
            await grants.grant(session, user.id, role, self.h.clock.now(), note="test")
            await session.commit()

    async def revoke(self, user: User, role: AdminRole) -> None:
        async with self.h.app.state.sessionmaker() as session:
            await grants.revoke(session, user.id, role, self.h.clock.now())
            await session.commit()

    async def staff(self, name: str, role: AdminRole) -> User:
        user = await self.user(name)
        await self.grant(user, role)
        return user

    def target(
        self, actor: User, subject: User, kind: TargetKind = TargetKind.RECOMMENDATION
    ) -> dict[str, Any]:
        return self.resolver.link(
            kind, actor, subject, "a" if kind == TargetKind.ASSIGNMENT_MEMBER else None
        )

    async def report(
        self,
        actor: User,
        subject: User,
        category: str = "harassment",
        *,
        kind: TargetKind = TargetKind.RECOMMENDATION,
        description: str | None = None,
        target: dict[str, Any] | None = None,
        operation_id: uuid.UUID | None = None,
    ) -> Any:
        body: dict[str, Any] = {
            "target": target or self.target(actor, subject, kind),
            "category": category,
            "operationId": str(operation_id or uuid.uuid4()),
        }
        if description is not None:
            body["description"] = description
        return await actor.post("/api/v1/reports", body)

    async def open_case(self, reporter: User, subject: User, category: str = "harassment") -> str:
        r = await self.report(reporter, subject, category)
        assert r.status_code == 201, r.text
        await self.staff("mod0", AdminRole.MODERATOR)
        rows = await sql(
            self,
            "SELECT id FROM moderation_cases WHERE subject_account_id = :s AND category = :c"
            " ORDER BY created_at DESC LIMIT 1",
            s=subject.id,
            c=category,
        )
        return str(rows[0].id)


@pytest.fixture
def mh(make_harness: HarnessFactory, tmp_path: Path) -> Harness:  # noqa: F811
    return make_harness(
        media_root=tmp_path / "media",
        photo_maintenance_interval_seconds=0,
        photo_uploads_per_hour=1000,
        matchmaking_generation_interval_seconds=0,
        access_token_ttl_seconds=3600,
    )


@pytest.fixture
def world(mh: Harness) -> World:
    resolver = FakeResolver()
    for kind in FakeResolver.kinds:
        mh.app.state.safety.resolvers[kind] = resolver
    return World(mh, resolver)


@pytest.fixture(autouse=True)
def reset_publication_policy() -> Callable[[], None]:
    configure_publication_policy("post_review")
    return lambda: configure_publication_policy("post_review")


async def sql(world: World, statement: str, **params: Any) -> list[Any]:
    """Run a statement against the test database (commits; for set-up and assertions)."""
    import sqlalchemy as sa

    async with world.h.app.state.sessionmaker() as session:
        result = await session.execute(sa.text(statement), params)
        rows = list(result.all()) if result.returns_rows else []
        await session.commit()
        return rows


A = "/api/v1/admin"
JUSTIFICATION = "Justificación interna de prueba"
_RESOLVED = ("resolved_no_violation", "resolved_actioned")


@dataclass
class Case:
    id: str
    subject: User
    reporter: User
    mod: User

    async def detail(self, who: User | None = None) -> dict[str, Any]:
        r = await (who or self.mod).get(f"{A}/cases/{self.id}")
        assert r.status_code == 200, r.text
        body: dict[str, Any] = r.json()
        return body

    async def version(self) -> int:
        return int((await self.detail())["case"]["version"])

    async def assign_me(self) -> None:
        r = await self.mod.post(f"{A}/cases/{self.id}/assign", {"assignee": "me"})
        assert r.status_code == 200, r.text

    async def act(self, who: User | None = None, **body: Any) -> Any:
        payload = {
            "reasonCode": "harassment",
            "expectedVersion": await self.version(),
            "confirm": True,
            "justification": JUSTIFICATION,
            **body,
        }
        return await (who or self.mod).post(f"{A}/cases/{self.id}/actions", payload)

    async def transition(self, to: str, who: User | None = None, **extra: Any) -> Any:
        return await (who or self.mod).post(
            f"{A}/cases/{self.id}/transition",
            {
                "to": to,
                "expectedVersion": await self.version(),
                **({"resolutionJustification": JUSTIFICATION} if to in _RESOLVED else {}),
                **extra,
            },
        )


async def make_case(
    world: World, category: str = "harassment", *, assigned: bool = True, tag: str = ""
) -> Case:
    reporter = await world.user(f"reporter{tag}")
    subject = await world.user(f"subject{tag}")
    mod = await world.staff("mod0", AdminRole.MODERATOR)
    case_id = await world.open_case(reporter, subject, category)
    case = Case(case_id, subject, reporter, mod)
    if assigned:
        await case.assign_me()
    return case
