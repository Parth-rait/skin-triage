"""Task 14B round 4 tests: F1 layout on the REAL registry CSV, F4 revision 1 (decision 2026-12-23-17), and the F11
caption (ruling F-9). Synthetic inputs only, except the F1 layout tests, which read the committed count file
registry/splits/f1_study_flow.csv (counts only, no lesion images).
"""
from __future__ import annotations

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.text import Text

from triage.figures import plots, style

REPO_ROOT = Path(__file__).resolve().parents[2]
F1_CSV = REPO_ROOT / "registry" / "splits" / "f1_study_flow.csv"


def _real_f1() -> pd.DataFrame:
    df = pd.read_csv(F1_CSV)
    df.attrs = {"example": False, "title": "F1 test title", "population": "test"}
    return df


def _drawn_texts(plan) -> list[str]:
    fig = style.build(plan, plots._draw_f1)
    try:
        fig.canvas.draw()
        return [t.get_text() for t in fig.findobj(Text) if t.get_visible() and t.get_text().strip()]
    finally:
        plt.close(fig)


# F1 layout (review-14 round 3 ruling 2, exact layout section of round 3) ----------------------------------

def test_f1_study_totals_are_the_ruled_numbers():
    plan = plots.plan_f1(_real_f1())
    assert plan.study == {"isic2019": 25324, "milk10k": 8702, "padufes20": 2272}


def test_f1_bottom_row_boxes_each_take_exactly_one_arrow_from_the_used_box():
    plan = plots.plan_f1(_real_f1())
    for ds, items in plan.columns.items():
        used = [it for it in items if it["role"] == "usable"]
        bottom = [it for it in items if it["role"] in ("split", "draw")]
        assert len(used) == 1 and bottom, ds
        for b in bottom:
            incoming = [a for a in plan.arrows if a[2] == b["id"]]
            assert len(incoming) == 1 and incoming[0][1] == used[0]["id"], (ds, b["label"])


def test_f1_no_arrow_joins_two_boxes_of_the_bottom_row():
    plan = plots.plan_f1(_real_f1())
    for ds, items in plan.columns.items():
        bottom = {it["id"] for it in items if it["role"] in ("split", "draw")}
        assert not [a for a in plan.arrows if a[1] in bottom and a[2] in bottom], ds


def test_f1_bottom_row_plus_set_aside_adds_up_to_the_used_images_on_the_real_csv():
    plan = plots.plan_f1(_real_f1())
    for ds, items in plan.columns.items():
        used = sum(it["images"] for it in items if it["role"] == "usable")
        bottom = sum(it["images"] for it in items if it["role"] in ("split", "draw"))
        set_aside = sum(it["images"] for it in items if it["role"] == "set_aside")
        assert bottom == used - set_aside, ds


def test_f1_figure_prints_the_three_study_headings():
    texts = _drawn_texts(plots.plan_f1(_real_f1()))
    assert "ISIC 2019: 25,324 images in the study" in texts
    assert "MILK10k: 8,702 images in the study" in texts
    assert "PAD-UFES-20: 2,272 images in the study" in texts


def test_f1_actinic_keratosis_wording_by_dataset():
    texts = " | ".join(_drawn_texts(plots.plan_f1(_real_f1())))
    assert "of which actinic keratosis: 867 (training only)" in texts
    assert "of which actinic keratosis: 246 (kept for the sensitivity check)" in texts
    assert "of which actinic keratosis: 724 (kept for the sensitivity check)" in texts
    assert "Used: training only" not in texts


def test_f1_drawn_text_has_no_internal_wording_and_no_plural_one():
    texts = " | ".join(_drawn_texts(plots.plan_f1(_real_f1())))
    for bad in ("hashed", "contradictory_duplicate", "_", "plan 3.3"):
        assert bad not in texts, bad
    # a whole-number check: "25,331 images" contains "1 images" as a substring, so match only a count of one
    assert not re.search(r"(?<![\d,])1 (images|lesions|clusters)\b", texts)


def test_f1_count_text_is_singular_for_one():
    assert plots._count_text(1, 1, 1) == "1 image / 1 lesion / 1 cluster"


def test_f1_zero_image_rows_are_left_out_of_the_drawing():
    plan = plots.plan_f1(_real_f1())
    labels = [it["label"] for it in plan.columns["padufes20"]]
    assert not any("Set aside" in lab for lab in labels)  # PAD-UFES-20 unsplit row is 0 images


# F4 revision 1 (decision 2026-12-23-17, revision 1) -------------------------------------------------------

def test_f4_title_states_a_measurement_and_makes_no_claim():
    title = plots.EXAMPLE_TITLES["F4"].lower()
    for word in ("works", "work", "holds", "hold", "kept", "proved", "promise"):
        assert word not in title, word


def test_f4_prints_three_separate_numbers():
    plan = plots.plan_f4(plots.EXAMPLE_F4)
    assert len(plan.notes) == 3
    assert "observed" in plan.notes[0].lower() and "above 5%" in plan.notes[0]
    assert "expected" in plan.notes[1].lower() and "chance" in plan.notes[1]
    assert "design" in plan.notes[2].lower() and "10%" in plan.notes[2]


def _f4_with(**attrs) -> pd.DataFrame:
    frame = plots.EXAMPLE_F4.copy()
    frame.attrs = {**plots.EXAMPLE_F4.attrs, **attrs}
    return frame


def test_f4_says_at_most_for_the_expected_share_when_cancer_scores_are_tied():
    plan = plots.plan_f4(_f4_with(tied_cancer_scores=7))
    assert "at most" in plan.notes[1]
    assert "7 tied" in plan.notes[1]


def test_f4_has_no_at_most_without_ties():
    plan = plots.plan_f4(_f4_with(tied_cancer_scores=0))
    assert "at most" not in plan.notes[1]


def test_f4_caption_says_it_is_a_code_check_and_not_evidence():
    caption = plots.F4_CAPTION.lower()
    assert "code check" in caption and "not evidence" in caption
    assert "one isic 2019 pool" in caption or "one pool" in caption


# F11 caption (ruling F-9) ---------------------------------------------------------------------------------

def test_f11_note_states_the_biopsy_rule_and_that_the_curve_is_for_those_rows():
    plan = plots.plan_f11(plots.EXAMPLE_F11)
    joined = " ".join(plan.notes).lower()
    assert "biopsy rule" in joined and "decision 2026-12-21-16" in joined
    assert "not every patient" in joined
