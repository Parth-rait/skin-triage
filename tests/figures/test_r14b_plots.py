"""Task 14B tests: F1, F2, F12, F13 and the guards (T14.1, T14.5, T14.6), plus the Task 14A leftovers.

Real inputs are read from registry/splits (F1, F2): their balance identities and their DDI/MIDAS refusal are
checked on the real files. Target (MILK10k) scores never appear in these tests; F12 refuses MILK10k without the
prereg-v1 tag, and the tag check runs on a temporary git repository, never on the real one.
"""
from __future__ import annotations

import copy
import subprocess
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from matplotlib.text import Text

from triage.figures import plots, style

REPO_ROOT = Path(__file__).resolve().parents[2]
F1_CSV = REPO_ROOT / "registry" / "splits" / "f1_study_flow.csv"
F2_CSV = REPO_ROOT / "registry" / "splits" / "f2_cancer_mix.csv"


def _pdf_title(pdf: Path) -> str:
    """The /Title metadata the save step writes (plan 7.1: the title states the finding)."""
    raw = pdf.read_bytes()
    marker = b"/Title"
    start = raw.index(marker) + len(marker)
    chunk = raw[start:start + 400]
    return chunk.split(b"(", 1)[1].split(b")", 1)[0].decode("latin-1")


def _f1_real() -> pd.DataFrame:
    df = pd.read_csv(F1_CSV)
    df.attrs = {"example": False, "title": "F1 test title", "population": "ISIC 2019 and MILK10k (test)"}
    return df


def _f1_balanced() -> pd.DataFrame:
    """The invented F1 example, renamed so it is not a copy of the EXAMPLE object: it balances, so it can draw."""
    df = plots.EXAMPLE_F1.copy()
    df["dataset"] = df["dataset"].str.replace("example", "study")
    df.attrs = {"example": False, "title": "F1 test title", "population": "test population"}
    return df


def _f2_real() -> pd.DataFrame:
    df = pd.read_csv(F2_CSV)
    df.attrs = {"example": False, "title": "F2 test title", "population": "ISIC 2019, MILK10k, PAD-UFES-20 (test)"}
    return df


# T14.1 and T14.5: the new example figures draw, and carry the EXAMPLE stamp ------------------------

NEW = {"f1": "F1", "f2": "F2", "f12": "F12", "f13": "F13"}  # names resolved inside each test


def _pair(name: str):
    key = NEW[name]
    return getattr(plots, key.lower()), getattr(plots, f"EXAMPLE_{key}")


@pytest.mark.parametrize("name", sorted(NEW))
def test_T14_1_new_example_figures_write_pdf_and_png(name, tmp_path):
    fn, example = _pair(name)
    pdf = fn(copy.deepcopy(example), tmp_path / name)
    assert pdf.exists() and pdf.stat().st_size > 0
    png = tmp_path / f"{name}.png"
    assert png.exists() and png.stat().st_size > 0
    assert str(pdf).endswith(".pdf")


@pytest.mark.parametrize("name", sorted(NEW))
def test_T14_5_new_example_figures_carry_EXAMPLE(name, tmp_path):
    fn, example = _pair(name)
    pdf = fn(copy.deepcopy(example), tmp_path / name)
    assert _pdf_title(pdf).startswith("EXAMPLE - ")


@pytest.mark.parametrize("name", sorted(NEW))
def test_new_example_object_with_example_false_raises(name, tmp_path, prereg_tag):
    fn, example = _pair(name)
    fake = copy.deepcopy(example)
    if isinstance(fake, dict):
        fake["example"] = False
    else:
        fake.attrs = {**fake.attrs, "example": False}
    with pytest.raises(ValueError, match="EXAMPLE"):
        fn(fake, tmp_path / name)


def test_real_f1_has_no_EXAMPLE_stamp(tmp_path):
    pdf = plots.f1(_f1_real(), tmp_path / "f1_real")
    assert _pdf_title(pdf) == "F1 test title"


def test_balanced_f1_has_no_EXAMPLE_stamp(tmp_path):
    pdf = plots.f1(_f1_balanced(), tmp_path / "f1_bal")
    assert _pdf_title(pdf) == "F1 test title"


def test_real_f2_has_no_EXAMPLE_stamp(tmp_path):
    pdf = plots.f2(_f2_real(), tmp_path / "f2_real")
    assert _pdf_title(pdf) == "F2 test title"


# F1: study flow ---------------------------------------------------------------------------------------

def test_f1_real_file_balances_at_every_level():
    # images partition exactly; lesion and cluster totals may fall short of their parts (overlap), never exceed them
    assert plots.f1_balance_problems(pd.read_csv(F1_CSV)) == []


def test_f1_lesions_may_overlap_between_rows(tmp_path):
    # a lesion can have an excluded image and a usable one: the parts then sum to more than the total
    df = _f1_balanced()
    df.loc[df["step"] == "usable: all (invented)", "lesions"] += 3
    plots.f1(df, tmp_path / "overlap")  # no raise


def test_f1_lesion_total_above_its_parts_raises(tmp_path):
    df = _f1_balanced()
    df.loc[df["step"].str.startswith("rows hashed"), "lesions"] += 50
    with pytest.raises(ValueError, match="exceed"):
        plots.f1(df, tmp_path / "bad")


def test_f1_plan_has_one_row_per_csv_row():
    df = _f1_balanced()
    plan = plots.plan_f1(df)
    assert len(plan.rows) == len(df)


def test_f1_unbalanced_images_raise(tmp_path):
    df = _f1_balanced()
    df.loc[df["step"].str.startswith("rows hashed"), "images"] += 1  # one image from nowhere
    with pytest.raises(ValueError, match="balance"):
        plots.f1(df, tmp_path / "bad")


def test_f1_unexplained_split_total_raises(tmp_path):
    df = _f1_balanced()
    idx = df.index[df["step"] == "source split: test"][0]
    df.loc[idx, "images"] += 5  # images must partition exactly, so the splits must add up to the usable images
    with pytest.raises(ValueError, match="balance"):
        plots.f1(df, tmp_path / "bad")


@pytest.mark.parametrize("dataset", ["ddi", "midas", "DDI"])
def test_f1_refuses_ddi_and_midas_rows(dataset, tmp_path):
    df = _f1_balanced()
    df.loc[0, "dataset"] = dataset
    with pytest.raises(ValueError, match="DDI|MIDAS|refuse"):
        plots.f1(df, tmp_path / "bad")


def test_f1_missing_column_raises(tmp_path):
    with pytest.raises(ValueError, match="missing columns"):
        plots.f1(_f1_balanced().drop(columns=["clusters"]), tmp_path / "bad")


# F2: cancer mix ---------------------------------------------------------------------------------------

def test_f2_real_file_matches_f1_usable_counts():
    problems = plots.f2_against_f1_problems(pd.read_csv(F2_CSV), pd.read_csv(F1_CSV))
    assert problems == []


def test_f2_mismatch_with_f1_is_reported():
    f2 = pd.read_csv(F2_CSV)
    f2.loc[f2["subtype"] == "MEL", "lesions"] += 1
    assert plots.f2_against_f1_problems(f2, pd.read_csv(F1_CSV))


@pytest.mark.parametrize("dataset", ["ddi", "midas"])
def test_f2_refuses_ddi_and_midas(dataset, tmp_path):
    df = _f2_real()
    df.loc[0, "dataset"] = dataset
    with pytest.raises(ValueError, match="DDI|MIDAS|refuse"):
        plots.f2(df, tmp_path / "bad")


# F12: missed cancers with heat maps; T14.6 -----------------------------------------------------------

def _tile(dataset: str = "isic2019", subtype: str = "MEL", score: float = 0.02, h: int = 12, w: int = 16):
    """A neutral placeholder: a flat grey image and a heat map. No medical image is used."""
    return {
        "dataset": dataset, "subtype": subtype, "score": score,
        "image": np.full((h, w, 3), 128, dtype=np.uint8),
        "heat": np.linspace(0, 1, h * w).reshape(h, w),
    }


def _f12_input(**over) -> dict:
    base = {
        "example": False, "title": "F12 test title", "population": "ISIC 2019 test (test)",
        "dataset": "isic2019", "threshold": 0.05,
        "groups": {
            "MEL": {"n_cancers": 300, "n_missed": 1, "tiles": [_tile(score=0.01)]},
            "BCC": {"n_cancers": 60, "n_missed": 0, "tiles": []},
        },
    }
    base.update(over)
    return base


@pytest.mark.parametrize("dataset", ["ddi", "midas", "DDI", "MIDAS", "Midas"])
def test_T14_6_f12_refuses_ddi_and_midas_at_the_figure(dataset, tmp_path):
    with pytest.raises(ValueError, match="DDI and MIDAS"):
        plots.f12(_f12_input(dataset=dataset), tmp_path / "bad")
    assert not (tmp_path / "bad.pdf").exists()


@pytest.mark.parametrize("dataset", ["ddi", "midas"])
def test_T14_6_f12_refuses_ddi_and_midas_on_a_tile(dataset, tmp_path):
    inp = _f12_input()
    inp["groups"]["MEL"]["tiles"] = [_tile(dataset=dataset, score=0.01)]
    with pytest.raises(ValueError, match="DDI and MIDAS"):
        plots.f12(inp, tmp_path / "bad")


def test_T14_6_f12_refuses_a_tile_from_another_dataset(tmp_path):
    inp = _f12_input()
    inp["groups"]["MEL"]["tiles"] = [_tile(dataset="isic2019", score=0.01), _tile(dataset="PAD-UFES-20", score=0.01)]
    with pytest.raises(ValueError):
        plots.f12(inp, tmp_path / "bad")


def test_f12_refuses_pad_ufes_and_unknown_names():
    for name in ("padufes20", "PAD-UFES-20", "unknown-set", ""):
        with pytest.raises(ValueError):
            plots.f12_guard(name)


def test_f12_canonical_isic_name_is_allowed():
    plots.f12_guard("isic2019")


def test_f12_milk10k_refused_without_the_prereg_tag(tmp_path):
    repo = _git_repo(tmp_path / "no_tag")
    with pytest.raises(ValueError, match="prereg-v1"):
        plots.f12_guard("milk10k", repo_root=repo)


def test_f12_milk10k_allowed_with_the_prereg_tag(tmp_path):
    repo = _git_repo(tmp_path / "tagged")
    _register(repo)
    plots.f12_guard("milk10k", repo_root=repo)


def test_f12_milk10k_refused_when_repo_is_not_git(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(ValueError, match="prereg-v1"):
        plots.f12_guard("milk10k", repo_root=plain)


def test_f12_milk10k_refused_at_the_figure_without_tag(tmp_path):
    inp = _f12_input(dataset="milk10k")
    with pytest.raises(ValueError, match="prereg-v1"):
        plots.f12(inp, tmp_path / "bad")


def test_f12_real_output_inside_repo_is_refused(tmp_path):
    inp = _f12_input()
    inside = REPO_ROOT / "reports" / "figures" / "should_not_exist_f12"
    with pytest.raises(ValueError, match="outside the repository"):
        plots.f12(inp, inside)
    assert not (inside.parent / "should_not_exist_f12.pdf").exists()


def test_f12_real_output_outside_repo_is_allowed(tmp_path):
    pdf = plots.f12(_f12_input(), tmp_path / "ok")
    assert pdf.exists()


def test_f12_missed_tile_must_score_below_threshold(tmp_path):
    inp = _f12_input()
    inp["groups"]["MEL"]["tiles"] = [_tile(score=0.5)]  # referred, not a miss
    with pytest.raises(ValueError, match="not a miss"):
        plots.f12(inp, tmp_path / "bad")


def test_f12_heat_shape_must_match_the_image(tmp_path):
    inp = _f12_input()
    tile = _tile(score=0.01)
    tile["heat"] = np.zeros((6, 8))  # a heat map from another crop
    inp["groups"]["MEL"]["tiles"] = [tile]
    with pytest.raises(ValueError, match="heat"):
        plots.f12(inp, tmp_path / "bad")


@pytest.mark.parametrize("bad", [np.nan, np.inf, -0.1, 1.5])
def test_f12_heat_values_must_be_in_unit_range(bad, tmp_path):
    inp = _f12_input()
    tile = _tile(score=0.01)
    tile["heat"][0, 0] = bad
    inp["groups"]["MEL"]["tiles"] = [tile]
    with pytest.raises(ValueError, match="heat"):
        plots.f12(inp, tmp_path / "bad")


def test_f12_under_n_min_group_shows_its_misses_and_says_why(tmp_path):
    # ruling: a type under 45 cancers is not hidden; its misses are drawn, with the added note
    inp = _f12_input()
    inp["groups"]["BCC"]["tiles"] = [_tile(subtype="BCC", score=0.01) for _ in range(3)]
    inp["groups"]["BCC"]["n_missed"] = 3  # round 7: every miss is drawn, so the tiles equal the count
    inp["groups"]["BCC"]["n_cancers"] = 20
    plan = plots.plan_f12(inp)
    bcc = [r for r in plan.rows if r["group"] == "BCC"][0]
    assert len(bcc["tiles"]) == 3
    assert "too few cancers for a promise of its own (n = 20)" in bcc["label"]
    assert "3 missed of 20 cancers" in bcc["label"]


def test_f12_under_n_min_group_with_no_misses_is_labelled(tmp_path):
    inp = _f12_input()
    inp["groups"]["BCC"]["n_cancers"] = 20
    inp["groups"]["BCC"]["tiles"] = []
    plan = plots.plan_f12(inp)
    bcc = [r for r in plan.rows if r["group"] == "BCC"][0]
    assert bcc["tiles"] == []
    assert "too few cancers for a promise of its own (n = 20)" in bcc["label"]


def test_f12_shows_every_miss_not_a_capped_sample():
    inp = _f12_input()
    inp["groups"]["MEL"]["tiles"] = [_tile(score=0.01) for _ in range(40)]
    inp["groups"]["MEL"]["n_missed"] = 40
    plan = plots.plan_f12(inp)
    mel = [r for r in plan.rows if r["group"] == "MEL"][0]
    assert len(mel["tiles"]) == 40 and mel["shown"] == 40 and mel["left_out"] == 0


def test_f12_layout_draws_no_empty_axes(tmp_path):
    inp = _f12_input()
    inp["groups"]["MEL"]["tiles"] = [_tile(score=0.01) for _ in range(11)]
    inp["groups"]["MEL"]["n_missed"] = 11
    inp["groups"]["BCC"]["tiles"] = [_tile(subtype="BCC", score=0.02) for _ in range(2)]
    inp["groups"]["BCC"]["n_missed"] = 2
    plan = plots.plan_f12(inp)
    fig = style.build(plan, plots._draw_f12)
    try:
        from matplotlib.axes import Axes

        assert len(list(fig.findobj(Axes))) == 13  # one axes per drawn miss (subfigure axes included), no placeholders
    finally:
        plt.close(fig)


# F13: UMAP by camera (descriptive); no scores, no diagnosis --------------------------------------------

def _f13_frame(**over) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    df = pd.DataFrame({
        "umap1": rng.normal(size=40), "umap2": rng.normal(size=40),
        "camera": ["dermoscopy"] * 20 + ["clinical"] * 20,
        "dataset": ["isic2019"] * 40,  # round 7: a real F13 states its origin
    })
    df.attrs = {"example": False, "title": "F13 test title", "population": "MILK10k test features (no scores)"}
    for k, v in over.items():
        df[k] = v
    return df


@pytest.mark.parametrize("column", ["score", "subtype", "label", "diagnosis", "pred", "malignant", "y"])
def test_f13_refuses_scores_and_diagnosis_columns(column, tmp_path):
    with pytest.raises(ValueError, match="no scores|diagnosis|refuse"):
        plots.f13(_f13_frame(**{column: 0}), tmp_path / "bad")


def test_f13_refuses_an_unknown_camera(tmp_path, prereg_tag):
    df = _f13_frame()
    df.loc[0, "camera"] = "phone"
    with pytest.raises(ValueError, match="camera"):
        plots.f13(df, tmp_path / "bad")


def test_f13_non_finite_position_raises(tmp_path, prereg_tag):
    df = _f13_frame()
    df.loc[3, "umap1"] = np.nan
    with pytest.raises(ValueError, match="finite"):
        plots.f13(df, tmp_path / "bad")


def test_f13_real_plan_names_the_camera_counts():
    plan = plots.plan_f13(_f13_frame())
    assert {r["camera"]: r["n"] for r in plan.rows} == {"dermoscopy": 20, "clinical": 20}


# Task 14A leftovers (review-14 items 2 and 3) ---------------------------------------------------------

def _f7_overflow_input() -> dict:
    rows = [
        {"stage": "before", "n_pos": 120, "miss_rate": 0.08, "miss_low": 0.06, "miss_high": 0.10,
         "referral_rate": 0.3, "referral_low": 0.25, "referral_high": 0.35},
        {"stage": "x " * 300, "n_pos": 120, "miss_rate": 0.04, "miss_low": 0.03, "miss_high": 0.06,
         "referral_rate": 0.4, "referral_low": 0.35, "referral_high": 0.45},
    ]
    return {"example": False, "title": "F7 test title", "population": "test", "mix": "true", "rows": rows}


def _f11_overflow_input() -> dict:
    rows = [{"dataset": "d " * 300, "predicted": 0.1, "observed": 0.1, "low": 0.05, "high": 0.15, "n": 80},
            {"dataset": "B", "predicted": 0.2, "observed": 0.2, "low": 0.15, "high": 0.25, "n": 80}]
    # an example input: the overflow is about the drawing, and a real F11 must carry ISIC labels (round 7)
    return {"example": True, "title": "F11 test title", "population": "test", "rows": rows,
            "n_rows": {"d " * 300: 80, "B": 80}}  # round 5: each dataset's printed n must equal its bins' sum


# The two overflow routes (review-14 items 2 and 3). Each one draws its figure, the tight layout cannot fit the
# long label, and the figure raises. The "Tight layout not applied" UserWarning is expected twice per route.
@pytest.mark.parametrize("route", ["f7", "f11"])
def test_overflow_routes_raise_and_expect_two_tight_layout_warnings(route, tmp_path, prereg_tag):
    inp = _f7_overflow_input() if route == "f7" else _f11_overflow_input()
    fn = getattr(plots, route)
    # the layout cannot fit the long label: tight_layout warns (expected), then the figure refuses to draw outside its edge
    with pytest.warns(UserWarning, match="Tight layout not applied"):
        with pytest.raises(ValueError, match="outside the figure"):
            fn(inp, tmp_path / "bad")


# helpers ----------------------------------------------------------------------------------------------

def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "-C", str(path), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(path), "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-q", "--allow-empty", "-m", "init"], check=True, capture_output=True)
    return path



# Layout: every text artist stays inside its figure, and no two overlap (the part A checks, for F1, F2, F12, F13) -----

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


def _overlapping_text(fig) -> list[tuple[str, str]]:
    """Pairs of drawn text boxes that overlap. Tick labels whose tick lies outside the view are not drawn, so skipped."""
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


def _check_layout(plan, draw) -> None:
    fig = style.build(plan, draw)
    try:
        _all_text_inside(fig)
        assert _overlapping_text(fig) == []
    finally:
        plt.close(fig)


@pytest.mark.parametrize("name", sorted(NEW))
def test_new_example_figures_stay_inside_and_do_not_overlap(name):
    fn_name, example = NEW[name], _pair(name)[1]
    plan = getattr(plots, f"plan_{name}")(copy.deepcopy(example))
    _check_layout(plan, getattr(plots, f"_draw_{name}"))


def test_real_f1_layout_has_no_overlap():
    _check_layout(plots.plan_f1(_f1_real()), plots._draw_f1)


def test_F1_row_labels_are_unique_on_the_real_file():
    # review-14b: "excluded: collision lesion" appeared twice for two categories; every label must be distinct
    labels = plots.f1_row_labels(pd.read_csv(F1_CSV))
    assert len(labels) == len(set(labels))
    assert any("at least one malignant" in x.lower() for x in labels)
    assert any("benign parts only" in x.lower() for x in labels)


# F1 flow and F2 shares (review-14, round 2 rulings) -----------------------------------------------

def test_f1_labels_are_plain_english():
    labels = plots.f1_row_labels(pd.read_csv(F1_CSV))
    for text in labels:
        assert "rows hashed" not in text and "(plan" not in text and "_" not in text
    assert any(t.lower().startswith("isic2019: in the archive") or "in the archive" in t.lower() for t in labels)


def test_f1_set_aside_images_are_not_counted_as_used():
    plan = plots.plan_f1(_f1_real())
    milk = plan.columns["milk10k"]
    set_aside = [it for it in milk if it["kind"] == "set_aside"]
    assert len(set_aside) == 1 and set_aside[0]["images"] == 1718
    assert plan.study["milk10k"] == 8702  # the set-aside images are not in the used count


def test_f1_one_column_per_dataset_on_one_page():
    plan = plots.plan_f1(_f1_real())
    assert list(plan.columns) == ["isic2019", "milk10k", "padufes20"]
    assert plan.height <= 10.0  # a letter page with 0.5 in margins holds 10 in


def test_f1_exclusions_carry_their_reason_in_plain_words():
    plan = plots.plan_f1(_f1_real())
    reasons = [it["label"] for it in plan.columns["isic2019"] if it["kind"] == "excluded"]
    assert any("atypical melanocytic neoplasm" in r.lower() for r in reasons)
    assert any("contradictory duplicate" in r.lower() for r in reasons)  # no underscore, no internal wording


def test_f2_each_type_is_a_share_of_its_dataset_cancers():
    plan = plots.plan_f2(_f2_real())
    for ds in plan.panels:
        shares = [r["share"] for r in plan.rows if r["dataset"] == ds and r["cancer"]]
        assert abs(sum(shares) - 1.0) < 1e-9


def test_f2_shared_scale_is_zero_to_one_hundred_percent(tmp_path):
    fig = style.build(plots.plan_f2(_f2_real()), plots._draw_f2)
    try:
        for ax in fig.axes:
            assert tuple(ax.get_xlim()) == pytest.approx((0.0, 100.0))
    finally:
        plt.close(fig)


def test_f2_shows_the_cancer_share_and_actinic_keratosis_as_text():
    plan = plots.plan_f2(_f2_real())
    assert all("cancer_share_of_lesions" in plan.summary[ds] for ds in plan.panels)
    assert all("actinic_keratosis" in plan.summary[ds] for ds in plan.panels)


# F1 round 3 (review-14 round 3 rulings): red until the new flow is drawn --------------------------------

def _texts_inside_boxes(fig):
    """(text, box) pairs: each text whose anchor lies inside a drawn box must sit wholly inside that box."""
    from matplotlib.patches import Rectangle

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    axes_patches = {id(ax.patch) for ax in fig.axes}
    boxes = [p.get_window_extent(renderer) for p in fig.findobj(Rectangle) if p.get_visible()
             and p.get_width() > 0 and p.get_height() > 0 and id(p) not in axes_patches]
    bad = []
    for t in fig.findobj(Text):
        if not t.get_visible() or not t.get_text().strip():
            continue
        tb = t.get_window_extent(renderer)
        ax_, ay_ = tb.x0 + 1.0, (tb.y0 + tb.y1) / 2  # the left edge: a text wider than its box still counts as in it
        holding = [b for b in boxes if b.x0 <= ax_ <= b.x1 and b.y0 <= ay_ <= b.y1]
        if holding:
            b = min(holding, key=lambda r: r.width * r.height)  # the drawn box, not a larger background
            if tb.x0 < b.x0 - 0.5 or tb.x1 > b.x1 + 0.5 or tb.y0 < b.y0 - 0.5 or tb.y1 > b.y1 + 0.5:
                bad.append(t.get_text()[:50])
    return bad


def test_F1_every_text_stays_inside_its_box_on_the_real_csv():
    fig = style.build(plots.plan_f1(_f1_real()), plots._draw_f1)
    try:
        assert _texts_inside_boxes(fig) == []
    finally:
        plt.close(fig)


def test_F1_milk10k_used_for_the_study_is_8702_not_10420():
    plan = plots.plan_f1(_f1_real())
    assert plan.study["milk10k"] == 8702  # draw 0: pool 4,330 + test 4,372; the 1,718 set-aside are not used


def test_F1_actinic_keratosis_is_training_only_for_isic_and_left_out_elsewhere():
    # round 4 layout: the actinic keratosis line sits inside the usable box (review-14 round 4, exact layout)
    plan = plots.plan_f1(_f1_real())
    used = {ds: [it for it in items if it["role"] == "usable"][0] for ds, items in plan.columns.items()}
    assert "(training only)" in used["isic2019"]["extra"][0]
    for ds in ("milk10k", "padufes20"):
        assert "(kept for the sensitivity check)" in used[ds]["extra"][0]


def test_F1_counts_say_1_image_not_1_images():
    plan = plots.plan_f1(_f1_real())
    texts = [it["count_text"] for items in plan.columns.values() for it in items]
    assert not any(" 1 images" in t for t in texts)
    assert any(t.startswith("1 image ") for t in texts)


def test_F1_collision_reasons_use_the_plain_wording():
    plan = plots.plan_f1(_f1_real())
    labels = [it["label"] for it in plan.columns["milk10k"]]
    assert "Excluded: Collision lesion, at least one malignant part" in labels
    assert "Excluded: Collision lesion, benign parts only" in labels


def test_F1_rows_with_zero_images_are_left_out_of_the_figure():
    plan = plots.plan_f1(_f1_real())
    for items in plan.columns.values():
        assert all(it["images"] > 0 for it in items)
    assert plan.note_zero_rows_left_out is True


def test_F1_has_arrows_from_archive_to_use_to_outcome():
    plan = plots.plan_f1(_f1_real())
    assert len(plan.arrows) >= 4
    assert all(a[0] in ("down", "side") for a in plan.arrows)  # round 4 layout: down to the usable box and the split row


def test_F12_tiles_carry_the_word_score_under_each_number():
    fig = style.build(plots.plan_f12(copy.deepcopy(plots.EXAMPLE_F12)), plots._draw_f12)
    try:
        texts = [t.get_text() for t in fig.findobj(Text)]
        assert any(t.startswith("score 0.0") for t in texts)
    finally:
        plt.close(fig)


def test_F2_axis_text_does_not_claim_counts_in_brackets():
    fig = style.build(plots.plan_f2(_f2_real()), plots._draw_f2)
    try:
        labels = [ax.get_xlabel() for ax in fig.axes]
        assert all("counts in brackets" not in l for l in labels)
        assert any("percentage in brackets" in l for l in labels)
    finally:
        plt.close(fig)


def _register(path: Path) -> None:
    """A full registration record (review-15 ruling 9): annotated tag, anchor with its fields, prereg without DRAFT."""
    def g(*a):
        subprocess.run(["git", "-C", str(path), "-c", "user.email=t@t", "-c", "user.name=t", *a], check=True,
                       capture_output=True)
    (path / "registry" / "decisions").mkdir(parents=True, exist_ok=True)
    (path / "registry" / "prereg.md").write_text("# Pre-registration\n", encoding="utf-8")
    g("add", "-A")
    g("commit", "-q", "-m", "prereg")
    head = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()
    g("tag", "-a", "prereg-v1", "-m", "registration", head)
    (path / "registry" / "decisions" / "prereg-anchor.txt").write_text(
        f"{head}\nregistration-id: test\nregistration-date: 2026-12-23\n", encoding="utf-8")
    g("add", "-A")
    g("commit", "-q", "-m", "anchor")
