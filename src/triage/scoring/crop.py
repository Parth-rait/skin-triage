"""Centre crop before feature extraction (plan.md Task 10, `centre_crop(image, frac=0.8)`).

The crop keeps the central `frac` of each side. Its rounding rule is part of pipeline_hash (CROP_RULE).
"""

from __future__ import annotations

import math

from PIL import Image

CROP_RULE = "crop size = round(frac * side), centred with floor offset"


def centre_crop(image: Image.Image, frac: float = 0.8) -> Image.Image:
    """Return the centred window that keeps `frac` of the width and of the height.

    Raises ValueError unless 0 < frac <= 1 (NaN is rejected too).
    """
    if not (isinstance(frac, (int, float)) and math.isfinite(frac) and 0 < frac <= 1):
        raise ValueError(f"crop fraction must be in (0, 1], got {frac!r}")
    width, height = image.size
    crop_w = max(1, round(width * frac))
    crop_h = max(1, round(height * frac))
    left = (width - crop_w) // 2
    top = (height - crop_h) // 2
    return image.crop((left, top, left + crop_w, top + crop_h))
