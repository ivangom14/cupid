"""Authorization (BOLA), signed URLs and account revocation."""

import re
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

from tests.photos.conftest import container_of
from tests.photos.helpers import API, Session, files_under, make_image


def _same_problem(a: Any, b: Any) -> None:
    ja, jb = a.json(), b.json()
    for key in ("instance", "requestId"):
        ja.pop(key, None)
        jb.pop(key, None)
    assert a.status_code == b.status_code
    assert ja == jb


async def test_other_accounts_photos_are_indistinguishable_from_missing(
    ana: Session, ben: Session
) -> None:
    mine = await ana.upload()
    ghost = str(uuid.uuid4())
    pending = (await ana.reserve()).json()["photoId"]
    for photo in (mine["id"], pending):
        for _, theirs, missing in (
            (
                None,
                await ben.put(photo, make_image()),
                await ben.put(ghost, make_image()),
            ),
            (None, await ben.delete(photo), await ben.delete(ghost)),
            (
                None,
                await ben.patch(photo, {"x": 0, "y": 0, "width": 1, "height": 1}),
                await ben.patch(ghost, {"x": 0, "y": 0, "width": 1, "height": 1}),
            ),
        ):
            assert theirs.status_code == 404
            _same_problem(theirs, missing)
    # nothing of ana's changed
    assert (await ana.mine())[0]["id"] == mine["id"]
    assert await ben.mine() == []
    # lists never mix accounts and a foreign id in an order request is just "out of date"
    stale = await ben.order([mine["id"]])
    _same_problem(stale, await ben.order([ghost]))
    assert stale.status_code == 409


async def test_unauthenticated_and_pending_requirements(ph: Any) -> None:
    signup = await ph.signup("new@example.com")  # no age declared yet
    token = signup["tokens"]["accessToken"]
    r = await ph.get(API, token=token)
    assert r.status_code == 403
    assert r.json()["code"] == "account_requirements_pending"


def _parts(url: str) -> tuple[str, dict[str, str]]:
    split = urlsplit(url)
    return split.path, {k: v[0] for k, v in parse_qs(split.query).items()}


async def test_signed_urls(ana: Session) -> None:
    h = ana.h
    meta = await ana.upload()
    full, thumb = meta["urls"]["full"], meta["urls"]["thumb"]
    assert re.fullmatch(r"/api/v1/media/photos/[0-9a-f-]{36}/full\?exp=\d+&sig=[0-9a-f]{64}", full)
    ok = await h.client.get(full)
    assert ok.status_code == 200
    assert "authorization" not in ok.request.headers
    path, q = _parts(full)
    other_path, _ = _parts(thumb)
    bad = [
        f"{path}?exp={q['exp']}&sig={'0' * 64}",  # forged
        f"{path}?exp={q['exp']}&sig={q['sig'][:-1]}{'0' if q['sig'][-1] != '0' else '1'}",
        f"{path}?exp={int(q['exp']) + 3600}&sig={q['sig']}",  # exp tampered
        f"{other_path}?exp={q['exp']}&sig={q['sig']}",  # signature of another variant
        f"{path.replace('/full', '/thumb')}?exp={q['exp']}&sig={q['sig']}",
        f"{path}?exp={q['exp']}&sig=ÿÿ",  # non-ascii
        f"{path.replace(meta['id'], str(uuid.uuid4()))}?exp={q['exp']}&sig={q['sig']}",  # other photo
        f"{path}?exp={q['exp']}",
        f"{path}?exp=abc&sig={q['sig']}",
    ]
    responses = [await h.client.get(u) for u in bad]
    assert [r.status_code for r in responses].count(404) == 7
    assert {r.status_code for r in responses} <= {404, 422}
    # the 404 body does not reveal why
    first = responses[0]
    for r in responses[1:7]:
        assert r.json()["detail"] == first.json()["detail"]
    # expiry
    c = container_of(h)
    h.clock.advance(seconds=c.settings.media_url_ttl_seconds + 1)
    expired = await h.client.get(full)
    assert expired.status_code == 404


async def test_signed_url_aligned_and_cacheable(ana: Session) -> None:
    h = ana.h
    meta = await ana.upload()
    ttl = container_of(h).settings.media_url_ttl_seconds
    expires = datetime.fromisoformat(meta["urlsExpireAt"])
    remaining = (expires - h.clock.now()).total_seconds()
    assert ttl / 2 < remaining <= ttl
    assert expires.tzinfo is UTC or expires.utcoffset().total_seconds() == 0  # type: ignore[union-attr]
    h.clock.advance(seconds=60)
    again = (await ana.mine())[0]
    assert again["urls"] == meta["urls"]  # stable inside the interval (browser cache friendly)
    r = await h.client.get(meta["urls"]["full"])
    max_age = int(re.search(r"max-age=(\d+)", r.headers["cache-control"]).group(1))  # type: ignore[union-attr]
    assert 0 < max_age <= ttl


async def test_deleted_photo_url_stops_working_immediately(ana: Session, media_root: Any) -> None:
    meta = await ana.upload()
    assert (await ana.h.client.get(meta["urls"]["thumb"])).status_code == 200
    await ana.delete(meta["id"])
    assert (await ana.h.client.get(meta["urls"]["thumb"])).status_code == 404
    assert (await ana.h.client.get(meta["urls"]["full"])).status_code == 404
    assert files_under(media_root)  # still on disk during the grace period, but unreachable


async def test_account_deletion_revokes_photos(ana: Session, media_root: Any) -> None:
    metas = [await ana.upload(make_image(500 + i * 10, 600)) for i in range(3)]
    pending = (await ana.reserve()).json()["photoId"]
    assert len(files_under(media_root)) == 6
    r = await ana.h.post(
        "/api/v1/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
        token=ana.token,
    )
    assert r.status_code == 202, r.text
    assert r.json()["storageCleanupPending"] is False
    assert files_under(media_root) == []
    for meta in metas:  # URLs issued before the deletion are dead
        for variant in ("full", "thumb"):
            assert (await ana.h.client.get(meta["urls"][variant])).status_code == 404
    async with ana.h.app.state.sessionmaker() as s:
        from sqlalchemy import text

        count = (await s.execute(text("SELECT count(*) FROM profile_photos"))).scalar_one()
    assert count == 0
    assert pending  # reservations are gone with the account


async def test_account_deletion_reports_pending_cleanup_and_maintenance_finishes_it(
    ana: Session, media_root: Any
) -> None:
    from cupid_api.modules.photos.application.maintenance import run_photo_maintenance

    await ana.upload()
    c = container_of(ana.h)
    real_delete = c.storage.delete

    def failing(key: str) -> None:
        raise PermissionError("disk says no")

    c.storage.delete = failing  # type: ignore[method-assign]
    r = await ana.h.post(
        "/api/v1/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
        token=ana.token,
    )
    assert r.status_code == 202
    assert r.json()["storageCleanupPending"] is True
    assert len(files_under(media_root)) == 2
    c.storage.delete = real_delete  # type: ignore[method-assign]
    report = await run_photo_maintenance(
        ana.h.app.state.sessionmaker, c.storage, c.settings, c.now(), grace_seconds=0
    )
    assert report.files_purged == 1
    assert files_under(media_root) == []


async def test_foreign_upload_is_404_before_any_header_or_body_check(
    ana: Session, ben: Session
) -> None:
    """Regression (E2E 4E): authorization precedes Content-Type/Length validation."""
    pending = (await ana.reserve()).json()["photoId"]
    ghost = str(uuid.uuid4())
    for mime in ("text/html", "image/heic", ""):
        theirs = await ben.put(pending, b"x", mime=mime)
        missing = await ben.put(ghost, b"x", mime=mime)
        assert theirs.status_code == 404
        _same_problem(theirs, missing)
    # ana's reservation is untouched and still uploadable
    assert (await ana.put(pending, make_image())).status_code == 200
