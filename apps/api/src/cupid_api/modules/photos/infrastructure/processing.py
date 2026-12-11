"""Image validation and re-encoding with Pillow (contract §2.3, ADR 0014).

The upload is never trusted: the real format comes from the content (magic bytes), the declared
MIME must agree, dimensions are read from the header BEFORE decoding, decompression bombs are
errors, EXIF orientation is applied, alpha is flattened on white, wide-gamut ICC profiles are
converted to sRGB, and both WebP variants are written WITHOUT any metadata (no EXIF/GPS/XMP/ICC).
The original is never kept. CPU work runs in a worker thread, bounded by a semaphore.
"""

import asyncio
import io
import warnings

import anyio
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from cupid_api.modules.photos.application.ports import ProcessedImage
from cupid_api.modules.photos.domain.errors import FieldIssue, ImageRejected, PhotoError
from cupid_api.modules.profiles.domain.catalog import (
    PROFILE_LIMITS,
    PhotoMimeType,
    ProfileErrorCode,
    ValidationCode,
)

FULL_MAX_SIDE = 2048
THUMB_MAX_SIDE = 512
WEBP_QUALITY = 82
_WEBP_METHOD = 4
_HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1", b"avif"}

_FORMAT_MIME = {
    "JPEG": PhotoMimeType.JPEG.value,
    "PNG": PhotoMimeType.PNG.value,
    "WEBP": PhotoMimeType.WEBP.value,
}


def sniff_format(data: bytes) -> str | None:
    """JPEG/PNG/WEBP by magic bytes; 'HEIF' for HEIC/HEIF/AVIF containers; else None."""
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    if data[4:8] == b"ftyp" and data[8:12] in _HEIF_BRANDS:
        return "HEIF"
    return None


def _reject(
    status: int, code: ProfileErrorCode, issue: ValidationCode, failure: str
) -> ImageRejected:
    detail = {
        ValidationCode.INVALID_IMAGE: "The file is not a valid image.",
        ValidationCode.TOO_SMALL: "The image is too small.",
        ValidationCode.DIMENSIONS_TOO_LARGE: "The image dimensions are too large.",
        ValidationCode.INVALID_ASPECT: "The image proportions are not supported.",
    }.get(issue, "Unsupported image.")
    return ImageRejected(
        PhotoError(status, code, detail, issues=(FieldIssue("file", issue),)), failure
    )


def _invalid(failure: str = "invalid_image") -> ImageRejected:
    return _reject(422, ProfileErrorCode.VALIDATION_FAILED, ValidationCode.INVALID_IMAGE, failure)


def _unsupported() -> ImageRejected:
    return ImageRejected(
        PhotoError(415, ProfileErrorCode.UNSUPPORTED_MEDIA_TYPE, "Use a JPEG, PNG or WebP image."),
        "unsupported_media_type",
    )


def _check_dimensions(width: int, height: int) -> None:
    limits = PROFILE_LIMITS
    if min(width, height) < limits.photo_min_dimension:
        raise _reject(
            422, ProfileErrorCode.VALIDATION_FAILED, ValidationCode.TOO_SMALL, "too_small"
        )
    if max(width, height) > limits.photo_max_dimension or width * height > limits.photo_max_pixels:
        raise _reject(
            422,
            ProfileErrorCode.VALIDATION_FAILED,
            ValidationCode.DIMENSIONS_TOO_LARGE,
            "dimensions_too_large",
        )
    if max(width, height) / min(width, height) > limits.photo_max_aspect_ratio:
        raise _reject(
            422, ProfileErrorCode.VALIDATION_FAILED, ValidationCode.INVALID_ASPECT, "invalid_aspect"
        )


_SRGB = None


def _to_srgb(image: Image.Image) -> Image.Image:
    """Convert embedded wide-gamut profiles (e.g. Display P3 from iPhones) to sRGB."""
    global _SRGB
    profile = image.info.get("icc_profile")
    if not profile or image.mode not in ("RGB", "RGBA", "L", "CMYK"):
        return image
    try:
        if _SRGB is None:
            _SRGB = ImageCms.createProfile("sRGB")
        source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
        if image.mode in ("L", "CMYK"):
            return ImageCms.profileToProfile(image, source, _SRGB, outputMode="RGB") or image
        return ImageCms.profileToProfile(image, source, _SRGB) or image
    except Exception:
        return image


def _flatten(image: Image.Image) -> Image.Image:
    """RGB, with transparency composited over white."""
    has_alpha = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
    if has_alpha:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image if image.mode == "RGB" else image.convert("RGB")


def _encode(image: Image.Image) -> bytes:
    out = io.BytesIO()
    # No `exif=`, `icc_profile=` or `xmp=`: nothing from the original survives.
    image.save(out, format="WEBP", quality=WEBP_QUALITY, method=_WEBP_METHOD)
    return out.getvalue()


def _fit(image: Image.Image, max_side: int) -> Image.Image:
    if max(image.size) <= max_side:
        return image
    scale = max_side / max(image.size)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(size, Image.Resampling.LANCZOS, reducing_gap=2.0)


def process_image(data: bytes, declared_mime: str) -> ProcessedImage:
    """Blocking implementation (run it in a worker thread)."""
    real = sniff_format(data)
    if real == "HEIF":
        raise _unsupported()
    if real is None:
        raise _invalid()
    if _FORMAT_MIME[real] != declared_mime:
        raise _unsupported()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=[real]) as image:
                width, height = image.size  # header only: nothing decoded yet
                _check_dimensions(width, height)
                if real == "JPEG":  # decode at reduced scale when far larger than needed
                    ratio = FULL_MAX_SIDE / max(width, height)
                    image.draft("RGB", (round(width * ratio), round(height * ratio)))
                image.load()
                converted = _flatten(_to_srgb(ImageOps.exif_transpose(image)))
    except ImageRejected:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise _reject(
            422,
            ProfileErrorCode.VALIDATION_FAILED,
            ValidationCode.DIMENSIONS_TOO_LARGE,
            "decompression_bomb",
        ) from None
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError, MemoryError):
        raise _invalid() from None
    full = _fit(converted, FULL_MAX_SIDE)
    thumb = _fit(full, THUMB_MAX_SIDE)
    return ProcessedImage(
        full=_encode(full), thumb=_encode(thumb), width=full.width, height=full.height
    )


class PillowProcessor:
    def __init__(self, concurrency: int) -> None:
        self._semaphore = asyncio.Semaphore(concurrency)

    async def process(self, data: bytes, declared_mime: str) -> ProcessedImage:
        async with self._semaphore:
            return await anyio.to_thread.run_sync(process_image, data, declared_mime)
