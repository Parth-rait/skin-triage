"""Task 14B round 6 tests (coordinator, review-14 part B round 5, rulings 1 to 3).

- Ruling 1: EXAMPLE F9 is one frozen run of the real threshold code (triage.guarantee). With the number of labelled
  cancers k growing, the threshold moves UP, so misses rise and referrals fall, staying below 5%. plan_f9
  refuses an input whose misses fall or whose referrals rise as k grows.
- Ruling 2: compute.f11_table writes the number of rows into the results table (column rows_in_dataset); make.py reads
  that column and never sums the bins to get the printed n.
Invented data only, except the committed count file, which is not read here.
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pandas as pd
import pytest

from triage.figures import compute, plots

REPO_ROOT = Path(__file__).resolve().parents[2]


def _scores(n_pos: int, n_neg: int, seed: int, split: str = "test") -> pd.DataFrame:
    """Invented ISIC rows, one image per group, every cancer confirmed. Synthetic scores only."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_pos + n_neg):
        y = 1 if i < n_pos else 0
        rows.append({
            "image_id": f"{split}{seed}_img{i}", "group": f"{split}{seed}_g{i}", "split": split,
            "dataset": "isic2019", "usable_for": "all", "y": y, "subtype": "MEL" if y else "NONE",
            "confirmed": True, "score": float(np.clip(rng.normal(0.6 if y else 0.2, 0.15), 0, 1)),
            "pipeline_hash": "a" * 64,
        })
    return pd.DataFrame(rows)


def _f9_rows(frame) -> list[dict]:
    return sorted(frame.to_dict("records") if hasattr(frame, "to_dict") else frame, key=lambda r: r["k"])


def test_example_f9_starts_at_the_registered_minimum_and_stays_below_the_promise():
    rows = _f9_rows(plots.EXAMPLE_F9)
    assert rows[0]["k"] == 45
    assert all(r["miss_rate"] < 0.05 for r in rows)


def test_example_f9_misses_rise_and_referrals_fall_as_k_grows():
    rows = _f9_rows(plots.EXAMPLE_F9)
    misses = [r["miss_rate"] for r in rows]
    refs = [r["referral_rate"] for r in rows]
    assert all(b >= a for a, b in zip(misses, misses[1:]))
    assert all(b <= a for a, b in zip(refs, refs[1:]))


def test_example_f9_intervals_bracket_their_points():
    for r in _f9_rows(plots.EXAMPLE_F9):
        assert r["low"] <= r["miss_rate"] <= r["high"], r["k"]
        assert r["referral_low"] <= r["referral_rate"] <= r["referral_high"], r["k"]


def _f9_with(miss=None, ref=None) -> pd.DataFrame:
    """The EXAMPLE F9 rows with one column replaced (intervals re-centred on the new values), as a real-flagged frame."""
    rows = sorted(plots.EXAMPLE_F9.to_dict("records"), key=lambda r: r["k"])
    for i, r in enumerate(rows):
        if miss is not None:
            r.update(miss_rate=miss[i], low=max(0.0, miss[i] - 0.03), high=miss[i] + 0.03)
        if ref is not None:
            r.update(referral_rate=ref[i], referral_low=max(0.0, ref[i] - 0.04), referral_high=min(1.0, ref[i] + 0.04))
    frame = pd.DataFrame(rows)
    frame.attrs = {"example": False, "title": "F9 test title", "population": "test"}
    return frame


# Round 6 ruling (review-14 part B round 6): refuse only when, from the smallest to the largest k, BOTH rates fall
# and both pairs of intervals do not overlap. With more cancers the threshold moves UP, so misses rise and referrals
# fall; a dip in between is allowed because tolerated misses go up in steps.

def _old_impossible_f9() -> pd.DataFrame:
    """The round-4 example that cannot happen: misses 12% to 3.5% and referrals 95% to 28% as k grows, intervals apart."""
    rows = []
    for k, r, m in zip([45, 60, 77, 100, 150, 200, 300, 400], [0.95, 0.85, 0.75, 0.65, 0.50, 0.42, 0.33, 0.28],
                       [0.12, 0.09, 0.07, 0.06, 0.05, 0.045, 0.04, 0.035]):
        rows.append({"k": k, "miss_rate": m, "low": max(0.0, m - 0.03), "high": m + 0.03,
                     "referral_rate": r, "referral_low": max(0.0, r - 0.04), "referral_high": min(1.0, r + 0.04)})
    frame = pd.DataFrame(rows)
    frame.attrs = {"example": False, "title": "F9 test title", "population": "test"}
    return frame


def test_f9_old_impossible_example_is_refused():
    with pytest.raises(ValueError, match="k"):
        plots.plan_f9(_old_impossible_f9())


def test_f9_true_expected_curve_is_accepted():
    """The exchangeable expectation (r + 1) / (k + 1), with r = tolerated misses from the study config, for
    k = 45, 60, 80, 100, 150, 200, 300, 400. It dips between 45 and 60 (2.2% to 1.6%) and then rises. Referral values are
    the frozen run's, so referrals fall overall. Both rates fall overall only if the misses fall, and here they rise."""
    from triage.config import load_study
    from triage.guarantee.threshold import tolerated_misses

    cfg = load_study()
    ks = [45, 60, 80, 100, 150, 200, 300, 400]
    frozen = {r["k"]: r for r in _f9_rows(plots.EXAMPLE_F9)}
    rows = []
    for k in ks:
        expected = (tolerated_misses(k, beta=cfg.beta, delta=cfg.delta) + 1) / (k + 1)
        ref = frozen[k]
        rows.append({"k": k, "miss_rate": expected, "low": max(0.0, expected - 0.01), "high": expected + 0.01,
                     "referral_rate": ref["referral_rate"], "referral_low": ref["referral_low"],
                     "referral_high": ref["referral_high"]})
    frame = pd.DataFrame(rows)
    frame.attrs = {"example": False, "title": "F9 test title", "population": "test"}
    assert plots.plan_f9(frame) is not None
    misses = [r["miss_rate"] for r in rows]
    assert misses[1] < misses[0]  # the dip the old rule wrongly refused
    assert misses[-1] > misses[0]


def test_f9_both_rates_falling_with_overlapping_intervals_is_accepted():
    """Both rates fall from the smallest to the largest k, but the intervals overlap, so the data may be noise."""
    frame = _old_impossible_f9()
    # misses: first interval 0.03 to 0.15, last 0.02 to 0.065 (they overlap, 0.03 to 0.065)
    frame.loc[frame.index[0], "low"] = 0.03
    frame.loc[frame.index[-1], "low"] = 0.02
    # referrals: first 0.30 to 0.99, last 0.20 to 0.40 (they overlap, 0.30 to 0.40)
    frame.loc[frame.index[0], "referral_low"] = 0.30
    frame.loc[frame.index[-1], "referral_low"] = 0.20
    frame.loc[frame.index[-1], "referral_high"] = 0.40
    assert plots.plan_f9(frame) is not None


# Ruling 2: the row count comes from compute, and make.py does not sum the bins -----------------------------

def test_f11_table_states_the_row_count_of_its_dataset_in_every_row():
    test = _scores(100, 400, 201)
    table = compute.f11_table(test, bins=5)
    rows = compute.biopsy_rows(test, "test")
    assert "rows_in_dataset" in table.columns
    assert (table["rows_in_dataset"] == len(rows)).all()


def test_make_f11_branch_reads_the_row_count_and_does_not_sum_the_bins():
    text = (REPO_ROOT / "src" / "triage" / "figures" / "make.py").read_text(encoding="utf-8")
    start = text.index('else:  # f11')
    branch = text[start:text.index("    return made", start)]
    assert "rows_in_dataset" in branch
    assert not re.search(r"groupby\([^)]*\)\[\"n\"\]\.sum\(\)", branch)
    assert ".sum()" not in branch


def test_make_refuses_an_f11_results_table_without_the_row_count(tmp_path):
    # Ruling 2 guard: make.py takes the printed n from rows_in_dataset; a table without it is refused, not summed.
    from triage.figures import compute
    from triage.figures import make

    repo = tmp_path / "repo"
    (repo / "registry" / "splits").mkdir(parents=True)
    test = _scores(120, 280, 202)
    table = compute.f11_table(test, bins=5).drop(columns=["rows_in_dataset"])
    compute.write_results(repo / "registry" / "results", {"f11_reliability_dinov2_vitb14.csv": table})
    with pytest.raises(make.MakeError, match="rows_in_dataset"):
        make.run(["f11"], tmp_path / "out", repo_root=repo)
