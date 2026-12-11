"""Reservation, idempotence, the limit of 6 under concurrency, replace, order, crop, delete."""

import asyncio
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import text

from tests.identity.conftest import Harness
from tests.photos.conftest import container_of
from tests.photos.helpers import JPEG, Session, files_under, make_image


async def _rows(h: Harness, where: str = "true") -> list[Any]:
    async with h.app.state.sessionmaker() as s:
        result = await s.execute(
            text(
                "SELECT id, status, position, replaces_photo_id, failure_code FROM profile_photos"
                f" WHERE {where} ORDER BY created_at"
            )
        )
        return list(result.all())


async def test_reservation_is_idempotent(ana: Session) -> None:
    cid = uuid.uuid4()
    first = await ana.reserve(client_id=cid)
    again = await ana.reserve(client_id=cid)
    assert first.status_code == 201
    assert again.status_code == 200
    assert first.json()["photoId"] == again.json()["photoId"]
    assert first.json()["status"] == "pending_upload"
    assert first.json()["uploadPath"] == f"/api/v1/me/photos/{first.json()['photoId']}/content"
    assert first.json()["photo"] is None
    # a finished upload replays as the ready photo
    done = await ana.put(first.json()["photoId"], make_image())
    assert done.status_code == 200
    replay = await ana.reserve(client_id=cid)
    assert replay.json()["status"] == "ready"
    assert replay.json()["photo"]["id"] == done.json()["id"]
    # PUT again on a ready photo is idempotent too
    twice = await ana.put(first.json()["photoId"], make_image())
    assert twice.status_code == 200
    assert twice.json()["id"] == done.json()["id"]
    assert len(await _rows(ana.h)) == 1


async def test_limit_of_six_holds_under_concurrent_reservations(ana: Session) -> None:
    results = await asyncio.gather(*(ana.reserve() for _ in range(14)))
    codes = sorted(r.status_code for r in results)
    assert codes == [201] * 6 + [409] * 8
    assert {r.json()["code"] for r in results if r.status_code == 409} == {"photo_limit_reached"}
    assert len(await _rows(ana.h, "status = 'pending_upload'")) == 6


async def test_limit_of_six_holds_under_concurrent_full_uploads(ana: Session) -> None:
    data = make_image(500, 600)

    async def attempt() -> int:
        r = await ana.reserve(size=len(data))
        if r.status_code != 201:
            return int(r.status_code)
        status: int = (await ana.put(r.json()["photoId"], data)).status_code
        return status

    outcomes = await asyncio.gather(*(attempt() for _ in range(10)))
    assert sorted(outcomes) == [200] * 6 + [409] * 4
    photos = await ana.mine()
    assert [p["position"] for p in photos] == [0, 1, 2, 3, 4, 5]
    assert len(await _rows(ana.h, "status = 'ready'")) == 6


async def test_seventh_photo_is_refused_and_delete_frees_a_slot(ana: Session) -> None:
    metas = [await ana.upload() for _ in range(6)]
    assert (await ana.reserve()).status_code == 409
    assert (await ana.delete(metas[2]["id"])).status_code == 204
    assert (await ana.reserve()).status_code == 201


async def test_failed_upload_can_be_retried_and_cancelled(ana: Session, media_root: Any) -> None:
    r = await ana.reserve()
    pid = r.json()["photoId"]
    bad = await ana.put(pid, b"\xff\xd8\xff" + b"garbage" * 100)
    assert bad.status_code == 422
    assert [row.status for row in await _rows(ana.h)] == ["failed"]
    assert files_under(media_root) == []
    again = await ana.put(pid, make_image())
    assert again.status_code == 200
    # cancel a pending reservation
    pending = (await ana.reserve()).json()["photoId"]
    assert (await ana.delete(pending)).status_code == 204
    done = await ana.put(pending, make_image())
    assert done.status_code == 409
    assert done.json()["code"] == "upload_not_pending"
    assert len(await ana.mine()) == 1


async def test_failed_retry_respects_the_limit(ana: Session) -> None:
    r = await ana.reserve()
    pid = r.json()["photoId"]
    assert (await ana.put(pid, b"not an image")).status_code == 422
    for _ in range(6):  # the failed one does not hold a slot, so six others fit
        assert (await ana.reserve()).status_code == 201
    retry = await ana.put(pid, make_image())
    assert retry.status_code == 409
    assert retry.json()["code"] == "photo_limit_reached"


async def test_delete_recompacts_positions_and_hides_files(ana: Session) -> None:
    metas = [await ana.upload(make_image(500 + i * 10, 600)) for i in range(4)]
    assert (await ana.delete(metas[1]["id"])).status_code == 204
    photos = await ana.mine()
    assert [p["id"] for p in photos] == [metas[0]["id"], metas[2]["id"], metas[3]["id"]]
    assert [p["position"] for p in photos] == [0, 1, 2]
    assert (await ana.delete(metas[1]["id"])).status_code == 404  # already gone
    assert (await ana.h.client.get(metas[1]["urls"]["full"])).status_code == 404


async def test_reorder_is_an_exact_permutation(ana: Session) -> None:
    metas = [await ana.upload(make_image(500 + i * 10, 600)) for i in range(4)]
    ids = [m["id"] for m in metas]
    new = [ids[3], ids[0], ids[2], ids[1]]
    r = await ana.order(new)
    assert r.status_code == 200
    assert [p["id"] for p in r.json()] == new
    assert [p["position"] for p in r.json()] == [0, 1, 2, 3]
    assert [p["id"] for p in await ana.mine()] == new  # the first one is the main photo
    # stale lists: missing, extra, unknown
    assert (await ana.order(new[:3])).status_code == 409
    assert (await ana.order([*new, str(uuid.uuid4())])).status_code == 409
    dup = await ana.order([new[0], new[0], new[1], new[2]])
    assert dup.status_code == 422
    assert dup.json()["errors"] == [{"field": "photoIds", "code": "duplicate"}]
    assert (await ana.order([])).status_code == 409
    assert [p["id"] for p in await ana.mine()] == new


async def test_replace_keeps_the_old_one_until_the_new_is_ready(
    ana: Session, media_root: Any
) -> None:
    a = await ana.upload(make_image(500, 600))
    b = await ana.upload(make_image(520, 600))
    r = await ana.reserve(replacesPhotoId=a["id"])
    assert r.status_code == 201
    new_id = r.json()["photoId"]
    assert [p["id"] for p in await ana.mine()] == [a["id"], b["id"]]  # nothing changed yet
    # a failed replacement leaves the original untouched
    assert (await ana.put(new_id, b"junk" * 50)).status_code == 422
    assert [p["id"] for p in await ana.mine()] == [a["id"], b["id"]]
    assert (await ana.h.client.get(a["urls"]["full"])).status_code == 200
    # the retry succeeds and takes the position of the old photo
    ok = await ana.put(new_id, make_image(560, 700))
    assert ok.status_code == 200
    assert ok.json()["position"] == 0
    assert [p["id"] for p in await ana.mine()] == [new_id, b["id"]]
    assert (await ana.h.client.get(a["urls"]["full"])).status_code == 404
    old = await _rows(ana.h, f"id = '{a['id']}'")
    assert old[0].status == "deleted"
    assert len(files_under(media_root)) == 6  # old files stay until the grace period passes


async def test_replace_is_allowed_at_the_limit_and_validates_the_target(
    ana: Session, ben: Session
) -> None:
    metas = [await ana.upload() for _ in range(6)]
    assert (await ana.reserve()).status_code == 409
    r = await ana.reserve(replacesPhotoId=metas[5]["id"])
    assert r.status_code == 201
    assert (await ana.put(r.json()["photoId"], make_image(600, 700))).status_code == 200
    assert len(await ana.mine()) == 6
    assert (await ana.reserve(replacesPhotoId=str(uuid.uuid4()))).status_code == 404
    assert (await ben.reserve(replacesPhotoId=metas[0]["id"])).status_code == 404


async def test_crop_update_is_validated_against_the_processed_image(ana: Session) -> None:
    meta = await ana.upload(make_image(1000, 1000))
    good = {"x": 0.1, "y": 0.0, "width": 0.8, "height": 1.0}  # 800x1000 = 4:5
    r = await ana.patch(meta["id"], good)
    assert r.status_code == 200
    assert r.json()["crop"] == good
    assert (await ana.mine())[0]["crop"] == good
    for bad in (
        {"x": 0.0, "y": 0.0, "width": 1.0, "height": 1.0},  # 1:1
        {"x": 0.5, "y": 0.0, "width": 0.8, "height": 1.0},  # outside
        {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0},
    ):
        r = await ana.patch(meta["id"], bad)
        assert r.status_code == 422
        assert r.json()["errors"] == [{"field": "crop", "code": "invalid_crop"}]
    assert (await ana.mine())[0]["crop"] == good
    assert (await ana.patch(str(uuid.uuid4()), good)).status_code == 404


async def test_upload_rate_limit(make_photo_harness: Any) -> None:
    h = make_photo_harness(photo_uploads_per_hour=3)
    ana = await Session.create(h)
    cid = uuid.uuid4()
    assert (await ana.reserve(client_id=cid)).status_code == 201
    assert (await ana.reserve(client_id=cid)).status_code == 200  # replays are free
    assert (await ana.reserve()).status_code == 201
    assert (await ana.reserve()).status_code == 201
    r = await ana.reserve()
    assert r.status_code == 429
    assert r.json()["code"] == "rate_limited"
    assert r.json()["retryAfterSeconds"] > 0
    assert int(r.headers["retry-after"]) == r.json()["retryAfterSeconds"]
    h.clock.advance(hours=1, seconds=5)
    ana2 = Session(h, (await h.login()).json()["tokens"]["accessToken"])
    assert (await ana2.reserve()).status_code == 201


async def test_expired_reservation_cannot_be_used(ana: Session) -> None:
    r = await ana.reserve()
    ana.h.clock.advance(seconds=3601)
    ana.token = (await ana.h.login()).json()["tokens"]["accessToken"]
    done = await ana.put(r.json()["photoId"], make_image())
    assert done.status_code == 409
    assert done.json()["code"] == "upload_not_pending"
    assert (await ana.reserve(client_id=uuid.UUID(int=0))).status_code == 201


async def test_delete_while_processing_discards_the_result(ana: Session, media_root: Any) -> None:
    c = container_of(ana.h)
    real = c.processor
    started, release = asyncio.Event(), asyncio.Event()

    class Slow:
        async def process(self, data: bytes, declared_mime: str) -> Any:
            started.set()
            await release.wait()
            return await real.process(data, declared_mime)

    c.processor = Slow()
    r = await ana.reserve()
    pid = r.json()["photoId"]
    upload = asyncio.create_task(ana.put(pid, make_image(), JPEG))
    await started.wait()
    assert (await ana.delete(pid)).status_code == 204
    release.set()
    done = await upload
    assert done.status_code == 409
    assert files_under(media_root) == []
    assert await ana.mine() == []


async def test_concurrent_reorder_and_delete_keep_positions_consistent(ana: Session) -> None:
    metas = [await ana.upload(make_image(500 + i * 10, 600)) for i in range(5)]
    ids = [m["id"] for m in metas]
    await asyncio.gather(
        ana.delete(ids[0]),
        ana.order(list(reversed(ids))),
        ana.delete(ids[4]),
        ana.reserve(),
    )
    rows = await _rows(ana.h, "status = 'ready'")
    positions = sorted(r.position for r in rows)
    assert positions == list(range(len(rows)))
    assert timedelta(0) == timedelta(0)
