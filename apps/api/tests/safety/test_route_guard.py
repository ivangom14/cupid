"""`member(capability)`: a suspended account only reaches account/safety routes; a restricted one
loses exactly its capability. The answers describe the caller's OWN state."""

import uuid
from typing import Any

import pytest

from tests.connections.factory import api_pair
from tests.matchmaking.helpers import ApiUser, Bed

pytestmark = pytest.mark.db


async def _measure(bed: Bed, who: ApiUser, kind: str) -> None:
    """A measure written straight to the table, so the existing token stays valid (a real
    suspension also revokes the sessions: tested in test_restrictions)."""
    await bed.sql(
        "INSERT INTO account_restrictions (id, account_id, kind, status, starts_at, policy_version)"
        " VALUES (gen_random_uuid(), :a, :k, 'active', :s, 'saf-1')",
        a=who.id,
        k=kind,
        s=bed.now,
    )


async def _call(bed: Bed, who: ApiUser, method: str, path: str, body: Any = None) -> Any:
    return await bed.h.client.request(method, f"/api/v1{path}", json=body, headers=who.headers())


async def test_suspended_account_is_refused_everywhere_except_safety_and_account(bed: Bed) -> None:
    ana, _ben, opp = await api_pair(bed)
    await _measure(bed, ana, "suspension")
    refused = [
        ("GET", "/me/profile", None),
        ("PATCH", "/me/profile", {"about": {"bio": "hola"}}),
        ("PUT", "/me/preferences", None),
        ("PUT", "/me/roles", {"cupid": True, "seeking": True}),
        ("GET", "/me/photos", None),
        ("POST", "/cupid/assignments", {"want": 1}),
        ("GET", "/cupid/assignments", None),
        ("GET", "/cupid/activity", None),
        ("GET", "/cupid/impact", None),
        ("GET", "/recommendations", None),
        ("GET", f"/recommendations/{opp.rec[ana.id]}", None),
        (
            "POST",
            f"/recommendations/{opp.rec[ana.id]}/decision",
            {"decision": "interested", "operationId": str(uuid.uuid4())},
        ),
        ("GET", "/matches", None),
    ]
    for method, path, body in refused:
        r = await _call(bed, ana, method, path, body)
        assert r.status_code in (403, 422), (method, path, r.status_code)
        if r.status_code == 403:
            assert r.json()["code"] == "account_suspended", (method, path, r.text)
    # Still open: the safety routes, her own measures state and the account itself.
    status = await _call(bed, ana, "GET", "/safety/status")
    assert status.status_code == 200
    assert status.json()["suspended"] is True
    assert status.json()["restricted"] == ["discover", "evaluate", "contact", "publish"] or set(
        status.json()["restricted"]
    ) == {"discover", "evaluate", "contact", "publish"}
    assert (await _call(bed, ana, "GET", "/safety/blocks")).status_code == 200
    assert (await _call(bed, ana, "GET", "/safety/center")).status_code == 200
    made = await _call(
        bed,
        ana,
        "POST",
        "/safety/blocks",
        {
            "target": {"kind": "recommendation", "id": str(opp.rec[ana.id])},
            "operationId": str(uuid.uuid4()),
        },
    )
    assert made.status_code == 201  # a suspended person can still block
    assert (await _call(bed, ana, "GET", "/account")).status_code == 200


async def test_publish_restriction_blocks_public_content_only(bed: Bed) -> None:
    ana, _ben, _opp = await api_pair(bed)
    await _measure(bed, ana, "publish")
    r = await _call(bed, ana, "PATCH", "/me/profile", {"about": {"bio": "Nuevo texto"}})
    assert r.status_code == 403 and r.json()["code"] == "capability_restricted"
    r = await _call(
        bed,
        ana,
        "POST",
        "/me/photos/uploads",
        {"clientUploadId": str(uuid.uuid4()), "mimeType": "image/webp", "byteSize": 1000},
    )
    assert r.status_code == 403 and r.json()["code"] == "capability_restricted"
    # Reading, the private settings and everything else keep working.
    assert (await _call(bed, ana, "GET", "/me/profile")).status_code == 200
    assert (await _call(bed, ana, "GET", "/me/photos")).status_code == 200
    assert (await _call(bed, ana, "GET", "/recommendations")).status_code == 200
    assert (await _call(bed, ana, "GET", "/safety/status")).json()["restricted"] == ["publish"]


async def test_contact_restriction_stops_decisions_but_not_reading_or_ending(bed: Bed) -> None:
    ana, _ben, opp = await api_pair(bed)
    await _measure(bed, ana, "contact")
    r = await _call(
        bed,
        ana,
        "POST",
        f"/recommendations/{opp.rec[ana.id]}/decision",
        {"decision": "declined", "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 403 and r.json()["code"] == "capability_restricted"
    assert (await _call(bed, ana, "GET", "/matches")).status_code == 200
    assert (await _call(bed, ana, "GET", "/cupid/impact")).status_code in (200, 403)


async def test_evaluate_restriction_leaves_the_seeker_side_alone(bed: Bed) -> None:
    ana, _ben, _opp = await api_pair(bed)
    await _measure(bed, ana, "evaluate")
    r = await _call(bed, ana, "POST", "/cupid/assignments", {"want": 1})
    assert r.status_code == 403 and r.json()["code"] == "capability_restricted"
    assert (await _call(bed, ana, "GET", "/recommendations")).status_code == 200
    assert (await _call(bed, ana, "GET", "/me/profile")).status_code == 200


async def test_status_of_an_unrestricted_person_and_the_centre(bed: Bed) -> None:
    ana, _ben, _opp = await api_pair(bed)
    assert (await _call(bed, ana, "GET", "/safety/status")).json() == {
        "suspended": False,
        "restricted": [],
        "policyVersion": "saf-1",
    }
    center = (await _call(bed, ana, "GET", "/safety/center")).json()
    assert center["draft"] is True and center["draftNotice"]
    assert [n["id"] for n in center["norms"]][:1] == ["respect"]
    emergencies = [h for h in center["helpLines"] if h["emergency"]]
    assert emergencies and emergencies[0]["phone"] == "112"
    anonymous = await bed.h.client.get("/api/v1/safety/center")
    assert anonymous.status_code == 401
