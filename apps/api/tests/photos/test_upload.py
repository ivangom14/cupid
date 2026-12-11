"""Happy paths and image validation (contract §2.2, §2.3)."""

import io
import uuid
from typing import Any

import pytest
from PIL import Image

from tests.identity.conftest import Harness
from tests.photos.helpers import (
    JPEG,
    PNG,
    WEBP,
    Session,
    make_image,
    make_jpeg_with_gps,
    srgb_icc,
)


def _open(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


async def _media(h: Harness, url: str) -> Any:
    return await h.client.get(url)


@pytest.mark.parametrize(
    ("fmt", "mime"), [("JPEG", JPEG), ("PNG", PNG), ("WEBP", WEBP)], ids=["jpeg", "png", "webp"]
)
async def test_upload_formats(ph: Harness, ana: Session, fmt: str, mime: str) -> None:
    meta = await ana.upload(make_image(800, 1000, fmt), mime)
    assert meta["position"] == 0
    assert meta["processingStatus"] == "ready"
    assert meta["mimeType"] == "image/webp"
    assert (meta["width"], meta["height"]) == (800, 1000)
    assert meta["crop"] is None
    assert meta["moderationStatus"] == "not_reviewed"
    full = await _media(ph, meta["urls"]["full"])
    thumb = await _media(ph, meta["urls"]["thumb"])
    assert full.status_code == thumb.status_code == 200
    assert full.headers["content-type"] == "image/webp"
    assert full.headers["x-content-type-options"] == "nosniff"
    assert full.headers["cache-control"].startswith("private, max-age=")
    assert _open(full.content).size == (800, 1000)  # never cropped
    assert max(_open(thumb.content).size) == 512
    assert meta["byteSize"] == len(full.content)
    assert [m["id"] for m in await ana.mine()] == [meta["id"]]


async def test_large_photo_is_scaled_not_cropped(ph: Harness, ana: Session) -> None:
    meta = await ana.upload(make_image(4000, 3000))
    assert (meta["width"], meta["height"]) == (2048, 1536)
    full = await _media(ph, meta["urls"]["full"])
    assert _open(full.content).size == (2048, 1536)


async def test_exif_and_gps_are_stripped(ph: Harness, ana: Session) -> None:
    original = make_jpeg_with_gps()
    assert Image.open(io.BytesIO(original)).getexif().get_ifd(0x8825)  # the fixture does have GPS
    meta = await ana.upload(original)
    for variant in ("full", "thumb"):
        data = (await _media(ph, meta["urls"][variant])).content
        image = _open(data)
        assert not image.getexif()
        assert not {"exif", "icc_profile", "xmp"} & set(image.info)
        for marker in (b"EXIF", b"XMP ", b"ICCP", b"TestCam", b"GPS"):
            assert marker not in data


async def test_embedded_icc_profile_is_not_kept(ph: Harness, ana: Session) -> None:
    data = make_image(700, 900, "JPEG", icc_profile=srgb_icc())
    assert b"ICC_PROFILE" in data
    meta = await ana.upload(data)
    out = (await _media(ph, meta["urls"]["full"])).content
    assert b"ICCP" not in out


async def test_exif_orientation_is_applied(ph: Harness, ana: Session) -> None:
    meta = await ana.upload(make_jpeg_with_gps(600, 400, orientation=6))  # rotate 90 degrees
    assert (meta["width"], meta["height"]) == (400, 600)


async def test_png_alpha_is_flattened_on_white(ph: Harness, ana: Session) -> None:
    transparent = Image.new("RGBA", (400, 400), (255, 0, 0, 0))
    buffer = io.BytesIO()
    transparent.save(buffer, format="PNG")
    meta = await ana.upload(buffer.getvalue(), PNG)
    pixel = _open((await _media(ph, meta["urls"]["full"])).content).getpixel((10, 10))
    assert isinstance(pixel, tuple)
    assert all(channel >= 250 for channel in pixel[:3])


async def test_reserve_validation(ana: Session) -> None:
    r = await ana.reserve(mime="image/heic")
    assert r.status_code == 422
    assert r.json()["code"] == "validation_failed"
    assert r.json()["errors"] == [{"field": "mimeType", "code": "unsupported_type"}]
    r = await ana.reserve(size=10_485_761)
    assert r.status_code == 422
    assert r.json()["errors"][0] == {"field": "byteSize", "code": "file_too_large"}
    r = await ana.reserve(crop={"x": 0.5, "y": 0.5, "width": 0.9, "height": 0.9})
    assert r.json()["errors"][0] == {"field": "crop", "code": "invalid_crop"}
    r = await ana.h.post(
        "/api/v1/me/photos/uploads",
        {"clientUploadId": str(uuid.uuid4()), "mimeType": JPEG, "byteSize": 5, "owner": "x"},
        token=ana.token,
    )
    assert r.status_code == 422  # extra="forbid"


async def test_requires_authentication(ph: Harness) -> None:
    for call in (
        ph.get("/api/v1/me/photos"),
        ph.post("/api/v1/me/photos/uploads", {}),
        ph.delete(f"/api/v1/me/photos/{uuid.uuid4()}"),
    ):
        assert (await call).status_code == 401


async def test_crop_on_reservation_kept_if_it_fits(ana: Session) -> None:
    crop = {"x": 0.0, "y": 0.0, "width": 1.0, "height": 0.8}  # 640x800 -> w/h = 0.8*... see below
    # 640x800 image: a 4:5 box covering everything is (0,0,1,1).
    meta = await ana.upload(make_image(640, 800), crop={"x": 0, "y": 0, "width": 1, "height": 1})
    assert meta["crop"] == {"x": 0.0, "y": 0.0, "width": 1.0, "height": 1.0}
    # a wrong aspect for this image is dropped (null) so the client can warn
    meta2 = await ana.upload(make_image(800, 640), crop=crop)
    assert meta2["crop"] is None
