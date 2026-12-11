"""Phase 4 review (D): account deletion completeness, consent lifecycle, logs without PII."""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from tests.identity.conftest import PASSWORD
from tests.security.phase4.conftest import ME, Session, bearer, consent, sql, stored_files

from .test_profiles_security import PREFS, seed

PROFILE_TABLES = (
    "profiles",
    "profile_interests",
    "profile_lifestyle",
    "profile_traits",
    "profile_prompts",
    "search_preferences",
    "onboarding_drafts",
    "profile_photos",
)


async def _populate(ana: Session) -> list[dict[str, Any]]:
    await seed(ana)
    r = await ana.h.client.patch(
        f"{ME}/profile",
        json={"prompts": [{"questionId": "sunday", "answer": "PROMPT-MARKER"}]},
        headers=bearer(ana.token),
    )
    assert r.status_code == 200, r.text
    await ana.h.put(
        f"{ME}/onboarding-draft",
        {"step": "about", "values": {"bio": "DRAFT-MARKER", "gender": "woman"}},
        token=ana.token,
    )
    return [await ana.upload() for _ in range(3)]


async def test_account_deletion_removes_every_trace(
    ana: Session, ben: Session, media_root: Path
) -> None:
    photos = await _populate(ana)
    keep = await ben.upload()
    await ben.h.client.patch(
        f"{ME}/profile", json={"basics": {"firstName": "Ben"}}, headers=bearer(ben.token)
    )
    pending = (await ana.reserve()).json()  # an open reservation too
    r = await ana.h.post(
        "/api/v1/account/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=ana.token
    )
    assert r.status_code == 202 and r.json()["storageCleanupPending"] is False
    ana_id = None
    for table in PROFILE_TABLES:
        left = await sql(
            f"SELECT count(*) FROM {table} WHERE account_id NOT IN (SELECT account_id FROM profiles WHERE first_name = 'Ben') AND account_id NOT IN (SELECT account_id FROM profile_photos WHERE id = :k)",
            k=keep["id"],
        )
        assert left == [(0,)], table
    assert (await sql("SELECT count(*) FROM profile_photos")) == [(1,)]
    # Files: only ben's two variants remain.
    files = stored_files(media_root)
    assert len(files) == 2, files
    # Old signed URLs, old token and the open reservation are all dead.
    for p in photos:
        assert (await ana.h.get(p["urls"]["full"])).status_code == 404
    assert (await ana.h.get(f"{ME}/profile", token=ana.token)).status_code == 401
    assert (await ana.put(pending["photoId"], b"x")).status_code == 401
    assert (await ben.h.get(keep["urls"]["full"])).status_code == 200
    assert ana_id is None
    # Nothing typed by the user is left anywhere in the database (text search over all columns).
    for marker in ("PROMPT-MARKER", "DRAFT-MARKER", "BIO-MARKER-77"):
        rows = await sql(
            "SELECT t.table_name FROM information_schema.tables t WHERE t.table_schema='public'"
        )
        for (table,) in rows:
            hits = await sql(
                f'SELECT count(*) FROM "{table}" x WHERE x::text LIKE :m', m=f"%{marker}%"
            )
            assert hits == [(0,)], (table, marker)


async def test_deleted_account_keeps_no_profile_data_in_accounts(ana: Session) -> None:
    await _populate(ana)
    await ana.h.post(
        "/api/v1/account/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=ana.token
    )
    dump = await sql("SELECT x::text FROM accounts x")
    text_dump = " ".join(row[0] for row in dump)
    for needle in ("ana@example.com", "Zoe", "1990-05-17"):
        assert needle not in text_dump, needle


async def test_consent_withdrawal_then_regrant_does_not_resurrect_data(ana: Session) -> None:
    await seed(ana)
    assert (await consent(ana.h, ana.token, granted=False)).status_code == 200
    assert (await consent(ana.h, ana.token, granted=True)).status_code == 200
    me = (await ana.h.get(f"{ME}/profile", token=ana.token)).json()
    assert me["basics"]["gender"] is None and me["preferences"] is None
    assert me["roles"]["seeking"] is False
    assert (await ana.h.put(f"{ME}/preferences", PREFS, token=ana.token)).status_code == 200


async def test_roles_only_change_through_the_authenticated_owner(
    ana: Session, ben: Session
) -> None:
    await seed(ana)
    r = await ben.h.put(f"{ME}/roles", {"cupid": True, "seeking": True}, token=ben.token)
    assert r.status_code == 403  # ben has not consented
    ana_roles = (await ana.h.get(f"{ME}/profile", token=ana.token)).json()["roles"]
    assert ana_roles == {"cupid": True, "seeking": True}
    # Withdrawal flips the role off without the user touching it, and says so in eligibility.
    await consent(ana.h, ana.token, granted=False)
    me = (await ana.h.get(f"{ME}/profile", token=ana.token)).json()
    assert me["roles"]["seeking"] is False and me["eligibility"]["visible"] is False


async def test_normal_flows_log_no_personal_data(
    ana: Session, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    photos = await _populate(ana)
    for p in photos:
        await ana.h.get(p["urls"]["thumb"])
    await ana.put(photos[0]["id"], b"not an image")  # 4xx path
    await ana.h.client.patch(
        f"{ME}/profile", json={"basics": {"firstName": 5}}, headers=bearer(ana.token)
    )
    await ana.h.get(f"{ME}/profile/preview", token=ana.token)
    storage_keys = [k for (k,) in await sql("SELECT storage_key FROM profile_photos")]
    sigs = [p["urls"]["full"].split("sig=")[1] for p in photos]
    secrets = [
        "Zoe",
        "BIO-MARKER-77",
        "PROMPT-MARKER",
        "DRAFT-MARKER",
        "1990-05-17",
        "ana@example.com",
        "28079",
        ana.token,
        *storage_keys,
        *sigs,
    ]
    log = caplog.text
    for secret in secrets:
        assert secret not in log, secret


async def test_upload_racing_account_deletion_leaves_no_files(
    ana: Session, media_root: Path
) -> None:
    from tests.photos.helpers import make_image

    data = make_image(2000, 2500)
    r = await ana.reserve(size=len(data))
    pid = r.json()["photoId"]
    put, gone = await asyncio.gather(
        ana.put(pid, data),
        ana.h.post(
            "/api/v1/account/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=ana.token
        ),
    )
    assert gone.status_code == 202
    assert put.status_code in (200, 401, 404, 409)
    await asyncio.sleep(0.3)
    assert stored_files(media_root) == []
    assert (await sql("SELECT count(*) FROM profile_photos WHERE status = 'ready'")) == [(0,)]
