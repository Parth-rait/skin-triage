"""Task 14B round 2: the F12 image drawing (cluster-side), tested with SYNTHETIC images only.

- every missed cancer is read at draw time, one image each; negatives are never read;
- the output is refused inside the repository (no patient images in git);
- the dataset guard still applies (DDI and MIDAS refused, MILK10k refused without prereg-v1).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from triage.figures import f12_images, guard


@pytest.fixture(autouse=True)
def _synthetic_ids_bypass_membership(monkeypatch):
    """These tests use synthetic image ids, so the registered-split membership check is switched off here. The check
    itself is tested against real registered ids and refused synthetic ones in test_guard_round7 (G4)."""
    monkeypatch.setattr(guard, "require_registered", lambda *a, **k: None)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _missed(n: int) -> pd.DataFrame:
    return pd.DataFrame({
        "image_id": [f"img{i}" for i in range(n)], "group": [f"g{i}" for i in range(n)],
        "subtype": ["MEL"] * n, "score": [0.01 * (i + 1) for i in range(n)],
    })


def _counts(n_missed: int, n_cancers: int) -> pd.DataFrame:
    return pd.DataFrame([{"subtype": "MEL", "n_cancers": n_cancers, "n_missed": n_missed, "miss_rate": n_missed / n_cancers,
                          "miss_low": 0.0, "miss_high": 1.0, "refer_all": n_cancers < 45}])


def _read(image_id: str) -> np.ndarray:
    """A synthetic grey tile. Not a lesion image."""
    rng = np.random.default_rng(abs(hash(image_id)) % (2**32))
    return rng.integers(90, 160, size=(12, 16, 3), dtype=np.uint8)


def _heat(image_id: str, image: np.ndarray) -> np.ndarray:
    return np.outer(np.linspace(0, 1, image.shape[0]), np.linspace(0, 1, image.shape[1]))


def test_every_missed_cancer_is_read_at_draw_time_and_negatives_never(tmp_path):
    reads = []

    def reader(image_id):
        reads.append(image_id)
        return _read(image_id)

    missed = _missed(5)
    inp = f12_images.build_f12_input(missed, _counts(5, 300), 0.5, "isic2019", reader, _heat)
    assert sorted(reads) == sorted(missed.image_id)
    assert len(inp["groups"]["MEL"]["tiles"]) == 5
    assert inp["groups"]["MEL"]["n_cancers"] == 300


def test_under_n_min_type_keeps_its_misses_in_the_input(tmp_path):
    inp = f12_images.build_f12_input(_missed(3), _counts(3, 20), 0.5, "isic2019", _read, _heat)
    assert len(inp["groups"]["MEL"]["tiles"]) == 3
    assert inp["groups"]["MEL"]["n_cancers"] == 20


def test_draw_writes_pdf_and_png_from_synthetic_images(tmp_path):
    pdf = f12_images.draw_f12(_missed(4), _counts(4, 300), 0.5, "isic2019", _read, _heat,
                              tmp_path / "f12_synthetic", title="synthetic tiles", population="synthetic images")
    assert pdf.exists() and pdf.stat().st_size > 0
    assert (tmp_path / "f12_synthetic.png").exists()


def test_output_inside_the_repository_is_refused():
    out = REPO_ROOT / "reports" / "figures" / "must_not_exist_f12"
    with pytest.raises(ValueError, match="outside the repository"):
        f12_images.draw_f12(_missed(2), _counts(2, 300), 0.5, "isic2019", _read, _heat, out,
                            title="t", population="p")
    assert not (out.parent / "must_not_exist_f12.pdf").exists()


@pytest.mark.parametrize("dataset", ["ddi", "midas"])
def test_ddi_and_midas_are_refused_at_draw_time(dataset, tmp_path):
    with pytest.raises(ValueError, match="DDI and MIDAS"):
        f12_images.draw_f12(_missed(2), _counts(2, 300), 0.5, dataset, _read, _heat,
                            tmp_path / "bad", title="t", population="p")


def test_milk10k_is_refused_before_the_tag(tmp_path):
    with pytest.raises(ValueError, match="prereg-v1"):
        f12_images.draw_f12(_missed(2), _counts(2, 300), 0.5, "milk10k", _read, _heat,
                            tmp_path / "bad", title="t", population="p")


def test_a_non_miss_is_never_drawn(tmp_path):
    missed = _missed(2)
    missed.loc[0, "score"] = 0.9  # not below the threshold
    with pytest.raises(ValueError, match="not a miss"):
        f12_images.draw_f12(missed, _counts(2, 300), 0.5, "isic2019", _read, _heat,
                            tmp_path / "bad", title="t", population="p")
