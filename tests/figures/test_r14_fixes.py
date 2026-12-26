"""R14 cycle-0 fixes (registry/decisions/review-14.md). Each test names the finding it covers."""
from __future__ import annotations

import copy
import math

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from matplotlib.colors import to_hex
from matplotlib.text import Text

from triage.config import load_study
from triage.figures import plots, style

PARTS = ("mix", "appearance", "source_slack", "excess")
PLANS = {
    "f3": plots.plan_f3, "f4": plots.plan_f4, "f5": plots.plan_f5, "f6": plots.plan_f6,
    "f7": plots.plan_f7, "f8": plots.plan_f8, "f9": plots.plan_f9, "f10": plots.plan_f10,
    "f11": plots.plan_f11,
}
DRAWS = {name: getattr(plots, f"_draw_{name}") for name in PLANS}
INPUTS = {
    "f3": plots.EXAMPLE_F3, "f4": plots.EXAMPLE_F4, "f5": plots.EXAMPLE_F5, "f6": plots.EXAMPLE_F6,
    "f7": plots.EXAMPLE_F7, "f8": plots.EXAMPLE_F8, "f9": plots.EXAMPLE_F9, "f10": plots.EXAMPLE_F10,
    "f11": plots.EXAMPLE_F11,
}
WRITERS = {name: getattr(plots, name) for name in PLANS}
LONG_TITLE = ("A deliberately long finding title about one camera and one cancer type " * 2).strip()
MEDIUM_TITLE = ("A medium finding title about one camera and one cancer type, cut to two lines " * 1).strip()
LONG_POPULATION = ("invented example population: a long description of lesions, biopsies and cameras " * 2).strip()


def _build_figure(name):
    fig = style.build(PLANS[name](INPUTS[name]), DRAWS[name])
    return fig


def _strings(fig) -> list[str]:
    return [t.get_text() for t in fig.findobj(Text) if t.get_text().strip()]


def _nan_at(base, key, index=0):
    """Copy of an input with one value set to NaN (dict rows, dict keys, or DataFrame cells)."""
    if isinstance(base, pd.DataFrame):
        out = base.copy()
        out.attrs = dict(base.attrs)
        out.loc[out.index[index], key] = math.nan
        return out
    out = copy.deepcopy(base)
    if "rows" in out:
        out["rows"][index][key] = math.nan
    else:
        out[key] = math.nan
    return out


# H1: NaN or inf in any F6 part must raise ----------------------------------------------------

@pytest.mark.parametrize("part", PARTS)
@pytest.mark.parametrize("value", [math.nan, math.inf])
def test_H1_non_finite_f6_part_raises(part, value, tmp_path):
    bad = copy.deepcopy(plots.EXAMPLE_F6)
    bad[part] = value
    with pytest.raises(ValueError, match="finite"):
        plots.waterfall_bars(bad)
    with pytest.raises(ValueError, match="finite"):
        plots.f6(bad, tmp_path / "f6")


# H2: text stays inside the figure at print width ----------------------------------------------

def _all_text_inside(fig) -> None:
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    width, height = fig.bbox.width, fig.bbox.height
    for t in fig.findobj(Text):
        if not t.get_visible() or not t.get_text().strip():
            continue
        box = t.get_window_extent(renderer)
        assert box.x0 >= -0.5 and box.y0 >= -0.5 and box.x1 <= width + 0.5 and box.y1 <= height + 0.5, (
            f"text leaves the figure: {t.get_text()[:60]!r}"
        )


def _plan(title, population, width, example=False):
    return style.Plan(title=title, population=population, example=example, width=width, height=3.0,
                      panels=("miss rate",))


def _noop(plan, fig):
    fig.subplots(1, 1)


@pytest.mark.parametrize("width", [style.SINGLE_IN, style.DOUBLE_IN])
@pytest.mark.parametrize("example", [False, True])
def test_H2_long_title_and_footer_stay_inside_the_figure(width, example):
    title = MEDIUM_TITLE if width == style.SINGLE_IN else LONG_TITLE
    fig = style.build(_plan(title, LONG_POPULATION[:100], width, example), _noop)
    try:
        _all_text_inside(fig)
    finally:
        plt.close(fig)


def test_H2_title_beyond_three_lines_raises():
    with pytest.raises(ValueError):
        style.build(_plan(LONG_TITLE * 6, "short population", style.SINGLE_IN), _noop)


def test_H2_footer_beyond_two_lines_raises():
    with pytest.raises(ValueError):
        style.build(_plan("short title", LONG_POPULATION * 8, style.SINGLE_IN), _noop)


# M1: every plotted position must be finite ----------------------------------------------------

@pytest.mark.parametrize("value", [math.nan, math.inf])
@pytest.mark.parametrize(
    "name, key",
    [("f3", "threshold"), ("f4", "miss_rate"), ("f4", "referral_rate"), ("f9", "k"), ("f11", "predicted")],
)
def test_M1_non_finite_plotted_position_raises(name, key, value, tmp_path):
    bad = _nan_at(INPUTS[name], key)
    if isinstance(bad, pd.DataFrame):
        bad.loc[bad.index[0], key] = value
    else:
        bad["rows"][0][key] = value
    with pytest.raises(ValueError, match="finite"):
        WRITERS[name](bad, tmp_path / name)


# M2: the exact F7 wording ----------------------------------------------------------------------

def test_M2_f7_true_mix_label_is_the_decision_05_wording():
    true_input = copy.deepcopy(plots.EXAMPLE_F7)
    true_input["mix"] = "true"
    assert plots.plan_f7(true_input).notes == (
        "guaranteed only under the true mix and no appearance shift (decision 05; human review pending)",
    )


def test_M2_f7_plugin_label_is_unchanged():
    assert plots.plan_f7(plots.EXAMPLE_F7).notes == ("plug-in, no guarantee",)


# M3: dashing is reserved for the promised 5% line ----------------------------------------------

@pytest.mark.parametrize("name", sorted(PLANS))
def test_M3_only_the_promised_line_is_dashed(name):
    beta = load_study().beta
    fig = _build_figure(name)
    try:
        for ax in fig.axes:
            for ln in ax.get_lines():
                if ln.get_linestyle() in ("-", "solid", "None", "none", ""):
                    continue
                x = np.asarray(ln.get_xdata(), dtype=float)
                y = np.asarray(ln.get_ydata(), dtype=float)
                assert np.allclose(x, beta) or np.allclose(y, beta), (
                    f"{name}: a non-solid line other than the promised 5% line"
                )
    finally:
        plt.close(fig)


# L1: the F4 example is centred on the promise, not at 10% ------------------------------------

def test_L1_f4_example_mean_miss_rate_sits_below_the_promise_as_the_design_predicts():
    # Round 5: under exchangeable scores the average miss rate is about (r + 1) / (n + 1), below 5% by design, so the
    # example (one frozen synthetic run) must average below the promise and not be pinned to it.
    assert 0.0 < plots.EXAMPLE_F4["miss_rate"].mean() < 0.05


# L2: every note is drawn ---------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(PLANS))
def test_L2_every_plan_note_is_drawn(name):
    fig = _build_figure(name)
    try:
        drawn = _strings(fig)
        for note in PLANS[name](INPUTS[name]).notes:
            assert note in drawn, f"{name}: note not drawn: {note!r}"
    finally:
        plt.close(fig)


# L3: F6 and F7 print the number of cancers ---------------------------------------------------

def test_L3_f6_note_prints_the_number_of_cancers():
    n = plots.EXAMPLE_F6["n_pos"]
    assert f"n = {n} cancers" in plots.plan_f6(plots.EXAMPLE_F6).notes[0]


def test_L3_f6_requires_n_pos(tmp_path):
    bad = copy.deepcopy(plots.EXAMPLE_F6)
    del bad["n_pos"]
    with pytest.raises(ValueError):
        plots.f6(bad, tmp_path / "f6")


def test_L3_f7_prints_n_pos_on_each_stage(tmp_path):
    fig = _build_figure("f7")
    try:
        drawn = _strings(fig)
        for row in plots.EXAMPLE_F7["rows"]:
            assert any(f"n = {row['n_pos']}" in s for s in drawn)
    finally:
        plt.close(fig)


def test_L3_f7_requires_n_pos(tmp_path):
    bad = copy.deepcopy(plots.EXAMPLE_F7)
    for row in bad["rows"]:
        del row["n_pos"]
    with pytest.raises(ValueError):
        plots.f7(bad, tmp_path / "f7")


# L4: F8 gets the n_min rule ------------------------------------------------------------------

def test_L4_f8_small_group_is_refer_everyone_with_no_comparison():
    n_min = load_study().n_min
    df = plots.EXAMPLE_F8.copy()
    df.attrs = dict(plots.EXAMPLE_F8.attrs)
    df["n_pos"] = [n_min - 1, n_min, n_min + 5]
    plan = plots.plan_f8(df)
    assert [r["kind"] for r in plan.rows] == ["refer_all", "point", "point"]
    assert plan.rows[0]["points"] == []
    fig = style.build(plan, DRAWS["f8"])
    try:
        assert "refer everyone (no comparison)" in _strings(fig)
    finally:
        plt.close(fig)


# L5: markers separate dermoscopy from clinical ----------------------------------------------

def test_L5_dermoscopy_and_clinical_use_different_markers():
    points = plots.plan_f5(plots.EXAMPLE_F5).rows[0]["points"]
    assert points[0]["marker"] != points[1]["marker"]


def test_L5_legend_markers_match_the_points():
    plan = plots.plan_f5(plots.EXAMPLE_F5)
    fig = style.build(plan, DRAWS["f5"])
    try:
        handles = fig.legends[0].legend_handles
        assert [h.get_marker() for h in handles] == [p["marker"] for p in plan.rows[0]["points"]]
    finally:
        plt.close(fig)


# L6: an EXAMPLE object with example=False raises ----------------------------------------------

def test_L6_example_dict_with_example_false_raises(monkeypatch, tmp_path):
    monkeypatch.setitem(plots.EXAMPLE_F3, "example", False)
    with pytest.raises(ValueError):
        plots.f3(plots.EXAMPLE_F3, tmp_path / "f3")


def test_L6_example_frame_with_example_false_raises(monkeypatch, tmp_path):
    monkeypatch.setitem(plots.EXAMPLE_F4.attrs, "example", False)
    with pytest.raises(ValueError):
        plots.f4(plots.EXAMPLE_F4, tmp_path / "f4")


# M4: F6 prints its referral rate with the interval (a printed value, not a plot) ------------

def test_M4_f6_note_prints_referral_rate_with_interval():
    note = plots.plan_f6(plots.EXAMPLE_F6).notes[0]
    assert "referral rate" in note and "interval" in note


# M5: the referral rate is drawn beside every miss rate, checked on the drawn figure -----------

@pytest.mark.parametrize("name", ["f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10"])
def test_M5_referral_rate_is_drawn_beside_the_miss_rate(name):
    fig = _build_figure(name)
    try:
        assert any("referral rate" in s for s in _strings(fig)), name
    finally:
        plt.close(fig)


# M5: every text artist is dark grey -----------------------------------------------------------

@pytest.mark.parametrize("name", sorted(PLANS))
def test_M5_every_text_artist_is_dark_grey(name):
    fig = _build_figure(name)
    try:
        for t in fig.findobj(Text):
            if t.get_visible() and t.get_text().strip():
                assert to_hex(t.get_color()) == "#333333", f"{name}: {t.get_text()[:40]!r}"
    finally:
        plt.close(fig)


# Every figure keeps all its text inside the figure at its own print width -------------------

@pytest.mark.parametrize("name", sorted(PLANS))
def test_H2_every_figure_keeps_its_text_inside_the_figure(name):
    fig = _build_figure(name)
    try:
        _all_text_inside(fig)
    finally:
        plt.close(fig)
