"""Visual fixes V1-V4 (registry/decisions/review-14.md, cycle 1). Each test names the finding it covers."""
from __future__ import annotations

import copy

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from matplotlib.text import Text

from triage.figures import plots, style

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


def _as_real(base):
    """The same invented input with example=False and a different population (F2: not a copy of the EXAMPLE object)."""
    if isinstance(base, pd.DataFrame):
        out = base.copy()
        out.attrs = {**base.attrs, "example": False, "population": "real test population"}
        return out
    out = copy.deepcopy(base)
    out["example"] = False
    out["population"] = "real test population"
    return out


def _build(name, data):
    return style.build(PLANS[name](data), DRAWS[name])


def _texts(fig):
    return [t for t in fig.findobj(Text) if t.get_visible() and t.get_text().strip()]


def _strings(fig):
    return [t.get_text() for t in _texts(fig)]


def _on_view_texts(fig):
    """Texts matplotlib actually draws: tick labels whose tick lies outside the axis view are left out."""
    hidden = set()
    for ax in fig.axes:
        for axis, (lo, hi) in ((ax.xaxis, sorted(ax.get_xlim())), (ax.yaxis, sorted(ax.get_ylim()))):
            for tick in axis.get_major_ticks():
                if not lo - 1e-9 <= tick.get_loc() <= hi + 1e-9:
                    hidden.add(id(tick.label1))
                    hidden.add(id(tick.label2))
    return [t for t in _texts(fig) if id(t) not in hidden]


def _overlapping_pairs(fig):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = [(t.get_text(), t.get_window_extent(renderer)) for t in _on_view_texts(fig)]
    pairs = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            (ta, a), (tb, b) = boxes[i], boxes[j]
            if a.x0 < b.x1 - 0.5 and b.x0 < a.x1 - 0.5 and a.y0 < b.y1 - 0.5 and b.y0 < a.y1 - 0.5:
                pairs.append((ta[:30], tb[:30]))
    return pairs


# V1: no two text artists overlap, in any figure, example or real, at its own size ---------------

@pytest.mark.parametrize("name", sorted(PLANS))
@pytest.mark.parametrize("kind", ["example", "real"])
def test_V1_no_two_text_artists_overlap(name, kind):
    data = INPUTS[name] if kind == "example" else _as_real(INPUTS[name])
    fig = _build(name, data)
    try:
        assert _overlapping_pairs(fig) == []
    finally:
        plt.close(fig)


def test_V1_f4_note_is_not_on_the_promise_label():
    fig = _build("f4", plots.EXAMPLE_F4)
    try:
        note = plots.plan_f4(plots.EXAMPLE_F4).notes[0]
        promise = [t for t in _texts(fig) if t.get_text().startswith("promised")]
        note_artists = [t for t in _texts(fig) if t.get_text() == note]
        assert note_artists and promise
        assert _overlapping_pairs(fig) == []
    finally:
        plt.close(fig)


def test_V1_f4_bins_are_steps_of_one_over_n():
    n = plots.EXAMPLE_F4.attrs["n_cancers"]
    edges = plots.f4_bin_edges(plots.EXAMPLE_F4)
    assert np.allclose(np.diff(edges), 1.0 / n)
    centres = (edges[:-1] + edges[1:]) / 2
    assert np.allclose(centres * n, np.round(centres * n))


def test_V1_f4_requires_n_cancers(tmp_path):
    frame = plots.EXAMPLE_F4.copy()
    frame.attrs = {k: v for k, v in plots.EXAMPLE_F4.attrs.items() if k != "n_cancers"}
    with pytest.raises(ValueError):
        plots.f4(frame, tmp_path / "f4")


def test_V1_f4_miss_rates_must_be_steps_of_one_over_n(tmp_path):
    frame = plots.EXAMPLE_F4.copy()
    frame.attrs = dict(plots.EXAMPLE_F4.attrs)
    frame.loc[frame.index[0], "miss_rate"] = 0.0123
    with pytest.raises(ValueError):
        plots.f4(frame, tmp_path / "f4")


# V2: refer-everyone rows show 100% referral; the promise line never crosses their text ---------

@pytest.mark.parametrize("name", ["f5", "f10"])
def test_V2_refer_everyone_rows_have_exact_100_percent_referral(name):
    plan = PLANS[name](INPUTS[name])
    refer_rows = [r for r in plan.rows if r["kind"] == "refer_all"]
    assert refer_rows
    for row in refer_rows:
        assert row["referral"] == 1.0
        assert row["referral_text"] == "100% (refer everyone)"


@pytest.mark.parametrize("name", ["f5", "f10"])
def test_V2_refer_everyone_referral_is_drawn(name):
    fig = _build(name, INPUTS[name])
    try:
        assert "100% (refer everyone)" in _strings(fig)
    finally:
        plt.close(fig)


@pytest.mark.parametrize("name", ["f5", "f10"])
def test_V2_refer_everyone_text_sits_on_a_white_box_above_the_promise_line(name):
    fig = _build(name, INPUTS[name])
    try:
        refer = [t for t in _texts(fig) if t.get_text().startswith("refer everyone")]
        assert refer
        for t in refer:
            box = t.get_bbox_patch()
            assert box is not None and box.get_facecolor()[:3] == (1.0, 1.0, 1.0)
            assert t.get_zorder() > 2  # above the promise line (default zorder 2)
    finally:
        plt.close(fig)


# V3: F8 names its contrast -----------------------------------------------------------------------

def test_V3_f8_axis_label_names_the_contrast():
    fig = _build("f8", plots.EXAMPLE_F8)
    try:
        labels = [ax.get_xlabel() for ax in fig.axes]
        assert f"difference in miss rate ({plots.EXAMPLE_F8.attrs['contrast']})" in labels
    finally:
        plt.close(fig)


@pytest.mark.parametrize("bad", ["__missing__", None, "", "   "])
def test_V3_f8_contrast_is_required(bad, tmp_path):
    frame = plots.EXAMPLE_F8.copy()
    frame.attrs = dict(plots.EXAMPLE_F8.attrs)
    if bad == "__missing__":
        del frame.attrs["contrast"]
    else:
        frame.attrs["contrast"] = bad
    with pytest.raises(ValueError):
        plots.f8(frame, tmp_path / "f8")


# V4: the band between title and plot is tighter ---------------------------------------------------

def test_V4_title_reserve_is_tight():
    assert style.TITLE_GAP_IN <= 0.05
