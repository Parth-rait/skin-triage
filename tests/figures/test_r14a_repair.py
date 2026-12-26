"""Task 14A final repair (registry/decisions/review-14.md, orchestrator rulings F1-F9).

Each test names the finding it covers. Probe strings are the reviewer's long inputs.
"""
from __future__ import annotations

import copy
import struct
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

# Round 7: the real F5 to F10 and F13 draw only once the tag exists; these tests check drawing, not the refusal.
pytestmark = pytest.mark.usefixtures("prereg_tag")
from matplotlib.text import Text

from triage.config import load_study
from triage.figures import plots, style

PLANS = {
    "f3": plots.plan_f3, "f4": plots.plan_f4, "f5": plots.plan_f5, "f6": plots.plan_f6,
    "f7": plots.plan_f7, "f8": plots.plan_f8, "f9": plots.plan_f9, "f10": plots.plan_f10,
    "f11": plots.plan_f11,
}
DRAWS = {name: getattr(plots, f"_draw_{name}") for name in PLANS}
WRITERS = {name: getattr(plots, name) for name in PLANS}
INPUTS = {
    "f3": plots.EXAMPLE_F3, "f4": plots.EXAMPLE_F4, "f5": plots.EXAMPLE_F5, "f6": plots.EXAMPLE_F6,
    "f7": plots.EXAMPLE_F7, "f8": plots.EXAMPLE_F8, "f9": plots.EXAMPLE_F9, "f10": plots.EXAMPLE_F10,
    "f11": plots.EXAMPLE_F11,
}

# The reviewer's probe inputs (F1, F8, F10 of the cycle 2 re-review).
LONG_CANCER_TYPE = "a cancer type name that is very long and descriptive for stress testing " * 2
LONG_CONTRAST = "clinical minus dermoscopy measured at the operating threshold chosen before any data " * 2
LONG_GROUP = "tone group with an extremely long descriptive name used only for this probe " * 2


def _with_frame_value(name: str, column: str, value) -> pd.DataFrame:
    frame = INPUTS[name].copy()
    frame.attrs = dict(INPUTS[name].attrs)
    frame.loc[frame.index[0], column] = value
    return frame


def _probe(name: str) -> pd.DataFrame:
    if name == "f5":
        return _with_frame_value("f5", "cancer_type", LONG_CANCER_TYPE)
    if name == "f10":
        return _with_frame_value("f10", "group", LONG_GROUP)
    frame = INPUTS["f8"].copy()
    frame.attrs = {**INPUTS["f8"].attrs, "contrast": LONG_CONTRAST}
    return frame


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


def _overlapping_pairs(fig) -> list[tuple[str, str]]:
    """Pairs of drawn text artists whose boxes overlap. Tick labels whose tick lies outside the view are skipped."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    hidden = set()
    for ax in fig.axes:
        for axis, (lo, hi) in ((ax.xaxis, sorted(ax.get_xlim())), (ax.yaxis, sorted(ax.get_ylim()))):
            for tick in axis.get_major_ticks():
                if not lo - 1e-9 <= tick.get_loc() <= hi + 1e-9:
                    hidden.add(id(tick.label1))
                    hidden.add(id(tick.label2))
    texts = [t for t in fig.findobj(Text) if t.get_visible() and t.get_text().strip() and id(t) not in hidden]
    boxes = [(t.get_text(), t.get_window_extent(renderer)) for t in texts]
    pairs = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            (ta, a), (tb, b) = boxes[i], boxes[j]
            if a.x0 < b.x1 - 0.5 and b.x0 < a.x1 - 0.5 and a.y0 < b.y1 - 0.5 and b.y0 < a.y1 - 0.5:
                pairs.append((ta[:30], tb[:30]))
    return pairs


# F1: long row labels, group names and the F8 contrast wrap or cap; text never leaves the figure ---

@pytest.mark.parametrize("name", ["f5", "f8", "f10"])
def test_F1_reviewer_long_inputs_stay_inside_the_figure(name):
    fig = style.build(PLANS[name](_probe(name)), DRAWS[name])
    try:
        _all_text_inside(fig)
        assert _overlapping_pairs(fig) == []
    finally:
        plt.close(fig)


def test_F1_long_group_name_is_drawn_in_full():
    fig = style.build(plots.plan_f10(_probe("f10")), plots._draw_f10)
    try:
        drawn = " ".join(" ".join(t.get_text() for t in fig.axes[0].get_yticklabels()).split())
        assert " ".join(LONG_GROUP.split()) in drawn
        assert "(n=120)" in drawn
    finally:
        plt.close(fig)


def test_F1_text_still_outside_after_layout_raises():
    def draw(plan, fig):
        fig.subplots(1, 1)
        fig.text(-0.02, 0.5, "pushed outside the figure")

    plan = style.Plan(title="short title", population="short population", example=False,
                      width=style.SINGLE_IN, height=3.0, panels=("miss rate",))
    with pytest.raises(ValueError, match="still lies outside"):
        style.build(plan, draw)


def test_F1_unbreakable_row_label_raises(tmp_path):
    frame = _with_frame_value("f5", "cancer_type", "x" * 200)
    # the two tight_layout warnings are expected for an unbreakable label; the raise is what is under test
    with pytest.warns(UserWarning, match="Tight layout not applied") as record:
        with pytest.raises(ValueError):
            plots.f5(frame, tmp_path / "f5")
    assert len([w for w in record if "Tight layout" in str(w.message)]) >= 1


# F2: a copy of an EXAMPLE object with example=False is refused; a genuinely different real input is not ---

@pytest.mark.parametrize("name", ["f3", "f6", "f7"])
def test_F2_deepcopy_of_a_dict_example_with_flag_false_raises(name, tmp_path):
    data = copy.deepcopy(INPUTS[name])
    data["example"] = False
    with pytest.raises(ValueError, match="EXAMPLE"):
        WRITERS[name](data, tmp_path / name)


@pytest.mark.parametrize("name", ["f4", "f5", "f8", "f9", "f10", "f11"])
def test_F2_deepcopy_of_a_frame_example_with_flag_false_raises(name, tmp_path):
    frame = copy.deepcopy(INPUTS[name])
    frame.attrs = {**INPUTS[name].attrs, "example": False}
    # a real F11 with the invented example labels is refused by the shared guard (ISIC only) before the EXAMPLE check
    with pytest.raises(ValueError, match="EXAMPLE|ISIC 2019"):
        WRITERS[name](frame, tmp_path / name)


def test_F2_real_dict_with_a_changed_value_draws_unstamped(real_copy, tmp_path):
    pdf = plots.f3(real_copy("f3"), tmp_path / "real")
    assert b"EXAMPLE" not in pdf.read_bytes()


def test_F2_real_frame_with_a_changed_value_draws_unstamped(real_copy, tmp_path):
    pdf = plots.f10(real_copy("f10"), tmp_path / "real")
    assert b"EXAMPLE" not in pdf.read_bytes()


@pytest.mark.parametrize("name", ["f3", "f6"])
def test_F2_dict_changed_only_in_population_raises(name, tmp_path):
    data = copy.deepcopy(INPUTS[name])
    data["example"] = False
    data["population"] = "a different population label, same data"
    with pytest.raises(ValueError, match="EXAMPLE"):
        WRITERS[name](data, tmp_path / name)


@pytest.mark.parametrize("name", ["f3", "f6"])
def test_F2_dict_changed_only_in_title_raises(name, tmp_path):
    data = copy.deepcopy(INPUTS[name])
    data["example"] = False
    data["title"] = "A different title, same data"
    with pytest.raises(ValueError, match="EXAMPLE"):
        WRITERS[name](data, tmp_path / name)


@pytest.mark.parametrize("name", ["f4", "f8", "f10"])
def test_F2_frame_changed_only_in_population_raises(name, tmp_path):
    frame = copy.deepcopy(INPUTS[name])
    frame.attrs = {**INPUTS[name].attrs, "example": False, "population": "a different population label"}
    with pytest.raises(ValueError, match="EXAMPLE"):
        WRITERS[name](frame, tmp_path / name)


@pytest.mark.parametrize("name", ["f4", "f8", "f10"])
def test_F2_frame_changed_only_in_title_raises(name, tmp_path):
    frame = copy.deepcopy(INPUTS[name])
    frame.attrs = {**INPUTS[name].attrs, "example": False, "title": "A different title"}
    with pytest.raises(ValueError, match="EXAMPLE"):
        WRITERS[name](frame, tmp_path / name)


def test_F2_frame_changed_only_in_contrast_raises(tmp_path):
    frame = copy.deepcopy(INPUTS["f8"])
    frame.attrs = {**INPUTS["f8"].attrs, "example": False, "contrast": "a different contrast label"}
    with pytest.raises(ValueError, match="EXAMPLE"):
        plots.f8(frame, tmp_path / "f8")


@pytest.mark.parametrize("name", sorted(WRITERS))
def test_F2_one_plotted_value_changed_is_not_refused(name, real_copy, tmp_path):
    WRITERS[name](real_copy(name), tmp_path / name)
    assert (tmp_path / f"{name}.png").exists()


# F3: the F6 referral note is pinned to its exact text, so a swapped interval fails ---

def test_F3_f6_referral_note_is_pinned_to_the_exact_text():
    assert plots.plan_f6(plots.EXAMPLE_F6).notes == (
        "referral rate: 55% (interval 50% to 60%), n = 120 cancers",
    )


def test_F3_f6_referral_note_follows_its_own_interval():
    data = copy.deepcopy(plots.EXAMPLE_F6)
    data.update(referral_rate=0.31, referral_low=0.29, referral_high=0.35, n_pos=45)
    assert plots.plan_f6(data).notes == ("referral rate: 31% (interval 29% to 35%), n = 45 cancers",)


# F5: the rendered gap between the title and the plot is measured and bounded ----------------

# Inches. Set from the rendered gaps of the V4 figures (red job 23281): f4-f11 measured 0.314-0.417 in,
# f3 and f5 less than 0.20 in. The bound guards that band against growing; it does not tighten it.
GAP_BOUND_IN = 0.45


def _title_gap_in(fig) -> float:
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    titles = [t for t in fig.texts if t.get_fontsize() == style.TITLE_FONT and abs(t.get_position()[1] - 0.995) < 1e-9]
    assert len(titles) == 1, "expected exactly one title"
    title_bottom = titles[0].get_window_extent(renderer).y0
    content_top = max(ax.get_window_extent(renderer).y1 for ax in fig.axes)
    for t in fig.findobj(Text):
        if t is titles[0] or not t.get_visible() or not t.get_text().strip():
            continue
        y1 = t.get_window_extent(renderer).y1
        if y1 <= title_bottom:  # text below the title (the EXAMPLE stamp sits beside it and is skipped)
            content_top = max(content_top, y1)
    return (title_bottom - content_top) / fig.dpi


@pytest.mark.parametrize("name", sorted(PLANS))
def test_F5_rendered_gap_between_title_and_plot_is_bounded(name):
    fig = style.build(PLANS[name](INPUTS[name]), DRAWS[name])
    try:
        gap = _title_gap_in(fig)
        assert 0 < gap <= GAP_BOUND_IN, f"{name}: rendered title gap {gap:.3f} in"
    finally:
        plt.close(fig)


# F6 (pin): NaN and infinity are covered by the match="finite" pins in test_r14_fixes.py ----

# F7: the F6 observed bar lies inside its interval ---------------------------------------------

def test_F7_observed_bar_lies_inside_its_interval():
    observed = plots.waterfall_bars(plots.EXAMPLE_F6)[-1][1]
    assert plots.EXAMPLE_F6["observed_low"] <= observed <= plots.EXAMPLE_F6["observed_high"]


def _f6_with_interval(low: float, high: float) -> dict:
    data = copy.deepcopy(plots.EXAMPLE_F6)
    data["observed_low"], data["observed_high"] = low, high
    return data


def _observed() -> float:
    return load_study().beta + plots.EXAMPLE_F6["excess"]


def test_F7_interval_entirely_above_the_observed_bar_raises():
    with pytest.raises(ValueError, match="F6"):
        plots.waterfall_bars(_f6_with_interval(_observed() + 0.01, _observed() + 0.03))


def test_F7_interval_entirely_below_the_observed_bar_raises():
    with pytest.raises(ValueError, match="F6"):
        plots.waterfall_bars(_f6_with_interval(_observed() - 0.03, _observed() - 0.01))


def test_F7_observed_equal_to_the_lower_edge_is_allowed():
    plots.waterfall_bars(_f6_with_interval(_observed(), _observed() + 0.01))


def test_F7_observed_equal_to_the_upper_edge_is_allowed():
    plots.waterfall_bars(_f6_with_interval(_observed() - 0.01, _observed()))


# F9: every PNG is 300 dpi, read from its pHYs chunk --------------------------------------------

def _png_dpi(path: Path) -> float:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    pos = 8
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        if kind == b"pHYs":
            px, _py, unit = struct.unpack(">IIB", data[pos + 8:pos + 17])
            assert unit == 1, "pHYs unit must be pixels per metre"
            return px * 0.0254
        pos += 12 + length
    raise AssertionError("PNG has no pHYs chunk")


@pytest.mark.parametrize("name", sorted(WRITERS))
def test_F9_png_is_300_dpi(name, tmp_path):
    WRITERS[name](INPUTS[name], tmp_path / name)
    assert abs(_png_dpi(tmp_path / f"{name}.png") - 300) < 1
