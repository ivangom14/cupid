"""The candidate index follows the REAL API (hub listeners inside the producers' transactions)
and the identity lifecycle (consent withdrawal, account deletion). No private data in the API."""

import uuid
from dataclasses import dataclass
from typing import Any

import pytest

from tests.matchmaking.helpers import Bed
from tests.photos.helpers import Session as PhotoSession

pytestmark = pytest.mark.db

CONSENT = {"kind": "sensitive_profile_data", "version": "2026-12-dev"}


@dataclass
class Real:
    bed: Bed
    token: str
    id: uuid.UUID
    photo_id: str = ""

    def h(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    async def put(self, path: str, body: object) -> object:
        r = await self.bed.h.client.put(f"/api/v1{path}", json=body, headers=self.h())
        assert r.status_code == 200, (path, r.text)
        return r

    async def patch(self, body: object) -> object:
        r = await self.bed.h.client.patch("/api/v1/me/profile", json=body, headers=self.h())
        assert r.status_code == 200, r.text
        return r

    async def indexed(self) -> bool:
        return bool(
            await self.bed.scalar(
                "SELECT count(*) FROM matchmaking_candidates WHERE account_id = :a", a=self.id
            )
        )

    async def row(self) -> Any:
        return (
            await self.bed.sql(
                "SELECT * FROM matchmaking_candidates WHERE account_id = :a", a=self.id
            )
        )[0]


async def real(
    bed: Bed,
    email: str,
    name: str,
    gender: str,
    seeks: str,
    *,
    steps_until: str = "all",
    age: tuple[int, int] = (25, 45),
) -> Real:
    result = await bed.h.ready_user(email)  # born 1990-05-17, age declared
    user = Real(bed, result["tokens"]["accessToken"], uuid.UUID(result["account"]["id"]))
    r = await bed.h.put(
        "/api/v1/account/consents", {"decisions": [{**CONSENT, "granted": True}]}, token=user.token
    )
    assert r.status_code == 200, r.text
    await user.patch(
        {
            "basics": {"firstName": name, "cityId": "28079", "gender": gender},
            "about": {"bio": "Hola", "interests": ["sport", "reading"]},
        }
    )
    await user.put("/me/roles", {"cupid": True, "seeking": True})
    if steps_until == "roles":
        return user
    await user.put(
        "/me/preferences",
        {
            "genders": [seeks],
            "anyGender": False,
            "ageMin": age[0],
            "ageMax": age[1],
            "maxDistanceKm": 50,
        },
    )
    if steps_until == "preferences":
        return user
    meta = await PhotoSession(bed.h, user.token).upload()
    user.photo_id = meta["id"]
    return user


async def test_the_index_follows_every_step_of_the_api(bed: Bed) -> None:
    ana = await real(bed, "ana@example.com", "Ana", "woman", "man", steps_until="preferences")
    assert not await ana.indexed()  # no photo yet: incomplete
    meta = await PhotoSession(bed.h, ana.token).upload()
    ana.photo_id = meta["id"]
    assert await ana.indexed()  # the photo completes the profile: indexed in the SAME request
    row = await ana.row()
    assert (row.gender, row.accepted_genders, row.preferences_version) == ("woman", ["man"], 1)
    assert row.interests == ["reading", "sport"]

    await ana.put(
        "/me/preferences",
        {
            "genders": ["man", "nonbinary"],
            "anyGender": False,
            "ageMin": 30,
            "ageMax": 50,
            "maxDistanceKm": 25,
        },
    )
    row = await ana.row()
    assert (row.age_min, row.age_max, row.max_distance_km, row.preferences_version) == (
        30,
        50,
        25,
        2,
    )
    assert sorted(row.accepted_genders) == ["man", "nonbinary"]

    await ana.patch({"about": {"bio": "Hola", "interests": ["plans"]}})
    assert (await ana.row()).interests == ["plans"]

    await ana.put("/me/roles", {"cupid": True, "seeking": False})
    assert not await ana.indexed()  # Cupid only
    await ana.put("/me/roles", {"cupid": True, "seeking": True})
    assert await ana.indexed()

    r = await bed.h.delete(f"/api/v1/me/photos/{ana.photo_id}", token=ana.token)
    assert r.status_code == 204
    assert not await ana.indexed()  # no photo left: not visible any more


async def test_withdrawing_consent_removes_the_person_and_invalidates_pairs(bed: Bed) -> None:
    ana = await real(bed, "ana@example.com", "Ana", "woman", "man")
    ben = await real(bed, "ben@example.com", "Ben", "man", "woman")
    await bed.generate()
    pair = await bed.pair_status(ana.id, ben.id)
    assert pair is not None and pair.status == "active"
    r = await bed.h.put(
        "/api/v1/account/consents", {"decisions": [{**CONSENT, "granted": False}]}, token=ana.token
    )
    assert r.status_code == 200, r.text
    assert not await ana.indexed()
    pair = await bed.pair_status(ana.id, ben.id)
    assert pair.status == "invalidated" and pair.invalid_reason == "not_visible"
    assert (
        await bed.scalar(
            "SELECT active_pair_count FROM matchmaking_candidates WHERE account_id = :a", a=ben.id
        )
        == 0
    )


async def test_a_preference_change_through_the_api_invalidates_in_the_same_request(
    bed: Bed,
) -> None:
    ana = await real(bed, "ana@example.com", "Ana", "woman", "man")
    ben = await real(bed, "ben@example.com", "Ben", "man", "woman")  # both are 36
    await bed.generate()
    assert (await bed.pair_status(ana.id, ben.id)).status == "active"
    await ana.put(
        "/me/preferences",
        {"genders": ["man"], "anyGender": False, "ageMin": 18, "ageMax": 30, "maxDistanceKm": 50},
    )
    pair = await bed.pair_status(ana.id, ben.id)
    assert pair.status == "invalidated" and pair.invalid_reason == "age_rejected_by_first"
    await ana.put(
        "/me/preferences",
        {"genders": ["man"], "anyGender": False, "ageMin": 18, "ageMax": 40, "maxDistanceKm": 50},
    )
    again = await bed.pair_status(ana.id, ben.id)
    assert again.status == "active" and again.revision == 2


async def test_account_deletion_removes_the_person_pairs_and_the_cupids_assignments(
    bed: Bed,
) -> None:
    ana = await real(bed, "ana@example.com", "Ana", "woman", "man")
    ben = await real(bed, "ben@example.com", "Ben", "man", "woman")
    await bed.generate()
    cupid = await bed.api_user("cupido@example.com")
    assert len((await cupid.request(1)).json()["items"]) == 1
    # The Cupid deletes their account: their open assignment is withdrawn and the plaza returned.
    r = await bed.h.post(
        "/api/v1/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
        token=cupid.token,
    )
    assert r.status_code == 202, r.text
    assert await bed.assignments(cupid.id) == []  # erased, not just withdrawn (D3-01)
    assert await bed.scalar("SELECT assigned_count FROM matchmaking_pairs") == 0
    # A member of pairs deletes their account: removed from the index, their pairs erased.
    r = await bed.h.post(
        "/api/v1/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
        token=ana.token,
    )
    assert r.status_code == 202, r.text
    assert not await ana.indexed()
    assert await bed.pair_status(ana.id, ben.id) is None  # erased with the account (Phase 5 D3-01)
    assert (
        await bed.scalar(
            "SELECT count(*) FROM matchmaking_exposure WHERE account_id = :a", a=ana.id
        )
        == 0
    )
