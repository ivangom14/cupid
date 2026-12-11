"""Profiles API harness: real PostgreSQL, real identity flows, a fake photos directory.

Reuses the identity fixtures (`h`, `make_harness`, migrated database, truncation).
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.profiles.application.ports import PhotoRef
from tests.identity.conftest import (  # noqa: F401  (fixtures are registered by import)
    Harness,
    HarnessFactory,
    clean_tables,
    h,
    make_harness,
    migrated_database,
)

P = "/api/v1/me"
CONSENT = {"kind": "sensitive_profile_data", "version": "2026-12-dev"}


@dataclass
class FakePhotos:
    """Stands in for the photos module (contract §7): counts and summaries are set by the test."""

    ready: dict[UUID, int] = field(default_factory=dict)

    async def count_ready(self, session: AsyncSession, account_id: UUID) -> int:
        return self.ready.get(account_id, 0)

    async def summaries(
        self, session: AsyncSession, account_id: UUID, now: datetime
    ) -> list[PhotoRef]:
        return [
            PhotoRef(uuid4(), i, 800, 1000, f"/api/v1/media/photos/p{i}/full?sig=x", None)
            for i in range(self.ready.get(account_id, 0))
        ]


@dataclass
class User:
    h: Harness
    token: str
    id: str
    email: str

    async def get(self, path: str) -> Any:
        return await self.h.get(f"{P}{path}", token=self.token)

    async def patch(self, body: Any) -> Any:
        return await self.h.client.patch(
            f"{P}/profile", json=body, headers={"Authorization": f"Bearer {self.token}"}
        )

    async def put(self, path: str, body: Any) -> Any:
        return await self.h.put(f"{P}{path}", body, token=self.token)

    async def delete(self, path: str) -> Any:
        return await self.h.delete(f"{P}{path}", token=self.token)

    async def consent(self, granted: bool = True) -> Any:
        return await self.h.put(
            "/api/v1/account/consents",
            {"decisions": [{**CONSENT, "granted": granted}]},
            token=self.token,
        )

    def photos(self, count: int) -> None:
        directory = self.h.app.state.profile_photos
        assert isinstance(directory, FakePhotos)
        directory.ready[UUID(self.id)] = count


@pytest.fixture
def photos(h: Harness) -> FakePhotos:  # noqa: F811
    fake = FakePhotos()
    h.app.state.profile_photos = fake
    return fake


async def make_user(h: Harness, email: str = "ana@example.com") -> User:  # noqa: F811
    if not isinstance(getattr(h.app.state, "profile_photos", None), FakePhotos):
        h.app.state.profile_photos = FakePhotos()
    result = await h.ready_user(email)
    return User(h, result["tokens"]["accessToken"], result["account"]["id"], email)


@pytest.fixture
async def user(h: Harness, photos: FakePhotos) -> User:  # noqa: F811
    return await make_user(h)


@pytest.fixture
async def consenting(user: User) -> User:
    assert (await user.consent()).status_code == 200
    return user


MADRID = "28079"
BASICS = {"firstName": "Ana", "cityId": MADRID, "gender": "woman"}
ABOUT = {
    "bio": "Me gusta caminar.",
    "occupation": "Diseñadora",
    "interests": ["running", "books", "wine"],
    "lifestyle": ["early_bird"],
    "traits": ["curiosity"],
}
PREFS = {
    "genders": ["man"],
    "anyGender": False,
    "ageMin": 25,
    "ageMax": 40,
    "maxDistanceKm": 50,
}
