"""Task 14A tests: figure toolkit F3-F11 (plan 7.2), built on invented data only."""
from __future__ import annotations

import copy
import math

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd
import pytest

from triage.config import load_study
from triage.figures import plots, style

FIGS = {
    "f3": (plots.f3, plots.EXAMPLE_F3),
    "f4": (plots.f4, plots.EXAMPLE_F4),
    "f5": (plots.f5, plots.EXAMPLE_F5),
    "f6": (plots.f6, plots.EXAMPLE_F6),
    "f7": (plots.f7, plots.EXAMPLE_F7),
    "f8": (plots.f8, plots.EXAMPLE_F8),
    "f9": (plots.f9, plots.EXAMPLE_F9),
    "f10": (plots.f10, plots.EXAMPLE_F10),
    "f11": (plots.f11, plots.EXAMPLE_F11),
}
PLANS = {
    "f3": plots.plan_f3,
    "f4": plots.plan_f4,
    "f5": plots.plan_f5,
    "f6": plots.plan_f6,
    "f7": plots.plan_f7,
    "f8": plots.plan_f8,
    "f9": plots.plan_f9,
    "f10": plots.plan_f10,
    "f11": plots.plan_f11,
}


def _f10_input(ns: list[int]) -> dict:
    """Invented tone groups with the given cancer counts. Small groups get NaN intervals."""
    n_min = load_study().n_min
    rows = []
    for i, n in enumerate(ns):
        small = n < n_min
        rows.append(
            {
                "group": f"group {i}",
                "n_pos": n,
                "threshold": 0.5,
                "miss_rate": math.nan if small else 0.05,
                "low": math.nan if small else 0.03,
                "high": math.nan if small else 0.08,
                "referral_rate": 1.0 if small else 0.4,
            }
        )
    return {"example": True, "rows": rows}


# T14.1 --------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(FIGS))
def test_T14_1_every_figure_writes_pdf_and_png(name, tmp_path):
    fn, example = FIGS[name]
    out = tmp_path / name
    pdf = fn(example, out)
    png = tmp_path / f"{name}.png"
    assert pdf == tmp_path / f"{name}.pdf"
    assert pdf.read_bytes().startswith(b"%PDF-") and pdf.stat().st_size > 0
    assert png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n") and png.stat().st_size > 0


def test_T14_1_agg_backend_is_used():
    assert matplotlib.get_backend().lower() == "agg"


# T14.2 --------------------------------------------------------------------------------------

def test_T14_2_waterfall_bars_sum_to_observed():
    bars = plots.waterfall_bars(plots.EXAMPLE_F6)
    labels = [b[0] for b in bars]
    assert labels == ["promised 5%", "source slack", "mix", "appearance", "observed"]
    start = bars[0][1]
    deltas = [v for _, v, kind in bars if kind == "delta"]
    observed = bars[-1][1]
    assert start + sum(deltas) == pytest.approx(observed, abs=1e-9)
    assert start == pytest.approx(load_study().beta)


def test_T14_2_waterfall_raises_when_parts_do_not_add_up(tmp_path):
    bad = copy.deepcopy(plots.EXAMPLE_F6)
    bad["mix"] = bad["mix"] + 0.01
    with pytest.raises(ValueError):
        plots.waterfall_bars(bad)
    with pytest.raises(ValueError):
        plots.f6(bad, tmp_path / "f6")
    assert not (tmp_path / "f6.pdf").exists()


# T14.3 --------------------------------------------------------------------------------------

def test_T14_3_small_groups_are_refer_everyone_with_no_point():
    n_min = load_study().n_min
    plan = plots.plan_f10(_f10_input([n_min - 1, n_min, 0]))
    kinds = [r["kind"] for r in plan.rows]
    assert kinds == ["refer_all", "point", "refer_all"]
    for row in plan.rows:
        if row["n"] < n_min:
            assert row["kind"] == "refer_all"
            assert row["points"] == []
            assert f"n={row['n']}" in row["label"]
        else:
            assert len(row["points"]) == 1


def test_T14_3_same_rule_for_f5_groups():
    n_min = load_study().n_min
    df = plots.EXAMPLE_F5.copy()
    df.attrs = dict(plots.EXAMPLE_F5.attrs)
    df["n_pos"] = [n_min - 1, n_min, 0][: len(df)] + [n_min] * max(0, len(df) - 3)
    plan = plots.plan_f5(df)
    for row, n in zip(plan.rows, df["n_pos"]):
        assert row["n"] == n
        if n < n_min:
            assert row["kind"] == "refer_all" and row["points"] == []
        else:
            assert row["kind"] == "point" and len(row["points"]) == 2


def test_T14_3_n_min_is_read_from_config_not_hard_coded(monkeypatch):
    # Moving the threshold must move the rule: a 45-cancer group becomes refer-everyone at n_min 46.
    real = load_study()
    shifted = real.model_copy(update={"n_min": real.n_min + 1})
    monkeypatch.setattr(plots, "load_study", lambda *a, **k: shifted)
    plan = plots.plan_f10(_f10_input([real.n_min]))
    assert plan.rows[0]["kind"] == "refer_all"


# T14.4 --------------------------------------------------------------------------------------

def _nan_low(example, col="low"):
    bad = copy.deepcopy(example)
    if isinstance(bad, dict):
        if "rows" in bad:
            bad["rows"] = [dict(r) for r in bad["rows"]]
            bad["rows"][0][col] = math.nan
        else:
            bad[col] = math.nan
    else:
        bad = bad.copy()
        bad.attrs = dict(example.attrs)
        bad.loc[bad.index[0], col] = math.nan
    return bad


@pytest.mark.parametrize(
    "fn, example, col",
    [
        (plots.f3, plots.EXAMPLE_F3, "miss_low"),
        (plots.f3, plots.EXAMPLE_F3, "miss_high"),
        (plots.f9, plots.EXAMPLE_F9, "low"),
        (plots.f9, plots.EXAMPLE_F9, "high"),
        (plots.f11, plots.EXAMPLE_F11, "low"),
        (plots.f5, plots.EXAMPLE_F5, "derm_low"),
        (plots.f10, plots.EXAMPLE_F10, "high"),
        (plots.f6, plots.EXAMPLE_F6, "observed_low"),
        (plots.f7, plots.EXAMPLE_F7, "miss_low"),
        (plots.f8, plots.EXAMPLE_F8, "low"),
    ],
)
def test_T14_4_missing_interval_raises_no_bare_point(fn, example, col, tmp_path):
    # Choose a row that is a real point (not refer-everyone) for the group figures.
    target = _nan_low(example, col)
    if fn is plots.f10:
        target = plots.EXAMPLE_F10.copy()
        target.attrs = dict(plots.EXAMPLE_F10.attrs)
        n_min = load_study().n_min
        target.loc[target.index[target["n_pos"] >= n_min][0], col] = math.nan
    if fn is plots.f5:
        target = example.copy()
        target.attrs = dict(example.attrs)
        n_min = load_study().n_min
        target.loc[target.index[target["n_pos"] >= n_min][0], col] = math.nan
    with pytest.raises(ValueError):
        fn(target, tmp_path / "bad")


def test_T14_4_missing_interval_column_raises(tmp_path):
    df = plots.EXAMPLE_F9.drop(columns=["low"])
    df.attrs = dict(plots.EXAMPLE_F9.attrs)
    with pytest.raises(ValueError):
        plots.f9(df, tmp_path / "bad")


# T14.5 --------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(FIGS))
def test_T14_5_example_input_is_stamped_in_pdf(name, tmp_path):
    fn, example = FIGS[name]
    pdf = fn(example, tmp_path / name)
    assert b"EXAMPLE" in pdf.read_bytes()


@pytest.mark.parametrize("name", sorted(PLANS))
def test_T14_5_example_flag_set_on_plan(name):
    assert PLANS[name](FIGS[name][1]).example is True


@pytest.mark.parametrize("name", sorted(PLANS))
def test_T14_5_example_stamp_is_visible_on_the_figure(name):
    fig = style.build(PLANS[name](FIGS[name][1]), getattr(plots, f"_draw_{name}"))
    try:
        assert "EXAMPLE" in [t.get_text() for t in fig.texts]
    finally:
        plt.close(fig)


def test_T14_5_real_figure_has_no_visible_stamp():
    real = copy.deepcopy(plots.EXAMPLE_F3)
    real["example"] = False
    fig = style.build(plots.plan_f3(real), plots._draw_f3)
    try:
        assert "EXAMPLE" not in [t.get_text() for t in fig.texts]
    finally:
        plt.close(fig)


def test_T14_5_real_result_is_never_stamped(tmp_path):
    real = copy.deepcopy(plots.EXAMPLE_F3)
    real["example"] = False
    pdf = plots.f3(real, tmp_path / "real")
    assert b"EXAMPLE" not in pdf.read_bytes()
    assert plots.plan_f3(real).example is False


def test_T14_5_example_flag_is_required(tmp_path):
    no_flag = {"rows": plots.EXAMPLE_F3["rows"]}
    with pytest.raises(ValueError):
        plots.f3(no_flag, tmp_path / "noflag")
    frame = plots.EXAMPLE_F4.copy()
    frame.attrs = {}
    with pytest.raises(ValueError):
        plots.f4(frame, tmp_path / "noflag_df")


# T14.6 --------------------------------------------------------------------------------------

@pytest.mark.parametrize("dataset", ["DDI", "ddi", "Ddi", "MIDAS", "midas", "Midas", "unknown-set"])
def test_T14_6_f12_guard_refuses_ddi_midas_and_unknown(dataset):
    with pytest.raises(ValueError):
        plots.f12_guard(dataset)


@pytest.mark.parametrize("dataset", ["ISIC", "isic", "MILK10k"])
def test_T14_6_f12_guard_allows_isic_and_milk10k(dataset):
    plots.f12_guard(dataset)


@pytest.mark.parametrize(
    "fn, example, col",
    [
        (plots.f3, plots.EXAMPLE_F3, "referral_rate"),
        (plots.f5, plots.EXAMPLE_F5, "derm_referral"),
        (plots.f5, plots.EXAMPLE_F5, "clin_referral"),
        (plots.f6, plots.EXAMPLE_F6, "referral_rate"),
        (plots.f7, plots.EXAMPLE_F7, "referral_rate"),
        (plots.f8, plots.EXAMPLE_F8, "referral_rate"),
        (plots.f9, plots.EXAMPLE_F9, "referral_rate"),
        (plots.f10, plots.EXAMPLE_F10, "referral_rate"),
    ],
)
def test_T14_4_missing_referral_rate_raises(fn, example, col, tmp_path):
    with pytest.raises(ValueError):
        fn(_nan_low(example, col), tmp_path / "bad")


# Referral rate beside every miss rate -------------------------------------------------------

@pytest.mark.parametrize("name", ["f3", "f4", "f5", "f7", "f8", "f9", "f10"])
def test_referral_rate_shown_beside_miss_rate(name):
    plan = PLANS[name](FIGS[name][1])
    assert any("referral rate" in p for p in plan.panels)


def test_referral_rate_shown_beside_miss_rate_in_f6():
    plan = plots.plan_f6(plots.EXAMPLE_F6)
    assert any("referral rate" in n for n in plan.notes)


# Style --------------------------------------------------------------------------------------

def test_promised_line_label_comes_from_config():
    assert style.promised_label() == f"promised {load_study().beta * 100:g}%"
    assert style.promised_label() == "promised 5%"


def test_widths_are_print_sizes():
    assert style.SINGLE_IN == pytest.approx(3.5)
    assert style.DOUBLE_IN == pytest.approx(7.2)
