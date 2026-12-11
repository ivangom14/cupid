"""Phase 4 review (D): photos — BOLA, signed URLs, hostile uploads, limits under concurrency."""

import asyncio
import io
import uuid
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from tests.photos.helpers import API, JPEG, PNG, make_image, make_jpeg_with_gps
from tests.security.phase4.conftest import Session, bearer, sql, stored_files


def problem(r: Any) -> tuple[int, str | None, str | None]:
    body = r.json()
    return r.status_code, body.get("code"), body.get("title")


# ---------------------------------------------------------------------------- BOLA
async def test_every_photo_route_hides_foreign_photos_like_missing_ones(
    ana: Session, ben: Session
) -> None:
    mine = await ana.upload()
    ghost = str(uuid.uuid4())
    crop = {"x": 0.0, "y": 0.0, "width": 0.8, "height": 1.0}
    for pid in (mine["id"], ghost):
        put = await ben.put(pid, make_image())
        patch = await ben.patch(pid, crop)
        delete = await ben.delete(pid)
        replace = await ben.reserve(replacesPhotoId=pid)
        if pid == mine["id"]:
            foreign = (problem(put), problem(patch), problem(delete), problem(replace))
        else:
            missing = (problem(put), problem(patch), problem(delete), problem(replace))
    assert foreign == missing
    assert all(p[0] == 404 for p in foreign)
    order_f = await ben.order([mine["id"]])
    order_m = await ben.order([ghost])
    assert problem(order_f) == problem(order_m)
    assert (await ben.mine()) == []
    assert [p["id"] for p in await ana.mine()] == [mine["id"]]
    # Nothing ana owns changed.
    assert (await sql("SELECT status FROM profile_photos")) == [("ready",)]


async def test_client_upload_id_is_scoped_per_account(ana: Session, ben: Session) -> None:
    shared = uuid.uuid4()
    a = await ana.reserve(client_id=shared)
    b = await ben.reserve(client_id=shared)
    assert a.status_code == 201 and b.status_code == 201
    assert a.json()["photoId"] != b.json()["photoId"]


# ---------------------------------------------------------------------------- signed URLs
async def test_signed_url_matrix(ana: Session, ben: Session) -> None:
    h = ana.h
    one = await ana.upload()
    two = await ana.upload(make_image(700, 875))
    other = await ben.upload()
    url = one["urls"]["full"]
    query = url.split("?")[1]
    params = dict(p.split("=") for p in query.split("&"))
    exp, sig = int(params["exp"]), params["sig"]
    base = f"/api/v1/media/photos/{one['id']}"
    assert (await h.get(url)).status_code == 200  # by design: `<img>` carries no header
    thumb_sig = dict(p.split("=") for p in one["urls"]["thumb"].split("?")[1].split("&"))["sig"]
    attacks = [
        f"{base}/thumb?exp={exp}&sig={sig}",  # full's signature on another variant
        f"{base}/full?exp={exp}&sig={thumb_sig}",
        f"{base}/full?exp={exp + 1}&sig={sig}",
        f"{base}/full?exp={exp * 10}&sig={sig}",
        f"{base}/full?exp={10**30}&sig={sig}",
        f"{base}/full?exp=-1&sig={sig}",
        f"{base}/full?exp=0&sig={sig}",
        f"{base}/full?exp={exp}&sig={sig[:-1]}",
        f"{base}/full?exp={exp}&sig=",
        f"{base}/full?exp={exp}&sig={'0' * 64}",
        f"{base}/full?exp={exp}&sig={sig}%00",
        f"{base}/full?exp={exp}&sig=%C3%A9{sig[2:]}",
        f"/api/v1/media/photos/{two['id']}/full?exp={exp}&sig={sig}",  # another photo, same account
        f"/api/v1/media/photos/{other['id']}/full?exp={exp}&sig={sig}",  # another account's photo
        f"/api/v1/media/photos/{uuid.uuid4()}/full?exp={exp}&sig={sig}",
        f"{base}/full",
        f"{base}/../{two['id']}/full?exp={exp}&sig={sig}",
        f"{base}/..%2F{two['id']}%2Ffull?exp={exp}&sig={sig}",
        f"{base}/original?exp={exp}&sig={sig}",
    ]
    for attack in attacks:
        r = await h.get(attack)
        assert r.status_code in (404, 422), (attack, r.status_code)
        assert r.headers.get("content-type", "").split(";")[0] != "image/webp", attack
    # Success must be exactly the signed variant: cache + sniffing headers.
    ok = await h.get(url)
    assert ok.headers["x-content-type-options"] == "nosniff"
    assert ok.headers["cache-control"].startswith("private")
    assert ok.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(ok.content)).format == "WEBP"


async def test_signed_url_is_revoked_by_delete_replace_and_account_changes(
    ana: Session, ben: Session
) -> None:
    h = ana.h
    one = await ana.upload()
    old_url = one["urls"]["thumb"]
    assert (await h.get(old_url)).status_code == 200
    # Replacement: the old photo becomes unreachable the moment the new one is ready.
    new = await ana.upload(replacesPhotoId=one["id"])
    assert (await h.get(old_url)).status_code == 404
    assert (await h.get(new["urls"]["full"])).status_code == 200
    # Deleting kills the URL at once, before any physical cleanup.
    assert (await ana.delete(new["id"])).status_code == 204
    assert (await h.get(new["urls"]["full"])).status_code == 404
    # Disabling the account does the same to the remaining photos of that account.
    kept = await ben.upload()
    assert (await h.get(kept["urls"]["full"])).status_code == 200
    ben_id = (await h.get("/api/v1/account", token=ben.token)).json()["id"]
    await sql("UPDATE accounts SET status = 'disabled' WHERE id = :i", i=ben_id)
    assert (await h.get(kept["urls"]["full"])).status_code == 404


# ---------------------------------------------------------------------------- hostile files
async def _served(ana: Session, meta: dict[str, Any]) -> bytes:
    out = b""
    for variant in ("full", "thumb"):
        r = await ana.h.get(meta["urls"][variant])
        assert r.status_code == 200
        out += r.content
    return out


async def test_polyglot_and_metadata_never_survive_reencoding(ana: Session) -> None:
    gps = make_jpeg_with_gps()
    zip_trailer = b"PK\x03\x04" + b"ZIP-MARKER" + b"\x00" * 30
    html_trailer = b"<html><script>alert('HTML-MARKER')</script></html>"
    meta = await ana.upload(gps + zip_trailer + html_trailer)
    served = await _served(ana, meta)
    for needle in (b"ZIP-MARKER", b"HTML-MARKER", b"PK\x03\x04", b"<script", b"TestCam", b"Exif"):
        assert needle not in served, needle
    assert served.count(b"RIFF") == 2 and served.count(b"WEBP") == 2

    png = io.BytesIO()
    image = Image.new("RGB", (640, 800), (10, 20, 30))
    from PIL.PngImagePlugin import PngInfo

    info = PngInfo()
    info.add_text("Comment", "PNG-SECRET-MARKER")
    info.add_itxt("XML:com.adobe.xmp", "<x:xmpmeta>XMP-SECRET-MARKER</x:xmpmeta>")
    image.save(png, format="PNG", pnginfo=info)
    meta = await ana.upload(png.getvalue(), mime=PNG)
    served = await _served(ana, meta)
    for needle in (b"PNG-SECRET-MARKER", b"XMP-SECRET-MARKER", b"XMP", b"iTXt", b"tEXt"):
        assert needle not in served, needle
    with Image.open(io.BytesIO((await ana.h.get(meta["urls"]["full"])).content)) as out:
        assert not out.getexif() and "exif" not in out.info and "xmp" not in out.info


@pytest.mark.parametrize(
    ("payload", "mime"),
    [
        (b"<?xml version='1.0'?><svg xmlns='http://www.w3.org/2000/svg'/>", "image/jpeg"),
        (b"GIF89a" + b"\x00" * 100, "image/png"),
        (b"%PDF-1.4\n" + b"0" * 100, "image/jpeg"),
        (b"\xff\xd8\xff" + b"\x00" * 10, "image/jpeg"),  # truncated JPEG header
        (b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 20, "image/webp"),
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 20, "image/png"),
    ],
)
async def test_non_images_are_rejected_without_stored_files(
    ana: Session, media_root: Path, payload: bytes, mime: str
) -> None:
    r = await ana.reserve(mime=mime, size=len(payload))
    assert r.status_code == 201
    done = await ana.put(r.json()["photoId"], payload, mime)
    assert done.status_code in (415, 422), done.text
    assert (await ana.mine()) == []
    leftovers = stored_files(media_root)
    assert leftovers == []


async def test_wrong_declared_type_and_content_type_are_rejected(ana: Session) -> None:
    data = make_image()
    r = await ana.reserve(size=len(data))
    pid = r.json()["photoId"]
    for ctype in ("image/png", "image/svg+xml", "text/html", "application/octet-stream", ""):
        done = await ana.put(pid, data, ctype)
        assert done.status_code == 415, (ctype, done.status_code)
    assert (await ana.put(pid, data, JPEG)).status_code == 200  # still usable afterwards


async def test_upload_without_content_length_is_rejected_and_retry_works(ana: Session) -> None:
    data = make_image()
    r = await ana.reserve(size=len(data))
    pid = r.json()["photoId"]

    async def body() -> Any:
        yield data[: len(data) // 2]
        yield data[len(data) // 2 :]

    chunked = await ana.h.client.put(
        f"{API}/{pid}/content", content=body(), headers=bearer(ana.token, **{"Content-Type": JPEG})
    )
    assert chunked.status_code == 422
    assert (await ana.put(pid, data)).status_code == 200


async def test_extreme_dimensions_and_sizes(ana: Session) -> None:
    big_png = io.BytesIO()
    Image.new("L", (8001, 400)).save(big_png, format="PNG")
    wide = io.BytesIO()
    Image.new("RGB", (4000, 400)).save(wide, format="PNG")
    tiny = io.BytesIO()
    Image.new("RGB", (100, 100)).save(tiny, format="PNG")
    for data, expected in (
        (big_png.getvalue(), 422),
        (wide.getvalue(), 422),
        (tiny.getvalue(), 422),
    ):
        r = await ana.reserve(mime=PNG, size=len(data))
        done = await ana.put(r.json()["photoId"], data, PNG)
        assert done.status_code == expected, done.text
    r = await ana.reserve(mime=PNG, size=11 * 1024 * 1024)
    assert r.status_code == 422  # reservation already refuses > 10 MiB
    assert (await ana.reserve(mime=PNG, size=10**30)).status_code == 422
    assert (await ana.reserve(mime=PNG, size=0)).status_code == 422
    assert (await ana.reserve(mime=PNG, size=-5)).status_code == 422


async def test_nan_and_infinite_crops_are_rejected(ana: Session) -> None:
    meta = await ana.upload()
    for raw in (
        b'{"x":NaN,"y":0,"width":0.8,"height":1}',
        b'{"x":0,"y":0,"width":Infinity,"height":1}',
    ):
        r = await ana.h.client.patch(
            f"{API}/{meta['id']}",
            content=b'{"crop":' + raw + b"}",
            headers=bearer(ana.token, **{"Content-Type": "application/json"}),
        )
        assert r.status_code == 422, r.text
        r = await ana.h.client.post(
            f"{API}/uploads",
            content=(
                b'{"clientUploadId":"%s","mimeType":"image/jpeg","byteSize":10,"crop":%s}'
                % (str(uuid.uuid4()).encode(), raw)
            ),
            headers=bearer(ana.token, **{"Content-Type": "application/json"}),
        )
        assert r.status_code == 422, r.text
    assert (await ana.mine())[0]["crop"] is None  # list still serialisable


# ---------------------------------------------------------------------------- limits and races
async def _invariants(ana: Session, media_root: Path) -> list[dict[str, Any]]:
    mine = await ana.mine()
    assert len(mine) <= 6
    assert [p["position"] for p in mine] == list(range(len(mine)))
    rows = await sql(
        "SELECT count(*), count(DISTINCT position) FROM profile_photos WHERE status='ready'"
    )
    assert rows[0][0] == rows[0][1] == len(mine)
    for p in mine:
        for variant in ("full", "thumb"):
            assert (await ana.h.get(p["urls"][variant])).status_code == 200
    return mine


async def test_limit_of_six_holds_after_a_replacement(ana: Session) -> None:
    metas = [await ana.upload(make_image(640 + i, 800)) for i in range(6)]
    await ana.upload(replacesPhotoId=metas[0]["id"])
    assert len(await ana.mine()) == 6
    r = await ana.reserve()
    assert r.status_code == 409, r.text


async def test_limit_of_six_is_enforced_at_finalisation_even_so(
    ana: Session, media_root: Path
) -> None:
    metas = [await ana.upload(make_image(640 + i, 800)) for i in range(6)]
    await ana.upload(replacesPhotoId=metas[0]["id"])
    extra = await ana.reserve()
    if extra.status_code == 201:
        done = await ana.put(extra.json()["photoId"], make_image())
        assert done.status_code == 409
    await _invariants(ana, media_root)


async def test_concurrent_mixed_operations_keep_invariants(ana: Session, media_root: Path) -> None:
    seed = [await ana.upload(make_image(640 + i, 800)) for i in range(4)]
    imgs = [make_image(640 + i, 800) for i in range(12)]

    async def new_one(i: int) -> Any:
        r = await ana.reserve(size=len(imgs[i]))
        if r.status_code != 201:
            return r
        return await ana.put(r.json()["photoId"], imgs[i])

    async def replace(target: str, i: int) -> Any:
        r = await ana.reserve(size=len(imgs[i]), replacesPhotoId=target)
        if r.status_code != 201:
            return r
        return await ana.put(r.json()["photoId"], imgs[i])

    ids = [m["id"] for m in seed]
    jobs = [new_one(i) for i in range(4)]
    jobs += [replace(ids[0], 4), replace(ids[0], 5), replace(ids[1], 6), replace(ids[1], 7)]
    jobs += [ana.order(list(reversed(ids))), ana.delete(ids[3]), ana.order(ids)]
    results = await asyncio.gather(*jobs, return_exceptions=True)
    assert not [r for r in results if isinstance(r, BaseException)]
    responses = [r for r in results if not isinstance(r, BaseException)]
    assert all(r.status_code < 500 for r in responses), [r.status_code for r in responses]
    mine = await _invariants(ana, media_root)
    # Nothing stranded: every non-ready row is terminal or expiring, no ready row lacks files.
    assert (await sql("SELECT count(*) FROM profile_photos WHERE status IN ('processing')")) == [
        (0,)
    ]
    assert len(mine) <= 6


async def test_two_replacements_of_the_same_photo_do_not_add_a_photo(
    ana: Session, media_root: Path
) -> None:
    seed = [await ana.upload(make_image(640 + i, 800)) for i in range(3)]
    imgs = [make_image(700, 880 + i) for i in range(2)]
    reservations = [
        await ana.reserve(size=len(imgs[i]), replacesPhotoId=seed[0]["id"]) for i in range(2)
    ]
    results = await asyncio.gather(
        *[ana.put(r.json()["photoId"], imgs[i]) for i, r in enumerate(reservations)]
    )
    assert sorted(r.status_code for r in results)[0] == 200
    assert len(await ana.mine()) == 3


async def test_same_reservation_uploaded_twice_concurrently(ana: Session, media_root: Path) -> None:
    data = make_image()
    r = await ana.reserve(size=len(data))
    pid = r.json()["photoId"]
    results = await asyncio.gather(*[ana.put(pid, data) for _ in range(4)])
    codes = sorted(x.status_code for x in results)
    assert codes[0] == 200 and set(codes) <= {200, 409}, codes
    mine = await _invariants(ana, media_root)
    assert len(mine) == 1


async def test_delete_during_processing_leaves_nothing_behind(
    ana: Session, media_root: Path
) -> None:
    data = make_image()
    r = await ana.reserve(size=len(data))
    pid = r.json()["photoId"]
    put, deleted = await asyncio.gather(ana.put(pid, data), ana.delete(pid))
    assert deleted.status_code in (204, 404)
    assert put.status_code in (200, 409, 404)
    await asyncio.sleep(0.2)
    if (await ana.mine()) == []:
        files = stored_files(media_root)
        assert files == []


async def test_rate_limit_applies_per_account_and_not_to_replays(
    make_photo_harness: Any,
) -> None:
    h = make_photo_harness(photo_uploads_per_hour=3)
    a = await Session.create(h, "ana@example.com")
    b = await Session.create(h, "ben@example.com")
    first = uuid.uuid4()
    codes = [(await a.reserve(client_id=first if i == 0 else None)).status_code for i in range(5)]
    assert codes[:3] == [201, 201, 201] and codes[3] == 429
    assert (await a.reserve(client_id=first)).status_code == 200  # replay is free
    assert (await b.reserve()).status_code == 201  # another account is unaffected


def test_storage_rejects_hostile_keys(media_root: Path) -> None:
    from cupid_api.modules.photos.infrastructure.storage import LocalFileStorage
    from cupid_api.modules.profiles.domain.catalog import PhotoVariant

    storage = LocalFileStorage(media_root)
    (media_root / "secret.txt").parent.mkdir(parents=True, exist_ok=True)
    (media_root / "secret.txt").write_text("x")
    for key in (
        "../secret",
        "..",
        "",
        "A" * 32,
        "a" * 31,
        "a" * 33,
        "a/b" + "c" * 29,
        "a\x00" * 16,
    ):
        with pytest.raises((ValueError, OSError)):
            storage.put_atomic(key, PhotoVariant.FULL, b"x")
        with pytest.raises((ValueError, OSError)):
            storage.open(key, PhotoVariant.FULL)
        with pytest.raises((ValueError, OSError)):
            storage.delete(key)
    assert (media_root / "secret.txt").exists()
