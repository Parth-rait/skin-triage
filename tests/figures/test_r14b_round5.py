"""Task 14B round 5 tests (coordinator message after review-14 round 4): the EXAMPLE figures must be possible.

- F3: a miss rate cannot fall as the threshold rises, and a referral rate cannot rise (plan_f3 raises otherwise).
- F4: the observed share in the notes is the share of the plotted repeats above beta, and n_repeats is the row count.
  The example numbers come from one synthetic run of compute.f4_repeats (frozen), so they agree with each other.
- F11: the printed n of each dataset is the sum of its bins.
- F5 to F13: every example interval brackets its own point, parts add up, and each figure's meaning holds.
Invented data only. No real score, image or count is read here.
"""
from __future__ import annotations

import copy

import matplotlib

matplotlib.use("Agg")

import pytest

from triage.config import load_study
from triage.figures import plots

BETA = load_study().beta


def _rows(frame_or_dict):
    return frame_or_dict if isinstance(frame_or_dict, list) else frame_or_dict["rows"]


# F3 -------------------------------------------------------------------------------------------------------

def test_example_f3_misses_never_fall_and_referrals_never_rise_with_the_threshold():
    rows = sorted(_rows(plots.EXAMPLE_F3), key=lambda r: r["threshold"])
    misses = [r["miss_rate"] for r in rows]
    refs = [r["referral_rate"] for r in rows]
    assert all(b >= a for a, b in zip(misses, misses[1:]))
    assert all(b <= a for a, b in zip(refs, refs[1:]))


def _f3_with(miss=None, ref=None) -> dict:
    inp = copy.deepcopy(plots.EXAMPLE_F3)
    rows = inp["rows"]
    for i, r in enumerate(rows):
        if miss is not None:
            m = miss[i]
            r.update(miss_rate=m, miss_low=max(0.0, m - 0.03), miss_high=m + 0.04)
        if ref is not None:
            x = ref[i]
            r.update(referral_rate=x, referral_low=max(0.0, x - 0.05), referral_high=min(1.0, x + 0.05))
    return inp


def test_f3_plan_raises_when_the_miss_rate_falls_as_the_threshold_rises():
    misses = [r["miss_rate"] for r in plots.EXAMPLE_F3["rows"]]
    with pytest.raises(ValueError, match="threshold"):
        plots.plan_f3(_f3_with(miss=list(reversed(misses))))


def test_f3_plan_raises_when_the_referral_rate_rises_as_the_threshold_rises():
    refs = [r["referral_rate"] for r in plots.EXAMPLE_F3["rows"]]
    with pytest.raises(ValueError, match="threshold"):
        plots.plan_f3(_f3_with(ref=list(reversed(refs))))


# F4 -------------------------------------------------------------------------------------------------------

def _f4_with(**attrs):
    frame = plots.EXAMPLE_F4.copy()
    frame.attrs = {**plots.EXAMPLE_F4.attrs, **attrs}
    return frame


def test_f4_example_observed_share_is_the_share_of_its_own_plotted_repeats():
    observed = float((plots.EXAMPLE_F4["miss_rate"] > BETA).mean())
    assert plots.EXAMPLE_F4.attrs["observed_share_above_beta"] == pytest.approx(observed, abs=1e-12)


def test_f4_example_is_one_frozen_run_with_consistent_counts():
    attrs = plots.EXAMPLE_F4.attrs
    assert attrs["n_repeats"] == len(plots.EXAMPLE_F4) == 40
    assert attrs["tied_cancer_scores"] == 0
    for key in ("expected_share_above_beta", "design_share_above_beta"):
        assert 0.0 <= attrs[key] <= 1.0
    assert attrs["design_share_above_beta"] <= 0.10 + 1e-12


def test_f4_plan_raises_when_the_observed_share_disagrees_with_the_rows():
    with pytest.raises(ValueError, match="observed"):
        plots.plan_f4(_f4_with(observed_share_above_beta=0.5))


def test_f4_plan_raises_when_n_repeats_is_not_the_row_count():
    with pytest.raises(ValueError, match="repeats"):
        plots.plan_f4(_f4_with(n_repeats=41))


def test_f4_title_is_the_round_5_wording():
    assert plots.EXAMPLE_TITLES["F4"] == "Measured miss rates vary widely between calibrations, even when nothing changes"


# F11 ------------------------------------------------------------------------------------------------------

def test_f11_printed_n_is_the_sum_of_each_datasets_bins():
    rows = plots.EXAMPLE_F11.to_dict("records") if hasattr(plots.EXAMPLE_F11, "to_dict") else plots.EXAMPLE_F11
    for ds in ("dataset A", "dataset B"):
        assert sum(int(r["n"]) for r in rows if r["dataset"] == ds) == plots.EXAMPLE_F11.attrs["n_rows"][ds]


def test_f11_plan_raises_when_the_bins_do_not_add_up_to_the_printed_n():
    frame = plots.EXAMPLE_F11.copy()
    frame.attrs = {**plots.EXAMPLE_F11.attrs, "n_rows": {"dataset A": 401, "dataset B": 400}}
    with pytest.raises(ValueError, match="bins"):
        plots.plan_f11(frame)


# Every other EXAMPLE: the numbers must be possible ----------------------------------------------------------

def _bracket(point, low, high) -> bool:
    import math

    if point is None or (isinstance(point, float) and math.isnan(point)):
        return True
    if any(v is None or (isinstance(v, float) and math.isnan(v)) for v in (low, high)):
        return False
    return low - 1e-12 <= point <= high + 1e-12


def test_f5_each_point_lies_inside_its_own_interval():
    for _, r in plots.EXAMPLE_F5.iterrows():
        for side in ("derm", "clin"):
            assert _bracket(r[f"{side}_mr"], r[f"{side}_low"], r[f"{side}_high"]), (r.model, r.cancer_type, side)
            assert _bracket(r[f"{side}_referral"], r[f"{side}_referral_low"], r[f"{side}_referral_high"])


def test_f6_parts_add_to_the_excess_and_the_observed_rate_sits_in_its_interval():
    e = plots.EXAMPLE_F6
    assert e["mix"] + e["appearance"] + e["source_slack"] == pytest.approx(e["excess"], abs=1e-9)
    assert e["observed_low"] <= 0.05 + e["excess"] <= e["observed_high"]
    assert _bracket(e["referral_rate"], e["referral_low"], e["referral_high"])


def test_f7_before_and_after_points_lie_inside_their_intervals():
    for r in plots.EXAMPLE_F7["rows"]:
        assert _bracket(r["miss_rate"], r["miss_low"], r["miss_high"]), r["stage"]
        assert _bracket(r["referral_rate"], r["referral_low"], r["referral_high"]), r["stage"]


def test_f8_each_difference_lies_inside_its_interval():
    for _, r in plots.EXAMPLE_F8.iterrows():
        assert _bracket(r["diff"], r["low"], r["high"]), r["model"]
        assert _bracket(r["referral_rate"], r["referral_low"], r["referral_high"]), r["model"]


def test_f9_points_lie_inside_their_intervals_and_misses_rise_with_more_labels():
    # Round 6 correction: with more cancers the threshold moves UP, so misses rise and referrals fall. See round 6.
    frame = plots.EXAMPLE_F9.sort_values("k")
    for _, r in frame.iterrows():
        assert _bracket(r["miss_rate"], r["low"], r["high"]), r["k"]
        assert _bracket(r["referral_rate"], r["referral_low"], r["referral_high"]), r["k"]
    assert (frame["miss_rate"].diff().dropna() >= 0).all()


def test_f10_points_lie_inside_their_intervals_and_small_groups_have_no_point():
    for _, r in plots.EXAMPLE_F10.iterrows():
        if r["n_pos"] < load_study().n_min:
            assert r["referral_rate"] == 1.0  # refer everyone, no miss rate drawn
        else:
            assert _bracket(r["miss_rate"], r["low"], r["high"]), r["group"]
            assert _bracket(r["referral_rate"], r["referral_low"], r["referral_high"]), r["group"]


def test_f12_every_drawn_miss_scores_below_its_threshold():
    threshold = plots.EXAMPLE_F12["threshold"]
    for name, group in plots.EXAMPLE_F12["groups"].items():
        for tile in group["tiles"]:
            assert tile["score"] < threshold, name
        assert len(group["tiles"]) <= group["n_cancers"], name


def test_f13_camera_is_one_of_the_two_cameras():
    assert set(plots.EXAMPLE_F13["camera"]) <= {"dermoscopy", "clinical"}
