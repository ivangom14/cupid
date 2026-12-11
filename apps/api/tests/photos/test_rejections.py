"""Hostile or broken uploads: size, content sniffing, truncation, bombs, dimensions."""

import io
from collections.abc import AsyncIterator

import pytest
from PIL import Image

from tests.photos.helpers import JPEG, PNG, WEBP, Session, files_under, make_image


async def _expect(ana: Session, data: bytes, mime: str, status: int, **checks: object) -> None:
    r = await ana.reserve(mime=mime, size=max(1, min(len(data), 10_485_760)))
    assert r.status_code == 201, r.text
    done = await ana.put(r.json()["photoId"], data, mime)
    assert done.status_code == status, done.text
    body = done.json()
    for key, value in checks.items():
        assert body.get(key) == value, body
    assert await ana.mine() == []


async def test_too_large_by_content_length(ana: Session) -> None:
    r = await ana.reserve()
    done = await ana.put(r.json()["photoId"], b"x" * 100, JPEG, **{"Content-Length": "10485761"})
    assert done.status_code == 413
    assert done.json()["code"] == "file_too_large"


async def test_too_large_is_cut_off_while_streaming(ana: Session, media_root: object) -> None:
    """A lying Content-Length cannot make the server buffer an unbounded body."""
    r = await ana.reserve()
    big = b"\xff\xd8\xff" + b"0" * (11 * 1024 * 1024)
    done = await ana.put(r.json()["photoId"], big, JPEG, **{"Content-Length": "1000"})
    assert done.status_code == 413
    assert done.json()["errors"] == [{"field": "file", "code": "file_too_large"}]
    assert files_under(media_root) == []
    # the reservation survives (failed) and can be retried with a good image
    good = make_image()
    retry = await ana.put(r.json()["photoId"], good, JPEG)
    assert retry.status_code == 200, retry.text


async def test_missing_content_length_is_refused(ana: Session) -> None:
    r = await ana.reserve()

    async def chunks() -> AsyncIterator[bytes]:
        yield make_image()

    done = await ana.h.client.put(
        f"/api/v1/me/photos/{r.json()['photoId']}/content",
        content=chunks(),
        headers={"Authorization": f"Bearer {ana.token}", "Content-Type": JPEG},
    )
    assert done.status_code == 422
    assert done.json()["errors"][0]["code"] == "required"


async def test_png_declared_as_jpeg(ana: Session) -> None:
    await _expect(ana, make_image(500, 500, "PNG"), JPEG, 415, code="unsupported_media_type")


async def test_html_and_zip_renamed_to_images(ana: Session) -> None:
    html = b"<html><script>alert(1)</script></html>" + b" " * 500
    await _expect(ana, html, JPEG, 422, code="validation_failed")
    zipped = b"PK\x03\x04" + b"\x00" * 600
    await _expect(ana, zipped, PNG, 422, code="validation_failed")
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>'
    await _expect(ana, svg, WEBP, 422, code="validation_failed")


async def test_heic_is_rejected(ana: Session) -> None:
    heic = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic" + b"\x00" * 200
    r = await ana.reserve()
    # declared honestly as HEIC: not an accepted Content-Type
    assert (await ana.put(r.json()["photoId"], heic, "image/heic")).status_code == 415
    # declared as JPEG: detected by content
    done = await ana.put(r.json()["photoId"], heic, JPEG)
    assert done.status_code == 415
    assert done.json()["code"] == "unsupported_media_type"


async def test_unsupported_content_type(ana: Session) -> None:
    r = await ana.reserve()
    assert (await ana.put(r.json()["photoId"], make_image(), "text/html")).status_code == 415


async def test_truncated_and_corrupt(ana: Session) -> None:
    good = make_image(900, 1100)
    errors = [{"field": "file", "code": "invalid_image"}]
    await _expect(ana, good[: len(good) // 2], JPEG, 422, errors=errors)
    await _expect(ana, good[:200] + b"\x00garbage" * 50, JPEG, 422, errors=errors)
    png = make_image(600, 600, "PNG")
    await _expect(ana, png[: len(png) // 3], PNG, 422, errors=errors)


async def test_decompression_bomb(ana: Session) -> None:
    bomb = io.BytesIO()
    Image.new("1", (20000, 20000)).save(bomb, format="PNG")  # tiny file, 400 MP when decoded
    assert len(bomb.getvalue()) < 1_000_000
    await _expect(
        ana, bomb.getvalue(), PNG, 422, errors=[{"field": "file", "code": "dimensions_too_large"}]
    )
    # within the pixel budget per side but over 40 MP
    heavy = io.BytesIO()
    Image.new("1", (7000, 6000)).save(heavy, format="PNG")
    await _expect(
        ana, heavy.getvalue(), PNG, 422, errors=[{"field": "file", "code": "dimensions_too_large"}]
    )


@pytest.mark.parametrize(
    ("size", "code"),
    [
        ((319, 800), "too_small"),
        ((800, 319), "too_small"),
        ((8001, 2700), "dimensions_too_large"),
        ((320, 1000), "invalid_aspect"),
        ((3000, 800), "invalid_aspect"),
    ],
)
async def test_dimension_limits(ana: Session, size: tuple[int, int], code: str) -> None:
    buffer = io.BytesIO()
    Image.new("L", size, 128).save(buffer, format="PNG")
    await _expect(ana, buffer.getvalue(), PNG, 422, errors=[{"field": "file", "code": code}])


async def test_boundary_dimensions_are_accepted(ana: Session) -> None:
    buffer = io.BytesIO()
    Image.new("L", (960, 320), 128).save(buffer, format="PNG")  # 3:1 exactly, min side 320
    meta = await ana.upload(buffer.getvalue(), PNG)
    assert (meta["width"], meta["height"]) == (960, 320)
