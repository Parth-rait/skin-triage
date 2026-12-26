"""Rebuilds the numbers quoted in registry/prereg.md from the study modules' JSON output (review-15 round, item 4).

Each function is checked on a small synthetic case with a hand value, and the real counts are checked where the
draft quotes them. No score file is read.
"""
from __future__ import annotations

import json

import pytest

from triage.study import report_numbers as rn


def _repair_row(option, alpha, g, power, kind="none", label="grid", rule="one_sided"):
    return {"option": option, "rule": rule, "alpha": alpha, "kind": kind, "g_label": label, "g_points": g,
            "power": power, "appearance": kind, "truth_mean": 0.0}


def test_b_crossing_interpolates_the_80_percent_power_point_linearly():
    rows = [_repair_row("B", 0.05, -1.0, 0.9), _repair_row("B", 0.05, 0.0, 0.5)]
    # 0.9 at -1 and 0.5 at 0: 0.8 is reached at -1 + (0.9 - 0.8) / (0.9 - 0.5) = -0.75
    assert rn.b_crossing(rows, alpha=0.05) == pytest.approx(-0.75, abs=1e-12)


def test_b_crossing_is_none_when_the_grid_never_reaches_80_percent_from_above():
    rows = [_repair_row("B", 0.05, -1.0, 0.7), _repair_row("B", 0.05, 0.0, 0.5)]
    assert rn.b_crossing(rows, alpha=0.05) is None


def test_null_boundary_matches_the_exact_tail_for_all_eligible_cancers():
    out = {(r["label"], round(r["alpha"], 4)): r["null_boundary_false_alarm"] for r in rn.null_boundary()}
    assert out[("all eligible cancers", 0.05)] == pytest.approx(0.04729, abs=5e-5)
    assert out[("all eligible cancers", round(0.05 / 3, 4))] == pytest.approx(0.01653, abs=5e-5)


def test_unit_mix_reproduces_the_brief_image_mix_term():
    # brief's 1,089 images (52 MEL, 845 BCC, 192 SCC) against the DINOv2 full-train source shares and miss rates
    counts = {"MEL": 52, "BCC": 845, "SCC": 192}
    s = {"MEL": 0.5698296836982968, "BCC": 0.34647201946472017, "SCC": 0.08369829683698297}
    mr = {"MEL": 0.07002561912894961, "BCC": 0.004213483146067416, "SCC": 0.023255813953488372}
    assert rn.unit_mix(counts, s, mr) == pytest.approx(-0.032596, abs=5e-6)


def test_milk_header_check_finds_no_patient_column_in_the_training_metadata():
    header = ("lesion_id,image_type,isic_id,attribution,copyright_license,image_manipulation,age_approx,sex,"
              "skin_tone_class,site")
    out = rn.milk_header_check(header)
    assert out["patient_like"] == []
    assert "isic_id" in out["columns"]


def test_natural_table_has_one_row_per_appearance_and_the_truth_in_points():
    rows = []
    for appearance in ("none", "mel +5"):
        for option in ("A", "B", "C"):
            for rule in ("one_sided", "tost"):
                for alpha in (0.05, 0.05 / 3):
                    rows.append({"option": option, "rule": rule, "alpha": alpha, "appearance": appearance,
                                 "power": 0.5, "truth_mean": -0.0375})
    text = rn.natural_table(rows, scale_label="test scale")
    lines = text.splitlines()
    assert sum(1 for line in lines if line.startswith("none")) == 1
    assert sum(1 for line in lines if line.startswith("mel +5")) == 1
    assert "-3.75" in text


def test_camera_assembly_sorts_by_shift_then_rho(tmp_path):
    for name, delta, rho in (("a.json", 0.2, 0.5), ("b.json", 0.0, 0.7), ("c.json", 0.0, 0.5)):
        (tmp_path / name).write_text(json.dumps({"basis": "x", "runs": 1, "rounds": 1, "seed": 1,
                                                 "rows": [{"camera_shift_sd": delta, "rho": rho, "power": 0.1}]}))
    out = rn.assemble_camera(sorted(tmp_path.glob("*.json")))
    keys = [(r["camera_shift_sd"], r["rho"]) for r in out["rows"]]
    assert keys == [(0.0, 0.5), (0.0, 0.7), (0.2, 0.5)]
    assert out["cells"] == 3


def test_smallest_difference_rows_use_the_module_function_on_each_alternative_grid():
    rows = []
    for d, power in ((0.0, 0.05), (0.2, 0.6), (0.4, 1.0)):
        for alpha in (0.05,):
            rows.append({"d_dino": d, "rho": 0.5, "s0": 0.2, "alpha": alpha, "power": power,
                         "truth_diff_dino": d / 10.0, "scenario": "alternative: x"})
    out = rn.smallest_differences(rows)
    assert len(out) == 1
    assert out[0]["d_star"] == pytest.approx(0.2 + 0.2 * (0.8 - 0.6) / (1.0 - 0.6), abs=1e-12)


def test_patient_summary_counts_patients_with_two_types_and_units_by_type():
    composition = [{"counts": {"MEL": 1, "BCC": 0, "SCC": 0}},
                   {"counts": {"MEL": 0, "BCC": 1, "SCC": 1}},
                   {"counts": {"MEL": 0, "BCC": 2, "SCC": 0}}]
    out = rn.patient_summary(composition)
    assert out["patients"] == 3
    assert out["patients_with_two_types"] == 1
    assert out["units_by_type"] == {"MEL": 1, "BCC": 3, "SCC": 1}
