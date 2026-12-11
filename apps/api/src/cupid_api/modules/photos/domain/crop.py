"""Framing (crop) validation: a normalised rectangle with pixel aspect 4:5 (ADR 0012)."""

import math
from dataclasses import dataclass

from cupid_api.modules.profiles.domain.catalog import PROFILE_LIMITS

_EPSILON = 1e-6
_ASPECT_TOLERANCE = 0.01


@dataclass(frozen=True, slots=True)
class Crop:
    x: float
    y: float
    width: float
    height: float


def crop_in_bounds(crop: Crop) -> bool:
    """Inside the image (fractions 0-1), non-empty. Used at reservation (size still unknown)."""
    values = (crop.x, crop.y, crop.width, crop.height)
    return (
        all(math.isfinite(v) for v in values)
        and crop.x >= -_EPSILON
        and crop.y >= -_EPSILON
        and crop.width > 0
        and crop.height > 0
        and crop.x + crop.width <= 1 + _EPSILON
        and crop.y + crop.height <= 1 + _EPSILON
    )


def crop_fits(crop: Crop, width: int, height: int) -> bool:
    """In bounds and 4:5 (+-1 %) in pixels of the processed image."""
    if not crop_in_bounds(crop) or width < 1 or height < 1:
        return False
    ratio = (crop.width * width) / (crop.height * height)
    target = PROFILE_LIMITS.photo_aspect
    return abs(ratio - target) <= target * _ASPECT_TOLERANCE
