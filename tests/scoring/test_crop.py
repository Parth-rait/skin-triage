"""Tests for centre_crop (plan.md Task 10). Synthetic images only; no project images."""

from __future__ import annotations

import math

import pytest
from PIL import Image

from triage.scoring.crop import centre_crop


def _marked(width: int, height: int) -> Image.Image:
    img = Image.new("RGB", (width, height), (0, 0, 0))
    cx, cy = width // 2, height // 2
    img.putpixel((cx, cy), (255, 255, 255))
    return img


def test_centre_crop_size_and_centre_kept():
    img = _marked(100, 50)
    out = centre_crop(img, frac=0.8)
    assert out.size == (80, 40)
    # the centre pixel of the input is the centre pixel of the output
    assert out.getpixel((40, 20)) == (255, 255, 255)


def test_frac_one_returns_whole_image():
    img = _marked(37, 23)
    out = centre_crop(img, frac=1.0)
    assert out.size == (37, 23)
    assert out.tobytes() == img.tobytes()


@pytest.mark.parametrize("bad", [0.0, -0.1, 1.5, math.nan])
def test_bad_frac_raises(bad):
    with pytest.raises(ValueError):
        centre_crop(_marked(10, 10), frac=bad)
