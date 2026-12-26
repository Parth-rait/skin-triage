"""Display rulings (review-14, part B stage 2, "Display rulings" 1 to 4). Synthetic data for the rules; the real
registry/results copies are checked against their recorded checksums.

1. F3: a line with its band; markers only when there are 15 points or fewer.
2. Plain names for datasets and models ("ISIC 2019", "DINOv2", "EfficientNet-B3", "PanDerm").
3. Titles computed from the data: F11 overstates / understates / matches; F3 names the referral rate at the largest
   threshold whose measured miss rate is at most 5%, with a neutral title when there is none. The F3 caption says the
   threshold was picked on the same test set.
4. registry/results/ holds the three models' aggregate tables under their names, with SHA256SUMS.txt; make draws
   DINOv2's F3, F4 and F11 from them; no per-image column.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from triage.figures import guard, make, plots

REPO = Path(__file__).resolve().parents[2]
MODELS = ("dinov2_vitb14", "effnet_b3", "panderm_base")
RESULT_STEMS = ("f3_tradeoff", "f4_repeats", "f4_summary", "f11_reliability")


def _frame(df: pd.DataFrame, title: str = "t", population: str = "p") -> pd.DataFrame:
    df = df.copy()
    df.attrs = {"example": False, "title": title, "population": population}
    return df


def _f3_table(n: int) -> pd.DataFrame:
    thresholds = np.round(np.linspace(0.0, 1.0, n), 2)
    miss = np.linspace(0.0, 0.4, n)
    ref = np.linspace(0.9, 0.1, n)
    return pd.DataFrame({"threshold": thresholds, "miss_rate": miss, "miss_low": np.maximum(miss - 0.01, 0),
                         "miss_high": miss + 0.01, "referral_rate": ref, "referral_low": ref - 0.01,
                         "referral_high": ref + 0.01})


# 1. F3 markers -----------------------------------------------------------------------------------------------

def test_f3_draws_markers_only_for_fifteen_points_or_fewer():
    assert plots.plan_f3(_frame(_f3_table(101))).markers is False
    assert plots.plan_f3(_frame(_f3_table(16))).markers is False
    assert plots.plan_f3(_frame(_f3_table(15))).markers is True
    assert plots.plan_f3(_frame(_f3_table(10))).markers is True


# 3. F3 title: the referral rate at the largest threshold whose miss rate is at most 5% -----------------------

def test_f3_drawn_line_has_points_only_for_fifteen_points_or_fewer():
    import matplotlib.pyplot as plt

    for n, marked in ((101, False), (15, True)):
        fig = plt.figure()
        try:
            plots._draw_f3(plots.plan_f3(_frame(_f3_table(n))), fig)
            marker = fig.axes[0].lines[0].get_marker()
        finally:
            plt.close(fig)
        assert (marker == "o") is marked, (n, marker)


def test_f3_finding_names_the_referral_rate_at_the_largest_threshold_with_misses_at_most_5_percent():
    df = pd.DataFrame({"threshold": [0.2, 0.4, 0.6], "miss_rate": [0.03, 0.05, 0.06],
                       "referral_rate": [0.8, 0.557, 0.4]})
    # 55.7% rounds to 56 (a truncation to 55 would be wrong)
    assert plots.f3_finding(df) == "On ISIC 2019, missing at most 5% of cancers means referring about 56% of lesions"


def test_f3_finding_is_neutral_when_no_threshold_keeps_misses_at_5_percent_or_below():
    df = pd.DataFrame({"threshold": [0.2, 0.4], "miss_rate": [0.07, 0.09], "referral_rate": [0.8, 0.5]})
    title = plots.f3_finding(df)
    assert "no tested threshold" in title and "about" not in title


# 3. F11 title: overstates / understates / matches -------------------------------------------------------------

def _f11_rows(predicted: float, observed: float, n: int = 1000) -> pd.DataFrame:
    """Two bins of n/2 rows, each with the observed rate `observed` (so the pooled rate is `observed`)."""
    half = n // 2
    return pd.DataFrame({"dataset": ["isic2019"] * 2, "predicted": [predicted, predicted],
                         "observed": [observed, observed], "low": [0.0, 0.0], "high": [1.0, 1.0],
                         "n": [half, n - half]})


def test_f11_finding_says_overstates_when_the_mean_prediction_is_above_the_observed_interval():
    assert plots.f11_finding(_f11_rows(0.30, 0.10), "DINOv2") == \
        "The DINOv2 score overstates cancer risk on ISIC 2019"


def test_f11_finding_says_understates_when_the_mean_prediction_is_below_the_observed_interval():
    assert plots.f11_finding(_f11_rows(0.05, 0.30), "DINOv2") == \
        "The DINOv2 score understates cancer risk on ISIC 2019"


def test_f11_finding_says_matches_when_the_mean_prediction_is_inside_the_observed_interval():
    assert plots.f11_finding(_f11_rows(0.10, 0.10), "DINOv2") == \
        "The DINOv2 score matches cancer risk on ISIC 2019"


def test_f11_finding_compares_with_the_interval_not_the_point_estimate():
    # 0.09 is below the observed point 0.10 but inside its Wilson interval (about 0.083 to 0.120): it matches
    assert plots.f11_finding(_f11_rows(0.09, 0.10), "DINOv2") == \
        "The DINOv2 score matches cancer risk on ISIC 2019"


# 2. plain names -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("internal, plain", [
    ("isic2019", "ISIC 2019"), ("dinov2_vitb14", "DINOv2"), ("effnet_b3", "EfficientNet-B3"),
    ("panderm_base", "PanDerm"),
])
def test_display_names_are_plain(internal, plain):
    assert plots.display_name(internal) == plain


def test_f3_caption_says_the_threshold_was_picked_on_the_same_test_set():
    caption = plots.F3_PICKED_CAPTION.lower()
    assert "picked on the same isic 2019 test set" in caption
    assert "not the calibrated rule" in caption


def test_f11_panel_title_uses_the_plain_dataset_name():
    import matplotlib.pyplot as plt

    df = _f11_rows(0.10, 0.10)
    df.attrs = {"example": False, "title": "t", "population": "p", "n_rows": {"isic2019": 1000}}
    fig = plt.figure()
    try:
        plots._draw_f11(plots.plan_f11(df), fig)
        titles = [ax.get_title() for ax in fig.axes]
    finally:
        plt.close(fig)
    assert "ISIC 2019 (n=1000)" in titles


def test_make_takes_the_f3_and_f11_titles_from_the_data(tmp_path, monkeypatch):
    seen: dict = {}

    def recorder(name):
        def draw(frame, out):
            seen[name] = frame.attrs["title"]
            return Path(str(out) + ".pdf")
        return draw

    monkeypatch.setattr(make.plots, "f3", recorder("f3"))
    monkeypatch.setattr(make.plots, "f11", recorder("f11"))
    make.run(["f3", "f11"], tmp_path, repo_root=REPO)
    f3 = pd.read_csv(REPO / "registry" / "results" / "f3_tradeoff_dinov2_vitb14.csv")
    f11 = pd.read_csv(REPO / "registry" / "results" / "f11_reliability_dinov2_vitb14.csv")
    assert seen["f3"] == plots.f3_finding(f3)
    assert seen["f11"] == plots.f11_finding(f11, "DINOv2")


# 4. registry results ---------------------------------------------------------------------------------------------

def test_result_names_for_all_three_models_are_on_the_fixed_list():
    for model in MODELS:
        for stem in RESULT_STEMS:
            name = f"{stem}_{model}.csv"
            assert name in guard.RESULT_NAMES, name
            guard.result_name_ok(name)


def test_make_draws_dinov2_f3_f4_and_f11_from_the_registry_results_by_default():
    assert make.SOURCES["f3"][0] == ("registry/results/f3_tradeoff_dinov2_vitb14.csv",)
    assert make.SOURCES["f11"][0] == ("registry/results/f11_reliability_dinov2_vitb14.csv",)
    assert set(make.SOURCES["f4"][0]) == {"registry/results/f4_repeats_dinov2_vitb14.csv",
                                          "registry/results/f4_summary_dinov2_vitb14.csv"}
    assert {"f1", "f2", "f3", "f4", "f11"} <= set(make.DEFAULT_FIGURES)


def test_registry_results_match_their_recorded_checksums_and_have_no_per_image_column():
    sums = REPO / "registry" / "results" / "SHA256SUMS.txt"
    assert sums.exists(), "registry/results/SHA256SUMS.txt is missing"
    recorded = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.strip().partition("  ")
        recorded[name] = digest
    assert set(recorded) == {f"{s}_{m}.csv" for m in MODELS for s in RESULT_STEMS}
    for name, digest in recorded.items():
        path = REPO / "registry" / "results" / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
        columns = set(pd.read_csv(path, nrows=1).columns)
        assert not columns & set(guard.PER_IMAGE_COLUMNS), name
