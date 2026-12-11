"""Image factories (Pillow, in memory — no real photos) and an HTTP helper for photo flows."""

import io
import os
import random
import uuid
from typing import Any

from PIL import Image, ImageCms

from tests.identity.conftest import Harness

JPEG = "image/jpeg"
PNG = "image/png"
WEBP = "image/webp"
API = "/api/v1/me/photos"


def _noise(width: int, height: int, seed: int = 1) -> Image.Image:
    """A smooth gradient with some noise: compresses like a photo, not like a flat colour."""
    rng = random.Random(seed)  # noqa: S311 - test data, not security
    small = Image.new("RGB", (64, 48))
    small.putdata(
        [(rng.randrange(256), rng.randrange(256), rng.randrange(256)) for _ in range(64 * 48)]
    )
    return small.resize((width, height), Image.Resampling.BICUBIC)


def make_image(width: int = 640, height: int = 800, fmt: str = "JPEG", **save: Any) -> bytes:
    out = io.BytesIO()
    image = _noise(width, height)
    if fmt == "PNG" and save.pop("alpha", False):
        image = image.convert("RGBA")
        image.putalpha(Image.linear_gradient("L").resize((width, height)))
    image.save(out, format=fmt, **save)
    return out.getvalue()


def make_jpeg_with_gps(width: int = 640, height: int = 800, orientation: int = 1) -> bytes:
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010F] = "TestCam"  # Make
    exif[0x9003] = "2026:01:01 10:00:00"
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (40.0, 25.0, 30.0), "W", (3.0, 41.0, 15.0)
    return make_image(width, height, "JPEG", exif=exif)


def srgb_icc() -> bytes:
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


class Session:
    """A signed-in ready account bound to a harness, with photo helpers."""

    def __init__(self, h: Harness, token: str) -> None:
        self.h = h
        self.token = token

    @staticmethod
    async def create(h: Harness, email: str = "ana@example.com") -> "Session":
        result = await h.ready_user(email)
        return Session(h, result["tokens"]["accessToken"])

    async def reserve(
        self,
        *,
        mime: str = JPEG,
        size: int = 1000,
        client_id: uuid.UUID | None = None,
        **extra: Any,
    ) -> Any:
        body = {
            "clientUploadId": str(client_id or uuid.uuid4()),
            "mimeType": mime,
            "byteSize": size,
            **extra,
        }
        return await self.h.post(f"{API}/uploads", body, token=self.token)

    async def put(self, photo_id: str, data: bytes, mime: str = JPEG, **headers: str) -> Any:
        return await self.h.client.put(
            f"{API}/{photo_id}/content",
            content=data,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": mime,
                **headers,
            },
        )

    async def upload(
        self, data: bytes | None = None, mime: str = JPEG, **extra: Any
    ) -> dict[str, Any]:
        """Reserve + upload; asserts success and returns the PhotoMeta."""
        data = data if data is not None else make_image()
        r = await self.reserve(mime=mime, size=len(data), **extra)
        assert r.status_code == 201, r.text
        done = await self.put(r.json()["photoId"], data, mime)
        assert done.status_code == 200, done.text
        meta: dict[str, Any] = done.json()
        return meta

    async def mine(self) -> list[dict[str, Any]]:
        r = await self.h.get(API, token=self.token)
        assert r.status_code == 200, r.text
        out: list[dict[str, Any]] = r.json()
        return out

    async def delete(self, photo_id: str) -> Any:
        return await self.h.delete(f"{API}/{photo_id}", token=self.token)

    async def order(self, ids: list[str]) -> Any:
        return await self.h.put(f"{API}/order", {"photoIds": ids}, token=self.token)

    async def patch(self, photo_id: str, crop: dict[str, float]) -> Any:
        return await self.h.client.patch(
            f"{API}/{photo_id}",
            json={"crop": crop},
            headers={"Authorization": f"Bearer {self.token}"},
        )


def files_under(root: Any) -> list[str]:
    return sorted(
        os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs if not f.startswith(".")
    )
