"""Figures F3-F11 (plan 7.2). Each `fN(result, out)` writes `<out>.pdf` and `<out>.png` and returns the PDF path.

Input rules:
- Every input is a dict or a DataFrame with an explicit `example` flag (True or False). For a DataFrame
  the fields live in `df.attrs`. A missing flag raises. Example inputs are invented and carry example=True.
- Every input carries a non-empty `title` (the finding, or for an example the neutral 7.2 question) and a
  non-empty `population`. Missing or empty raises. The figure never invents either one.
- A miss-rate point needs its low and high interval. A missing or NaN interval raises, and the point is
  never drawn.
- Wherever the referral rate is drawn as a point, it needs `referral_low` and `referral_high`, with
  low <= referral <= high. Otherwise it raises.
- A group with fewer than `n_min` cancers (configs/study.yaml) is drawn as a labelled "refer everyone"
  row with no point (F5 and F10).
- Every figure that shows a miss rate also shows the referral rate beside it, except F11.
"""
from __future__ import annotations

import math
import re
import numbers
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.ticker import MaxNLocator

from triage.config import load_study
from triage.figures import guard
from triage.stats.intervals import wilson
from triage.figures.style import (
    COLOURS,
    DOUBLE_IN,
    SINGLE_IN,
    AXIS_LABEL_FRAC,
    ROW_LABEL_FRAC,
    Plan,
    fit_label,
    model_colour,
    percent_axis,
    promised_label,
    promised_line,
    render,
)

nan = math.nan

# The neutral 7.2 questions, used only as the titles of the invented example inputs.
EXAMPLE_TITLES = {
    "F3": "What does a safer threshold cost?",
    "F4": "Measured miss rates vary widely between calibrations, even when nothing changes",
    "F5": "Does changing the camera break it?",
    "F6": "What caused the change?",
    "F7": "What does the fix cost?",
    "F8": "Which model holds up best?",
    "F9": "How many labels does a new clinic need?",
    "F10": "For whom can we promise anything?",
    "F11": "Can the score be read as a probability?",
    "F1": "Who is in the study?",
    "F2": "How different are the populations?",
    "F12": "What do the misses look like?",
    "F13": "Does the model see camera first? Descriptive only.",
}
EXAMPLE_POPULATION = "invented example population (no real lesions)"

# Invented example inputs (plan 7.2). All carry example=True, so every figure drawn from them is stamped.

EXAMPLE_F3 = {
    "example": True,
    "title": EXAMPLE_TITLES["F3"],
    "population": EXAMPLE_POPULATION,
    "rows": [
        {"threshold": t, "miss_rate": m, "miss_low": max(0.0, m - 0.03), "miss_high": m + 0.04,
         "referral_rate": r, "referral_low": max(0.0, r - 0.05), "referral_high": min(1.0, r + 0.05)}
        for t, m, r in zip(
            [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
            [0.01, 0.02, 0.03, 0.045, 0.06, 0.08, 0.11, 0.15, 0.20],  # rises with the threshold: a miss is a cancer below it
            [0.90, 0.80, 0.70, 0.60, 0.50, 0.40, 0.30, 0.20, 0.10],
        )
    ],
}


def _df(rows: list[dict], fig_id: str) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    frame.attrs.update(example=True, title=EXAMPLE_TITLES[fig_id], population=EXAMPLE_POPULATION)
    return frame


# Frozen from ONE synthetic run of compute.f4_repeats (40 repeats, invented scores, cluster job 24032, head e00dc90).
# Every number here comes from that run, so the notes agree with the plotted repeats (plan_f4 checks this).
_F4_MISS = [0.0898876404, 0.0111111111, 0.0408163265, 0.011627907, 0.0, 0.0449438202, 0.010989011, 0.0348837209,
            0.0, 0.0, 0.0, 0.0602409639, 0.0227272727, 0.0125, 0.0322580645, 0.0561797753, 0.0326086957,
            0.0105263158, 0.0, 0.0222222222, 0.0235294118, 0.0, 0.0, 0.0111111111, 0.0, 0.0108695652, 0.0,
            0.0108695652, 0.0117647059, 0.0531914894, 0.0606060606, 0.0526315789, 0.0444444444, 0.0309278351,
            0.0277777778, 0.0, 0.0, 0.0210526316, 0.0212765957, 0.0114942529]
_F4_REF = [0.3666666667, 0.5538461538, 0.4692307692, 0.5435897436, 0.6, 0.4461538462, 0.5538461538, 0.4307692308,
           0.5871794872, 0.5923076923, 0.6282051282, 0.3923076923, 0.5153846154, 0.541025641, 0.4717948718,
           0.4153846154, 0.4564102564, 0.5358974359, 0.6, 0.5205128205, 0.5025641026, 0.6051282051, 0.6333333333,
           0.5641025641, 0.6205128205, 0.5512820513, 0.6230769231, 0.5641025641, 0.5487179487, 0.3974358974,
           0.4282051282, 0.4179487179, 0.441025641, 0.4820512821, 0.4358974359, 0.6025641026, 0.6230769231,
           0.5230769231, 0.5282051282, 0.5384615385]
_F4_NEVAL = [89, 90, 98, 86, 76, 89, 91, 86, 94, 78, 94, 83, 88, 80, 93, 89, 92, 95, 90, 90, 85, 86, 88, 90, 89, 92,
             102, 92, 85, 94, 99, 95, 90, 97, 72, 88, 95, 95, 94, 87]
EXAMPLE_F4 = _df(
    [{"miss_rate": m, "referral_rate": r, "n_eval": n} for m, r, n in zip(_F4_MISS, _F4_REF, _F4_NEVAL)],
    "F4",
)
EXAMPLE_F4.attrs.update(  # the summary of that same run (revision 1: three separate numbers)
    n_repeats=40, tied_cancer_scores=0, observed_share_above_beta=0.15,
    expected_share_above_beta=0.1112320765049919, design_share_above_beta=0.0591182301937796)

EXAMPLE_F5 = _df(
    [
        {"model": "DINOv2", "cancer_type": "melanoma", "n_pos": 120,
         "derm_mr": 0.04, "derm_low": 0.02, "derm_high": 0.07,
         "derm_referral": 0.45, "derm_referral_low": 0.41, "derm_referral_high": 0.49,
         "clin_mr": 0.09, "clin_low": 0.06, "clin_high": 0.13,
         "clin_referral": 0.52, "clin_referral_low": 0.48, "clin_referral_high": 0.56},
        {"model": "DINOv2", "cancer_type": "BCC", "n_pos": 60,
         "derm_mr": 0.03, "derm_low": 0.01, "derm_high": 0.06,
         "derm_referral": 0.44, "derm_referral_low": 0.40, "derm_referral_high": 0.48,
         "clin_mr": 0.06, "clin_low": 0.03, "clin_high": 0.10,
         "clin_referral": 0.50, "clin_referral_low": 0.46, "clin_referral_high": 0.54},
        {"model": "DINOv2", "cancer_type": "SCC", "n_pos": 44,
         "derm_mr": nan, "derm_low": nan, "derm_high": nan,
         "derm_referral": nan, "derm_referral_low": nan, "derm_referral_high": nan,
         "clin_mr": nan, "clin_low": nan, "clin_high": nan,
         "clin_referral": nan, "clin_referral_low": nan, "clin_referral_high": nan},
    ],
    "F5",
)

EXAMPLE_F6 = {
    "example": True,
    "title": EXAMPLE_TITLES["F6"],
    "population": EXAMPLE_POPULATION,
    "n_pos": 120,
    "mix": 0.012,
    "appearance": 0.021,
    "source_slack": -0.004,
    "excess": 0.029,
    "observed_low": 0.065,
    "observed_high": 0.095,
    "referral_rate": 0.55,
    "referral_low": 0.50,
    "referral_high": 0.60,
}

EXAMPLE_F7 = {
    "example": True,
    "title": EXAMPLE_TITLES["F7"],
    "population": EXAMPLE_POPULATION,
    "mix": "estimated",
    "rows": [
        {"stage": "before", "n_pos": 120, "miss_rate": 0.080, "miss_low": 0.060, "miss_high": 0.100,
         "referral_rate": 0.40, "referral_low": 0.36, "referral_high": 0.44},
        {"stage": "after", "n_pos": 120, "miss_rate": 0.045, "miss_low": 0.030, "miss_high": 0.060,
         "referral_rate": 0.62, "referral_low": 0.58, "referral_high": 0.66},
    ],
}

EXAMPLE_F8 = _df(
    [
        {"model": "DINOv2", "n_pos": 300, "diff": 0.010, "low": -0.010, "high": 0.030,
         "referral_rate": 0.50, "referral_low": 0.46, "referral_high": 0.54},
        {"model": "PanDerm", "n_pos": 300, "diff": -0.005, "low": -0.025, "high": 0.015,
         "referral_rate": 0.48, "referral_low": 0.44, "referral_high": 0.52},
        {"model": "EfficientNet-B3", "n_pos": 300, "diff": 0.020, "low": 0.000, "high": 0.040,
         "referral_rate": 0.55, "referral_low": 0.51, "referral_high": 0.59},
    ],
    "F8",
)

EXAMPLE_F8.attrs["contrast"] = "clinical − dermoscopy"

# Frozen from ONE synthetic run of the real threshold code (triage.guarantee.fit_threshold, study beta and delta;
# cluster job 24046, head 11c263c). Invented scores. As k grows the threshold moves UP, so misses rise towards, but stay
# below, 5% and referrals fall (plan_f9 refuses a shape where both fall with non-overlapping intervals). Wilson intervals
# from triage.stats.
EXAMPLE_F9 = _df(
    [
        {"k": 45, "miss_rate": 0.00025, "low": 0.000044, "high": 0.001415,
         "referral_rate": 0.83675, "referral_low": 0.830942, "referral_high": 0.842396},
        {"k": 60, "miss_rate": 0.00025, "low": 0.000044, "high": 0.001415,
         "referral_rate": 0.83675, "referral_low": 0.830942, "referral_high": 0.842396},
        {"k": 80, "miss_rate": 0.01525, "low": 0.011891, "high": 0.019539,
         "referral_rate": 0.536, "referral_low": 0.528265, "referral_high": 0.543718},
        {"k": 100, "miss_rate": 0.01525, "low": 0.011891, "high": 0.019539,
         "referral_rate": 0.536, "referral_low": 0.528265, "referral_high": 0.543718},
        {"k": 150, "miss_rate": 0.029, "low": 0.024235, "high": 0.034669,
         "referral_rate": 0.4705, "referral_low": 0.462774, "referral_high": 0.47824},
        {"k": 200, "miss_rate": 0.0365, "low": 0.031119, "high": 0.04277,
         "referral_rate": 0.446813, "referral_low": 0.439123, "referral_high": 0.454528},
        {"k": 300, "miss_rate": 0.0365, "low": 0.031119, "high": 0.04277,
         "referral_rate": 0.445688, "referral_low": 0.438, "referral_high": 0.453401},
        {"k": 400, "miss_rate": 0.04325, "low": 0.037372, "high": 0.050004,
         "referral_rate": 0.424875, "referral_low": 0.417234, "referral_high": 0.432552},
    ],
    "F9",
)

EXAMPLE_F10 = _df(
    [
        {"group": "group A", "n_pos": 120, "threshold": 0.50, "miss_rate": 0.05, "low": 0.03, "high": 0.08,
         "referral_rate": 0.40, "referral_low": 0.36, "referral_high": 0.44},
        {"group": "group B", "n_pos": 45, "threshold": 0.50, "miss_rate": 0.07, "low": 0.03, "high": 0.12,
         "referral_rate": 0.45, "referral_low": 0.41, "referral_high": 0.49},
        {"group": "group C", "n_pos": 44, "threshold": nan, "miss_rate": nan, "low": nan, "high": nan,
         "referral_rate": 1.0, "referral_low": nan, "referral_high": nan},
        {"group": "group D", "n_pos": 0, "threshold": nan, "miss_rate": nan, "low": nan, "high": nan,
         "referral_rate": 1.0, "referral_low": nan, "referral_high": nan},
    ],
    "F10",
)

EXAMPLE_F11 = _df(
    [
        {"dataset": ds, "predicted": p, "observed": o, "low": max(0.0, o - 0.04), "high": o + 0.04, "n": 80}
        for ds in ("dataset A", "dataset B")
        for p, o in zip([0.1, 0.3, 0.5, 0.7, 0.9], [0.12, 0.28, 0.55, 0.66, 0.88])
    ],
    "F11",
)
EXAMPLE_F11.attrs["n_rows"] = {"dataset A": 400, "dataset B": 400}  # the printed n: must equal the bins' sum

_F12_ALLOWED = {"isic2019"}  # canonical registry name; milk10k joins only after the prereg-v1 tag
_F12_REFUSED = {"ddi", "midas"}
F12_TARGET = "milk10k"
PREREG_TAG = "prereg-v1"
REPO_ROOT = Path(__file__).resolve().parents[3]
_PARTS = ("source_slack", "mix", "appearance", "excess")
_REF = ("referral_rate", "referral_low", "referral_high")


# Input checks ------------------------------------------------------------------------------------

def example_flag(result) -> bool:
    """Read the explicit example flag. Raises if it is missing or not a bool."""
    if isinstance(result, pd.DataFrame):
        flag = result.attrs.get("example")
    elif isinstance(result, dict):
        flag = result.get("example")
    else:
        raise TypeError(f"figure input must be a dict or DataFrame, got {type(result).__name__}")
    if not isinstance(flag, (bool, np.bool_)):
        raise ValueError("figure input must carry an explicit example flag (True or False)")
    return bool(flag)


def _text_field(result, key: str) -> str:
    value = result.attrs.get(key) if isinstance(result, pd.DataFrame) else result.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"figure input needs a non-empty '{key}'; the figure never invents one")
    return value.strip()


def _same_content(a, b) -> bool:
    """Content equality for figure inputs: NaN equals NaN, frames compare by values, a type mismatch is unequal."""
    if isinstance(a, pd.DataFrame) or isinstance(b, pd.DataFrame):
        return (isinstance(a, pd.DataFrame) and isinstance(b, pd.DataFrame) and a.equals(b)
                and _same_content(dict(a.attrs), dict(b.attrs)))
    if isinstance(a, dict) or isinstance(b, dict):
        return (isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys()
                and all(_same_content(a[k], b[k]) for k in a))
    if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
        return (isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b)
                and all(_same_content(x, y) for x, y in zip(a, b)))
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        try:
            return bool(np.array_equal(np.asarray(a), np.asarray(b), equal_nan=True))
        except TypeError:  # non-numeric arrays have no NaN to compare
            return bool(np.array_equal(np.asarray(a), np.asarray(b)))
    if isinstance(a, numbers.Real) and isinstance(b, numbers.Real):
        fa, fb = float(a), float(b)
        return (math.isnan(fa) and math.isnan(fb)) or fa == fb
    return type(a) is type(b) and bool(a == b)


_LABEL_ONLY = ("example", "title", "population", "contrast")  # text labels; they never change the plotted numbers


def _data_fields(mapping) -> dict:
    """The fields that carry plotted data: everything except text-only labels."""
    return {k: v for k, v in mapping.items() if k not in _LABEL_ONLY}


def _is_copy_of_example(result, example) -> bool:
    """True when `result` has the same plotted data as a module EXAMPLE object (labels ignored).

    Any real input whose plotted numbers, rows, groups or counts differ from the EXAMPLE data is allowed.
    """
    if isinstance(result, pd.DataFrame) != isinstance(example, pd.DataFrame):
        return False
    if isinstance(result, pd.DataFrame):
        return result.equals(example) and _same_content(_data_fields(result.attrs), _data_fields(example.attrs))
    return _same_content(_data_fields(result), _data_fields(example))


def _common(result) -> dict:
    """The fields every Plan needs. Checked before anything is drawn.

    An input with example=False whose plotted data equal a module EXAMPLE_* object would draw unstamped, so it is
    refused (F2). Changing only a label (population, title, contrast) does not make a real result.
    """
    example = example_flag(result)
    if not example and any(_is_copy_of_example(result, ex) for ex in _EXAMPLE_OBJECTS):
        raise ValueError(
            "an EXAMPLE_* input must keep example=True; a real result needs changed plotted data, not only labels"
        )
    return {
        "title": _text_field(result, "title"),
        "population": _text_field(result, "population"),
        "example": example,
    }


def _require_finite(frame: pd.DataFrame, columns: list[str], where: str) -> None:
    """Every plotted position must be finite. A NaN or inf position raises; it is never dropped."""
    for col in columns:
        values = pd.to_numeric(frame[col], errors="coerce").to_numpy(dtype=float)
        if not np.all(np.isfinite(values)):
            raise ValueError(f"{where}: {col} has a missing or non-finite value; every plotted position must be finite")


def _table(result, columns: list[str]) -> pd.DataFrame:
    _common(result)
    frame = result if isinstance(result, pd.DataFrame) else pd.DataFrame(result.get("rows", []))
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise ValueError(f"figure input is missing columns: {missing}")
    if frame.empty:
        raise ValueError("figure input has no rows")
    return frame.reset_index(drop=True)


def _is_number(x) -> bool:
    if x is None:
        return False
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def _check_point(record: dict, est: str, low: str, high: str, label: str,
                 ref: tuple[str, str, str] | None = _REF) -> None:
    """A drawn point needs its interval. A referral rate drawn beside it needs its own interval."""
    for col in (est, low, high):
        if not _is_number(record.get(col)):
            raise ValueError(
                f"{label}: {col} is missing or NaN. Every point needs its interval, and a bare point is never drawn."
            )
    if ref is None:
        return
    rate, rate_low, rate_high = ref
    for col in ref:
        if not _is_number(record.get(col)):
            raise ValueError(f"{label}: {col} is missing or NaN. Every referral rate needs its interval.")
    if not record[rate_low] <= record[rate] <= record[rate_high]:
        raise ValueError(f"{label}: the referral interval must satisfy low <= referral rate <= high")


def _height(n_rows: int) -> float:
    return max(2.4, 1.2 + 0.32 * n_rows)


# Refer-everyone rows: 100% referral is exact by definition, so it has no interval (V2).
_REFER_ALL = {"referral": 1.0, "referral_text": "100% (refer everyone)"}


def _point(record: dict, name: str, colour: str, est: str, low: str, high: str, marker: str = "o") -> dict:
    """One drawn point with its referral rate and referral interval (single-camera layout)."""
    return {"name": name, "colour": colour, "marker": marker, "estimate": record[est], "low": record[low],
            "high": record[high], "referral": record["referral_rate"], "referral_low": record["referral_low"],
            "referral_high": record["referral_high"]}


# Waterfall (F6) ------------------------------------------------------------------------------------

_DERM_MARKER = "s"  # dermoscopy is a square, clinical a circle: identity never rests on colour alone
_CLIN_MARKER = "o"


def waterfall_bars(result: dict) -> list[tuple[str, float, str]]:
    """Bars for F6: the promise, then source slack, mix, appearance, observed. Raises if parts do not add up.

    Every part, the observed interval and the referral rate must be finite. A NaN part raises, and so does a
    gap between the parts and the excess above 1e-9.

    The "observed" bar is derived here as beta plus the excess; it is not an independent measurement. Task 17
    must pass its own observed miss rate and compare it with this bar, rather than trusting the bar.
    """
    _common(result)
    numeric = _PARTS + ("observed_low", "observed_high", "n_pos") + _REF
    missing = [k for k in numeric if k not in result]
    if missing:
        raise ValueError(f"F6 input is missing keys: {missing}")
    for k in numeric:
        if not _is_number(result[k]):
            raise ValueError(f"F6: {k} is missing, NaN or infinite")
    beta = load_study().beta
    slack, mix, appearance, excess = (float(result[k]) for k in _PARTS)
    gap = slack + mix + appearance - excess
    if abs(gap) > 1e-9:
        raise ValueError(f"F6 parts do not add up to the excess: off by {gap}")
    if not result["referral_low"] <= result["referral_rate"] <= result["referral_high"]:
        raise ValueError("F6: the referral interval must satisfy low <= referral rate <= high")
    observed = beta + excess
    low, high = float(result["observed_low"]), float(result["observed_high"])
    if not low - 1e-9 <= observed <= high + 1e-9:
        raise ValueError(
            f"F6: the observed interval ({low:.4f} to {high:.4f}) must bracket the observed miss rate "
            f"beta + excess = {observed:.4f}"
        )
    return [
        (promised_label(), beta, "total"),
        ("source slack", slack, "delta"),
        ("mix", mix, "delta"),
        ("appearance", appearance, "delta"),
        ("observed", observed, "total"),
    ]


# Plans (checked inputs, no drawing) -------------------------------------------------------------

# Display ruling 2 (review-14 part B stage 2): plain names in real figures, never internal ids.
DISPLAY_NAMES = {
    "isic2019": "ISIC 2019", "milk10k": "MILK10k", "padufes20": "PAD-UFES-20",
    "dinov2_vitb14": "DINOv2", "effnet_b3": "EfficientNet-B3", "panderm_base": "PanDerm",
}
# Display ruling 3: the F3 caption says the threshold was chosen on the test set it is measured on.
F3_PICKED_CAPTION = (
    "The threshold was picked on the same ISIC 2019 test set: the trade-off, not the calibrated rule."
)


def display_name(key: str) -> str:
    if key not in DISPLAY_NAMES:
        raise ValueError(f"no plain name for {key!r}; known: {sorted(DISPLAY_NAMES)}")
    return DISPLAY_NAMES[key]


def f3_finding(df: pd.DataFrame) -> str:
    """Display ruling 3: the referral rate at the largest threshold whose measured miss rate is at most 5%."""
    ok = df[[round(float(m), 10) <= 0.05 for m in df["miss_rate"]]]
    if ok.empty:
        return "On ISIC 2019, no tested threshold keeps missed cancers at 5% or below"
    row = ok.loc[ok["threshold"].idxmax()]
    pct = round(100 * float(row["referral_rate"]))
    return f"On ISIC 2019, missing at most 5% of cancers means referring about {pct}% of lesions"


def f11_finding(df: pd.DataFrame, model: str) -> str:
    """Display ruling 3: the weighted mean prediction against the Wilson interval of the pooled observed rate."""
    if df["dataset"].nunique() != 1:
        raise ValueError("F11 finding: one dataset at a time")
    n = df["n"].astype(int)
    total = int(n.sum())
    predicted = float((df["predicted"].astype(float) * n).sum() / total)
    events = int(round(float((df["observed"].astype(float) * n).sum())))
    low, high = wilson(events, total)
    if predicted > high:
        verb = "overstates"
    elif predicted < low:
        verb = "understates"
    else:
        verb = "matches"
    return f"The {model} score {verb} cancer risk on ISIC 2019"


def plan_f3(result) -> Plan:
    df = _table(result, ["threshold", "miss_rate", "miss_low", "miss_high", *_REF])
    _require_finite(df, ["threshold"], "F3")
    rows = df.to_dict("records")
    for r in rows:
        _check_point(r, "miss_rate", "miss_low", "miss_high", f"threshold {r['threshold']}")
    # A miss is a cancer scoring below the threshold, and a referral is a score at or above it. So as the threshold
    # rises, misses can only stay or grow and referrals can only stay or fall. Anything else is impossible.
    ordered = sorted(rows, key=lambda r: float(r["threshold"]))
    if any(b["miss_rate"] < a["miss_rate"] for a, b in zip(ordered, ordered[1:])):
        raise ValueError("F3: a miss rate falls as the threshold rises, which cannot happen (a miss is a cancer below it)")
    if any(b["referral_rate"] > a["referral_rate"] for a, b in zip(ordered, ordered[1:])):
        raise ValueError("F3: a referral rate rises as the threshold rises, which cannot happen (referral is score >= threshold)")
    return Plan(**_common(result), width=SINGLE_IN, height=3.6, panels=("miss rate", "referral rate"), rows=rows,
                markers=len(rows) <= 15)


def _n_cancers(result) -> int:
    value = result.attrs.get("n_cancers") if isinstance(result, pd.DataFrame) else result.get("n_cancers")
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value <= 0:
        raise ValueError("F4 input needs a positive integer 'n_cancers' (the calibration cancers behind each rate)")
    return int(value)


def f4_bin_edges(result) -> np.ndarray:
    """Histogram edges. A table with per-repeat `n_eval` (decision 2026-12-23-17: evaluation halves differ by a few
    cancers) uses fixed bins of width 0.005. Otherwise the edges are centred on each possible miss rate k/n, so every
    bin has width 1/n, and off-grid rates raise."""
    if "n_eval" in _table(result, ["miss_rate"]).columns:
        values = pd.to_numeric(_table(result, ["miss_rate"])["miss_rate"]).to_numpy(dtype=float)
        top = float(values.max()) + 0.005
        return np.arange(-0.0025, top + 0.005, 0.005)
    n = _n_cancers(result)
    values = pd.to_numeric(_table(result, ["miss_rate"])["miss_rate"]).to_numpy(dtype=float)
    scaled = values * n
    if not np.allclose(scaled, np.round(scaled), atol=1e-6):
        raise ValueError(f"F4: miss rates must be steps of 1/{n}; a value is off that grid")
    k = np.round(scaled).astype(int)
    return (np.arange(k.min(), k.max() + 2) - 0.5) / n





# Decision 2026-12-23-17, revision 1: F4 is a code check, not evidence. Both halves come from one pool.
F4_CAPTION = (
    "Both halves come from one ISIC 2019 pool (biopsy rule, decision 2026-12-21-16), so this is an illustration and a "
    "code check, not evidence that the promise holds for new patients (H1 and H2 test that). The 200 repeats share one "
    "pool and are not independent: no p-value or interval is computed from them."
)
F11_NOTE = ("Biopsy rule (decision 2026-12-21-16): confirmed cancers plus all non-cancers. "
            "The curve describes these rows, not every patient.")


def _f4_summary(result) -> dict:
    return dict(result.attrs) if isinstance(result, pd.DataFrame) else dict(result)


def _f4_notes(result) -> tuple[str, str, str]:
    """The three separate numbers of revision 1. Number 2 says "at most" when cancer scores are tied."""
    s = _f4_summary(result)
    needed = ("observed_share_above_beta", "expected_share_above_beta", "design_share_above_beta",
              "tied_cancer_scores", "n_repeats")
    missing = [k for k in needed if k not in s]
    if missing:
        raise ValueError(f"F4 needs {missing} from the repeated-calibration summary (decision 2026-12-23-17)")
    for k in needed[:3]:
        if not (math.isfinite(float(s[k])) and 0.0 <= float(s[k]) <= 1.0):
            raise ValueError(f"F4 {k} must be a share in [0, 1]")
    tied, n_rep = int(s["tied_cancer_scores"]), int(s["n_repeats"])
    beta_pct, delta_pct = f"{100 * load_study().beta:g}%", f"{100 * load_study().delta:g}%"
    line1 = (f"1. Observed: {100 * float(s['observed_share_above_beta']):.1f}% of {n_rep} repeats have a measured "
             f"miss rate above {beta_pct}")
    prefix = "at most " if tied else ""
    tie_note = f" ({tied} tied cancer scores)" if tied else ""
    line2 = (f"2. Expected by chance for those measured rates (exact): {prefix}"
             f"{100 * float(s['expected_share_above_beta']):.1f}%{tie_note}")
    line3 = (f"3. Design figure: chance that the TRUE miss rate exceeds {beta_pct}, at most {delta_pct} by "
             f"construction: {100 * float(s['design_share_above_beta']):.1f}%")
    return line1, line2, line3


def plan_f4(result) -> Plan:
    df = _table(result, ["miss_rate", "referral_rate"])
    _require_finite(df, ["miss_rate", "referral_rate"], "F4")
    edges = f4_bin_edges(result).tolist()
    rows = df.to_dict("records")
    summary = _f4_summary(result)
    if "n_repeats" in summary and int(summary["n_repeats"]) != len(rows):
        raise ValueError(f"F4: n_repeats is {summary['n_repeats']} but {len(rows)} repeats are plotted")
    if "observed_share_above_beta" in summary:  # the observed share must be the share of the plotted repeats
        plotted = float((df["miss_rate"] > load_study().beta).mean())
        if abs(float(summary["observed_share_above_beta"]) - plotted) > 1e-9:
            raise ValueError(f"F4: the observed share {summary['observed_share_above_beta']} does not match the "
                             f"plotted repeats ({plotted})")
    return Plan(**_common(result), width=DOUBLE_IN, height=4.6, panels=("miss rate", "referral rate"), rows=rows,
                notes=_f4_notes(result), edges=edges)


def plan_f5(result) -> Plan:
    cols = ["model", "cancer_type", "n_pos",
            "derm_mr", "derm_low", "derm_high", "derm_referral", "derm_referral_low", "derm_referral_high",
            "clin_mr", "clin_low", "clin_high", "clin_referral", "clin_referral_low", "clin_referral_high"]
    df = _table(result, cols)
    n_min = load_study().n_min
    rows = []
    for r in df.to_dict("records"):
        n = int(r["n_pos"])
        label = f"{r['model']} · {r['cancer_type']} (n={n})"
        if n < n_min:
            rows.append({"label": label, "kind": "refer_all", "n": n, "points": [], **_REFER_ALL})
            continue
        _check_point(r, "derm_mr", "derm_low", "derm_high", label,
                     ref=("derm_referral", "derm_referral_low", "derm_referral_high"))
        _check_point(r, "clin_mr", "clin_low", "clin_high", label,
                     ref=("clin_referral", "clin_referral_low", "clin_referral_high"))
        points = [
            {"name": "dermoscopy", "colour": COLOURS["derm"], "marker": _DERM_MARKER,
             "estimate": r["derm_mr"], "low": r["derm_low"], "high": r["derm_high"],
             "referral": r["derm_referral"], "referral_low": r["derm_referral_low"],
             "referral_high": r["derm_referral_high"]},
            {"name": "clinical", "colour": COLOURS["clinical"], "marker": _CLIN_MARKER,
             "estimate": r["clin_mr"], "low": r["clin_low"], "high": r["clin_high"],
             "referral": r["clin_referral"], "referral_low": r["clin_referral_low"],
             "referral_high": r["clin_referral_high"]},
        ]
        rows.append({"label": label, "kind": "point", "n": n, "points": points})
    return Plan(**_common(result), width=DOUBLE_IN, height=_height(len(rows)),
                panels=("miss rate", "referral rate"), rows=rows)


def plan_f6(result) -> Plan:
    bars = waterfall_bars(result)
    rows = [{"observed_low": float(result["observed_low"]), "observed_high": float(result["observed_high"])}]
    ref = float(result["referral_rate"])
    lo, hi = float(result["referral_low"]), float(result["referral_high"])
    n = int(result["n_pos"])
    notes = (f"referral rate: {ref:.0%} (interval {lo:.0%} to {hi:.0%}), n = {n} cancers",)
    return Plan(**_common(result), width=DOUBLE_IN, height=3.2, panels=("miss rate",), rows=rows,
                bars=bars, notes=notes)


def plan_f7(result) -> Plan:
    if not isinstance(result, dict) or "mix" not in result:
        raise ValueError("F7 input is a dict with 'mix' ('true' or 'estimated') and 'rows'")
    mix = result["mix"]
    if mix not in ("true", "estimated"):
        raise ValueError(f"F7 mix must be 'true' or 'estimated', got {mix!r}")
    df = _table(result, ["stage", "n_pos", "miss_rate", "miss_low", "miss_high", *_REF])
    rows = df.to_dict("records")
    for r in rows:
        _check_point(r, "miss_rate", "miss_low", "miss_high", f"stage {r['stage']}")
    note = (
        "guaranteed only under the true mix and no appearance shift (decision 05; human review pending)"
        if mix == "true" else "plug-in, no guarantee"
    )
    return Plan(**_common(result), width=SINGLE_IN, height=3.6, panels=("miss rate", "referral rate"),
                rows=rows, notes=(note,))


def plan_f8(result) -> Plan:
    df = _table(result, ["model", "n_pos", "diff", "low", "high", *_REF])
    n_min = load_study().n_min
    rows = []
    for r in df.to_dict("records"):
        n = int(r["n_pos"])
        label = f"{r['model']} (n={n})"
        if n < n_min:
            rows.append({"label": label, "kind": "refer_all", "n": n, "points": [],
                         "text": "refer everyone (no comparison)", **_REFER_ALL})
            continue
        _check_point(r, "diff", "low", "high", label)
        point = _point(r, r["model"], model_colour(r["model"]), "diff", "low", "high")
        rows.append({"label": label, "kind": "point", "n": n, "points": [point]})
    contrast = _text_field(result, "contrast")  # required: the axis must say what is compared (V3)
    return Plan(**_common(result), width=DOUBLE_IN, height=_height(len(rows)),
                panels=(f"difference in miss rate ({contrast})", "referral rate"), rows=rows)


def plan_f9(result) -> Plan:
    df = _table(result, ["k", "miss_rate", "low", "high", *_REF])
    _require_finite(df, ["k"], "F9")
    rows = df.to_dict("records")
    for r in rows:
        _check_point(r, "miss_rate", "low", "high", f"k={r['k']}")
    # With more labelled cancers k, the calibration threshold moves UP (tolerated misses r grow, and the threshold is the
    # (r + 1)-th smallest cancer score): misses rise and referrals fall. Refuse only when, from the smallest to the
    # largest k, BOTH rates fall and both pairs of intervals do not overlap (review-14 part B round 6). A dip between
    # the ends is allowed, because tolerated misses go up in steps.
    ordered = sorted(rows, key=lambda r: float(r["k"]))
    first, last = ordered[0], ordered[-1]
    both_fall = last["miss_rate"] < first["miss_rate"] and last["referral_rate"] < first["referral_rate"]
    apart = last["high"] < first["low"] and last["referral_high"] < first["referral_low"]
    if both_fall and apart:
        raise ValueError(f"F9: from k={first['k']} to k={last['k']} both the miss rate and the referral rate fall, with "
                         "intervals that do not overlap; more cancers move the threshold up, so this cannot happen")
    # Mirror case (review-14 final review): both rates rise with intervals that do not overlap. One threshold cannot
    # raise misses and referrals together, so this too cannot happen.
    both_rise = last["miss_rate"] > first["miss_rate"] and last["referral_rate"] > first["referral_rate"]
    apart_up = last["low"] > first["high"] and last["referral_low"] > first["referral_high"]
    if both_rise and apart_up:
        raise ValueError(f"F9: from k={first['k']} to k={last['k']} both the miss rate and the referral rate rise, with "
                         "intervals that do not overlap; one threshold cannot do both, so this cannot happen")
    return Plan(**_common(result), width=DOUBLE_IN, height=3.6, panels=("miss rate", "referral rate"), rows=rows,
                notes=(f"n_min = {load_study().n_min} cancers",))


def plan_f10(result) -> Plan:
    df = _table(result, ["group", "n_pos", "threshold", "miss_rate", "low", "high", *_REF])
    n_min = load_study().n_min
    rows = []
    for r in df.to_dict("records"):
        n = int(r["n_pos"])
        label = f"{r['group']} (n={n})"
        if n < n_min:
            rows.append({"label": label, "kind": "refer_all", "n": n, "points": [], **_REFER_ALL})
            continue
        _check_point(r, "miss_rate", "low", "high", label)
        point = _point(r, r["group"], COLOURS["clinical"], "miss_rate", "low", "high")
        rows.append({"label": label, "kind": "point", "n": n, "points": [point]})
    return Plan(**_common(result), width=DOUBLE_IN, height=_height(len(rows)),
                panels=("miss rate", "referral rate"), rows=rows)


def plan_f11(result) -> Plan:
    df = _table(result, ["dataset", "predicted", "observed", "low", "high", "n"])
    _require_finite(df, ["predicted"], "F11")
    rows = df.to_dict("records")
    for r in rows:
        _check_point(r, "observed", "low", "high", f"{r['dataset']} at {r['predicted']}", ref=None)
    datasets = tuple(dict.fromkeys(df["dataset"]))
    attrs = result.attrs if isinstance(result, pd.DataFrame) else result
    printed = attrs.get("n_rows")
    if not isinstance(printed, dict) or set(printed) != set(datasets):
        raise ValueError("F11 needs n_rows: the printed n for each dataset")
    for ds in datasets:  # the printed n must be the sum of that dataset's bins
        total = sum(int(r["n"]) for r in rows if r["dataset"] == ds)
        if total != int(printed[ds]):
            raise ValueError(f"F11 {ds}: the bins add up to {total}, not the printed n {printed[ds]}")
    return Plan(**_common(result), width=DOUBLE_IN, height=3.4, panels=datasets, rows=rows, notes=(F11_NOTE,))


# Drawing -------------------------------------------------------------------------------------------

def _draw_f3(plan: Plan, fig) -> None:
    ax_m, ax_r = fig.subplots(2, 1, sharex=True)
    x = [r["threshold"] for r in plan.rows]
    ax_m.fill_between(x, [r["miss_low"] for r in plan.rows], [r["miss_high"] for r in plan.rows],
                      color=COLOURS["derm"], alpha=0.5, lw=0)
    fmt = "-o" if plan.markers else "-"  # display ruling 1: the line and band; points only for 15 or fewer
    ax_m.plot(x, [r["miss_rate"] for r in plan.rows], fmt, color=COLOURS["clinical"], ms=3, lw=1)
    promised_line(ax_m)
    percent_axis(ax_m)
    ax_m.set_ylabel(plan.panels[0])
    ax_r.fill_between(x, [r["referral_low"] for r in plan.rows], [r["referral_high"] for r in plan.rows],
                      color=COLOURS["derm"], alpha=0.5, lw=0)
    ax_r.plot(x, [r["referral_rate"] for r in plan.rows], fmt, color=COLOURS["clinical"], ms=3, lw=1)
    percent_axis(ax_r)
    ax_r.set_ylabel(plan.panels[1])
    ax_r.set_xlabel("threshold (score)")


def _draw_notes(fig, grid_slot, notes) -> None:
    """Each note is its own text line in a text-only row above the plots (never a title joined with others)."""
    ax = fig.add_subplot(grid_slot)
    ax.set_axis_off()
    for i, line in enumerate(notes):
        ax.text(0.0, 1.0 - i * 0.36, line, transform=ax.transAxes, fontsize=6, va="top", ha="left",
                color=COLOURS["text"])


def _draw_f4(plan: Plan, fig) -> None:
    grid = fig.add_gridspec(3, 1, height_ratios=[0.9, 3, 3])
    _draw_notes(fig, grid[0], plan.notes)  # the three numbers of revision 1, one per line
    ax_m, ax_r = fig.add_subplot(grid[1]), fig.add_subplot(grid[2])
    ax_m.hist([r["miss_rate"] for r in plan.rows], bins=plan.edges, color=COLOURS["derm"], edgecolor="white")
    promised_line(ax_m, vertical=True)
    percent_axis(ax_m, "x")
    ax_m.set_xlabel(plan.panels[0])
    ax_m.set_ylabel("calibrations")
    ax_r.hist([r["referral_rate"] for r in plan.rows], bins=30, color=COLOURS["clinical"], edgecolor="white")
    percent_axis(ax_r, "x")
    ax_r.set_xlabel(plan.panels[1])
    ax_r.set_ylabel("calibrations")


# Room for wrapped row labels (F1): one 7 pt text line, the padding between rows, and the title, footer and axis space.
LABEL_LINE_IN = 7 * 1.25 / 72
ROW_PAD_IN = 0.10
FRAME_IN = 0.8


def _draw_dots(plan: Plan, fig, *, promise: bool = False, zero_line: bool = False) -> None:
    """Horizontal dots with intervals (left panel) and the referral rate with its interval beside them (right)."""
    ax_m, ax_r = fig.subplots(1, 2, sharey=True, gridspec_kw={"width_ratios": [2, 1]})
    n = len(plan.rows)
    ys = list(range(n))[::-1]
    if promise:
        promised_line(ax_m, vertical=True)  # drawn first, so every text box sits above it
    box = {"facecolor": "white", "edgecolor": "none"}
    for y, row in zip(ys, plan.rows):
        if row["kind"] == "refer_all":
            ax_m.text(0.5, y, row.get("text", "refer everyone (no point drawn)"), transform=ax_m.get_yaxis_transform(),
                      ha="center", va="center", fontsize=7, bbox=box, zorder=5)
            ax_r.text(0.5, y, row["referral_text"], transform=ax_r.get_yaxis_transform(),
                      ha="center", va="center", fontsize=7, bbox=box, zorder=5)
            continue
        k = len(row["points"])
        offsets = [(j - (k - 1) / 2) * 0.25 for j in range(k)]
        for p, off in zip(row["points"], offsets):
            ax_m.errorbar(p["estimate"], y + off, xerr=[[p["estimate"] - p["low"]], [p["high"] - p["estimate"]]],
                          fmt=p["marker"], color=p["colour"], ms=4, capsize=2, lw=1)
            ax_r.errorbar(p["referral"], y + off,
                          xerr=[[p["referral"] - p["referral_low"]], [p["referral_high"] - p["referral"]]],
                          fmt=p["marker"], color=p["colour"], ms=4, capsize=2, lw=1)
        if k == 2:
            ax_m.plot([row["points"][0]["estimate"], row["points"][1]["estimate"]],
                      [y + offsets[0], y + offsets[1]], color=COLOURS["grey"], lw=0.8, zorder=0)
    ax_m.set_yticks(ys)
    labels = [fit_label(fig, r["label"], 7, "row label", ROW_LABEL_FRAC) for r in plan.rows]
    ax_m.set_yticklabels(labels)
    # A wrapped row label needs more room than a one-line row. Grow the figure only when it needs it (F1),
    # so figures whose labels are one line keep their size.
    most_lines = max(label.count("\n") + 1 for label in labels)
    width_in, height_in = fig.get_size_inches()
    need_in = n * (most_lines * LABEL_LINE_IN + ROW_PAD_IN) + FRAME_IN
    if need_in > height_in:
        fig.set_size_inches(width_in, need_in)
    ax_m.set_ylim(-0.7, n - 0.3)
    ax_r.set_ylim(-0.7, n - 0.3)
    ax_m.set_xlabel(fit_label(fig, plan.panels[0], 8, "axis label", AXIS_LABEL_FRAC))
    ax_r.set_xlabel(fit_label(fig, plan.panels[1], 8, "axis label", AXIS_LABEL_FRAC))
    percent_axis(ax_m, "x")
    percent_axis(ax_r, "x")
    if zero_line:
        ax_m.axvline(0, color=COLOURS["grey"], lw=0.8)


def _draw_f5(plan: Plan, fig) -> None:
    from matplotlib.lines import Line2D

    _draw_dots(plan, fig, promise=True)
    handles = [
        Line2D([], [], marker=_DERM_MARKER, ls="", color=COLOURS["derm"], label="dermoscopy"),
        Line2D([], [], marker=_CLIN_MARKER, ls="", color=COLOURS["clinical"], label="clinical"),
    ]
    fig.legend(handles=handles, loc="upper right", ncol=2, frameon=False, bbox_to_anchor=(0.99, 0.94))


def _draw_f8(plan: Plan, fig) -> None:
    _draw_dots(plan, fig, zero_line=True)


def _draw_f10(plan: Plan, fig) -> None:
    _draw_dots(plan, fig, promise=True)


def _draw_f6(plan: Plan, fig) -> None:
    ax = fig.subplots(1, 1)
    cum = 0.0
    row = plan.rows[0]
    for i, (label, value, kind) in enumerate(plan.bars):
        if kind == "total":
            bottom, height, colour = 0.0, value, COLOURS["grey"]
            cum = value
            text = f"{value:.1%}"
            # The label sits above the higher of the bar top and the interval, so the error bar never covers it.
            top = max(value, row["observed_high"]) if i == len(plan.bars) - 1 else value
        else:
            bottom = cum if value >= 0 else cum + value
            height = abs(value)
            colour = COLOURS["pos"] if value > 0 else COLOURS["neg"]
            cum += value
            text = f"{value * 100:+.1f} pt"
            top = bottom + height
        ax.bar(i, height, bottom=bottom, color=colour, width=0.6)
        ax.text(i, top + 0.002, text, ha="center", va="bottom", fontsize=7)
    observed = plan.bars[-1][1]
    ax.errorbar(len(plan.bars) - 1, observed,
                yerr=[[observed - row["observed_low"]], [row["observed_high"] - observed]],
                fmt="none", ecolor=COLOURS["text"], capsize=3, lw=1)
    promised_line(ax)
    ax.set_xticks(range(len(plan.bars)))
    ax.set_xticklabels([b[0].replace(" ", "\n") for b in plan.bars], fontsize=7)
    percent_axis(ax)
    ax.set_ylabel(plan.panels[0])
    ax.text(0.01, 0.98, plan.notes[0], transform=ax.transAxes, ha="left", va="top", fontsize=7)


def _draw_f7(plan: Plan, fig) -> None:
    ax_m, ax_r = fig.subplots(2, 1, sharex=True)
    colours = [COLOURS["grey"], COLOURS["clinical"]]
    for i, r in enumerate(plan.rows):
        colour = colours[min(i, 1)]
        ax_m.errorbar(i, r["miss_rate"], yerr=[[r["miss_rate"] - r["miss_low"]], [r["miss_high"] - r["miss_rate"]]],
                      fmt="o", color=colour, capsize=3)
        ax_r.errorbar(i, r["referral_rate"],
                      yerr=[[r["referral_rate"] - r["referral_low"]], [r["referral_high"] - r["referral_rate"]]],
                      fmt="o", color=colour, capsize=3)
    promised_line(ax_m)
    ax_m.set_ylabel(plan.panels[0])
    ax_r.set_ylabel(plan.panels[1])
    percent_axis(ax_m)
    percent_axis(ax_r)
    ax_r.set_xticks(range(len(plan.rows)))
    ax_r.set_xticklabels([f"{r['stage']}\nn = {int(r['n_pos'])}" for r in plan.rows])
    ax_m.set_title(plan.notes[0], loc="left", fontsize=7)


def _draw_f9(plan: Plan, fig) -> None:
    ax_m, ax_r = fig.subplots(2, 1, sharex=True)
    k = [r["k"] for r in plan.rows]
    n_min = load_study().n_min
    ax_m.fill_between(k, [r["low"] for r in plan.rows], [r["high"] for r in plan.rows],
                      color=COLOURS["derm"], alpha=0.5, lw=0)
    ax_m.plot(k, [r["miss_rate"] for r in plan.rows], "-o", color=COLOURS["clinical"], ms=3, lw=1)
    promised_line(ax_m)
    ax_r.fill_between(k, [r["referral_low"] for r in plan.rows], [r["referral_high"] for r in plan.rows],
                      color=COLOURS["derm"], alpha=0.5, lw=0)
    ax_r.plot(k, [r["referral_rate"] for r in plan.rows], "-o", color=COLOURS["clinical"], ms=3, lw=1)
    for ax in (ax_m, ax_r):
        ax.axvline(n_min, color=COLOURS["grey"], lw=0.8)  # solid: dashing is reserved for the promise
    ax_m.text(n_min, 1.02, plan.notes[0], transform=ax_m.get_xaxis_transform(), ha="left", va="bottom",
              fontsize=7, clip_on=False)
    percent_axis(ax_m)
    percent_axis(ax_r)
    ax_m.set_ylabel(plan.panels[0])
    ax_r.set_ylabel(plan.panels[1])
    ax_r.set_xlabel("confirmed local cancers used to calibrate (k)")


def _draw_f11(plan: Plan, fig) -> None:
    grid = fig.add_gridspec(2, len(plan.panels), height_ratios=[0.45, 3])
    _draw_notes(fig, grid[0, :], plan.notes)  # the biopsy rule and what the curve describes
    first = fig.add_subplot(grid[1, 0])
    axes = np.atleast_1d([first] + [fig.add_subplot(grid[1, i], sharex=first, sharey=first)
                                    for i in range(1, len(plan.panels))])
    for ax, dataset in zip(axes, plan.panels):
        rows = [r for r in plan.rows if r["dataset"] == dataset]
        total_n = sum(int(r["n"]) for r in rows)
        ax.plot([0, 1], [0, 1], lw=0.8, color=COLOURS["grey"])  # solid identity line, labelled directly
        ax.text(0.02, 0.97, "observed = predicted", transform=ax.transAxes, ha="left", va="top", fontsize=6)
        ax.errorbar([r["predicted"] for r in rows], [r["observed"] for r in rows],
                    yerr=[[r["observed"] - r["low"] for r in rows], [r["high"] - r["observed"] for r in rows]],
                    fmt="o", color=COLOURS["clinical"], ms=4, capsize=2)
        ax.set_title(f"{DISPLAY_NAMES.get(dataset, dataset)} (n={total_n})", fontsize=8)  # examples keep their names
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        percent_axis(ax, "x")
        percent_axis(ax, "y")
        ax.set_xlabel("predicted probability")
    axes[0].set_ylabel("observed cancer rate")


# Public figures ------------------------------------------------------------------------------------

def _prereg_tag_exists(repo_root: Path) -> bool:
    """True only when this repository carries the tag prereg-v1 (the shared guard decides; see guard.tag_present)."""
    return guard.tag_present(repo_root)


def f12_guard(dataset: str, repo_root: Path = REPO_ROOT) -> None:
    """F12 uses ISIC 2019 images, and MILK10k only after registration (tag prereg-v1).

    DDI and MIDAS are refused everywhere. Any other name, including PAD-UFES-20, raises. MILK10k is a target
    dataset: before the tag exists its scores may not be read, so F12 refuses it (plan 6.1, Task 15).
    """
    name = str(dataset).strip().lower()
    if name in _F12_REFUSED:
        raise ValueError(f"F12 refuses {dataset!r}: DDI and MIDAS images never leave the cluster")
    if name == F12_TARGET:
        if not _prereg_tag_exists(Path(repo_root)):
            raise ValueError(f"F12 refuses {dataset!r} until the {PREREG_TAG} tag exists (registration, Task 15)")
        return
    if name not in _F12_ALLOWED:
        raise ValueError(f"F12 refuses {dataset!r}; allowed: isic2019 (milk10k after {PREREG_TAG})")


def _result_datasets(result) -> set[str]:
    """Every dataset label a figure input carries: a 'dataset' key or column, and each row's dataset."""
    names: set[str] = set()
    if isinstance(result, pd.DataFrame):
        if "dataset" in result.columns:
            names |= {str(v) for v in result["dataset"]}
    elif isinstance(result, dict):
        if "dataset" in result:
            names.add(str(result["dataset"]))
        for row in result.get("rows") or []:
            if isinstance(row, dict) and "dataset" in row:
                names.add(str(row["dataset"]))
    return names


def _figure(figure_id: str, plan_fn, draw_fn, result, out: Path) -> Path:
    """The one route every public figure goes through: the shared guard, then the plan, then the file."""
    guard.admit_figure(figure_id, example_flag(result), _result_datasets(result))
    return render(plan_fn(result), draw_fn, out)


def f3(result, out: Path) -> Path:
    return _figure("f3", plan_f3, _draw_f3, result, out)


def f4(result, out: Path) -> Path:
    return _figure("f4", plan_f4, _draw_f4, result, out)


def f5(result, out: Path) -> Path:
    return _figure("f5", plan_f5, _draw_f5, result, out)


def f6(result, out: Path) -> Path:
    return _figure("f6", plan_f6, _draw_f6, result, out)


def f7(result, out: Path) -> Path:
    return _figure("f7", plan_f7, _draw_f7, result, out)


def f8(result, out: Path) -> Path:
    return _figure("f8", plan_f8, _draw_f8, result, out)


def f9(result, out: Path) -> Path:
    return _figure("f9", plan_f9, _draw_f9, result, out)


def f10(result, out: Path) -> Path:
    return _figure("f10", plan_f10, _draw_f10, result, out)


def f11(result, out: Path) -> Path:
    return _figure("f11", plan_f11, _draw_f11, result, out)


# Task 14B: F1, F2, F12, F13 ----------------------------------------------------------------------------

_SUBTYPES = ("MEL", "BCC", "SCC", "AK", "NONE")
_CANCERS = ("MEL", "BCC", "SCC")
_MAX_TILES = 8  # misses drawn per group; any others are counted in the row label, never dropped silently
_F13_COLUMNS = ("umap1", "umap2", "camera")  # an allowlist: any other column is refused (no scores, no diagnosis)
_F13_OPTIONAL = ("dataset",)
_F13_CAMERAS = ("dermoscopy", "clinical")
_F1_STEPS = (  # step prefix -> kind; a step that starts with none of these raises
    ("rows hashed", "total"), ("excluded", "excluded"), ("usable", "kept"), ("unlabelled", "kept"),
    ("source split", "split"), ("target draw", "draw"), ("unsplit", "draw"),
)
_F1_COLS = ("images", "lesions", "clusters")


def _refuse_dd(values) -> None:
    """DDI and MIDAS rows never enter these figures (decision: DDI is test-only, MIDAS stays on the cluster)."""
    for v in values:
        if str(v).strip().lower() in _F12_REFUSED:
            raise ValueError(f"DDI and MIDAS rows never enter these figures (refused: {v!r})")


def _f1_kind(step) -> str:
    text = str(step).strip().lower()
    for prefix, kind in _F1_STEPS:
        if text.startswith(prefix):
            return kind
    raise ValueError(f"F1 step not recognised: {step!r}")


def _f1_frame(result) -> pd.DataFrame:
    df = _table(result, ["dataset", "step", *_F1_COLS])
    _refuse_dd(df["dataset"])
    for step in df["step"]:
        _f1_kind(step)  # an unknown step raises here
    return df


def _sum_kind(frame: pd.DataFrame, kinds, col: str) -> int:
    return int(pd.to_numeric(frame.loc[frame["kind"].isin(kinds), col]).sum())


def f1_balance_problems(df: pd.DataFrame) -> list[str]:
    """The count identities the CSV states, per dataset and per image, lesion and cluster count.

    Rows hashed minus exclusions must equal usable plus unlabelled rows, and any source split must add up to the
    usable rows. The MILK10k target draw is not checked: no row says how the draw is built (reported, not guessed).
    """
    frame = df.copy()
    frame["kind"] = frame["step"].map(_f1_kind)
    problems = []
    for ds, g in frame.groupby("dataset", sort=False):
        for col in _F1_COLS:
            total = _sum_kind(g, ["total"], col)
            excluded = _sum_kind(g, ["excluded"], col)
            kept = _sum_kind(g, ["kept"], col)
            if col == "images":
                # an image is in exactly one row: the counts partition exactly
                if total - excluded != kept:
                    problems.append(
                        f"{ds} images: rows hashed {total} minus excluded {excluded} is {total - excluded}, "
                        f"but usable and unlabelled rows total {kept} (balance)"
                    )
                if (g["kind"] == "split").any():
                    split = _sum_kind(g, ["split"], col)
                    if split != kept:
                        problems.append(f"{ds} images: source splits total {split}, usable rows total {kept} (balance)")
                if (g["kind"] == "draw").any():  # pool, test and unsplit make up the usable labelled images
                    drawn = _sum_kind(g, ["draw"], col)
                    labelled = int(pd.to_numeric(g.loc[g["step"].str.strip().str.lower().str.startswith("usable"),
                                                       col]).sum())
                    if drawn != labelled:
                        problems.append(
                            f"{ds} images: target draw rows total {drawn}, usable labelled rows total {labelled} (balance)"
                        )
            elif total > excluded + kept:
                # a lesion or a cluster can have images in more than one row, so the parts may sum to more than
                # the total; the total can never be more than the parts
                problems.append(
                    f"{ds} {col}: rows hashed {total} exceed excluded {excluded} plus usable and unlabelled "
                    f"{kept} (balance)"
                )
    return problems


def f2_against_f1_problems(f2: pd.DataFrame, f1: pd.DataFrame) -> list[str]:
    """F2's per-dataset image and lesion totals must equal F1's usable rows (labelled; unlabelled excluded)."""
    usable = f1.copy()
    usable["kind"] = usable["step"].map(_f1_kind)
    usable = usable[usable["step"].str.strip().str.lower().str.startswith("usable")]
    problems = []
    for ds, g in f2.groupby("dataset", sort=False):
        ref = usable[usable["dataset"] == ds]
        if ref.empty:
            continue  # no F1 flow for this dataset in the file: nothing to check against
        for col in ("images", "lesions"):
            got = int(pd.to_numeric(g[col]).sum())
            want = int(pd.to_numeric(ref[col]).sum())
            if got != want:
                problems.append(f"{ds} {col}: F2 totals {got}, F1 usable rows total {want} (balance)")
    return problems


# F1 flow (review-14 round 4, exact layout): per dataset, the archive, then the labelled and usable images, then the
# study split in a row below. Exclusions and no-label rows branch to the right. Zero-image rows are left out (the
# caption says so). Lesion and cluster counts are printed per CSV row only; they are never added across rows.
_DISPLAY = {"isic2019": "ISIC 2019", "milk10k": "MILK10k", "padufes20": "PAD-UFES-20"}
_F1_FILL = {"archive": "white", "usable": "derm", "split": "derm", "draw": "derm",
            "excluded": "grey", "unlabelled": "grey", "set_aside": "grey"}
_F1_TEXT, _F1_LINE, _F1_PAD = 6.5, 8.0, 5.0  # points: text size, line pitch, padding inside a box
_F1_GAP, _F1_SIDE_GAP, _F1_HEAD = 10.0, 6.0, 16.0  # gaps between rows and side boxes; header space above boxes
_F1_TOP, _F1_BOTTOM = 0.92, 0.04  # figure fractions for the bands
_AK_SENSITIVITY = "(kept for the sensitivity check)"


def _display(dataset) -> str:
    return _DISPLAY.get(str(dataset).strip().lower(), str(dataset))


def _plain_reason(step: str) -> str:
    """The exclusion reason in plain words: no method note, no underscores, the two collision categories named."""
    text = re.sub(r"\s*\(plan [^)]*\)", "", str(step)).strip()
    text = re.sub(r"^excluded:\s*", "", text, flags=re.IGNORECASE).replace("_", " ").strip()
    low = text.lower()
    if low.startswith("collision"):
        if "at least one malignant" in low:
            return "Collision lesion, at least one malignant part"
        if "benign" in low:
            return "Collision lesion, benign parts only"
    if low.startswith("contradictory duplicate"):
        return "Contradictory duplicates"
    return text[:1].upper() + text[1:]


def _flow_item(step: str, dataset: str) -> tuple[str, str]:
    """(role, plain label) for one CSV step. Roles: archive, excluded, usable, unlabelled, split, draw, set_aside."""
    s = str(step).strip().lower()
    if s.startswith("rows hashed"):
        return "archive", "In the archive"
    if s.startswith("excluded"):
        return "excluded", f"Excluded: {_plain_reason(step)}"
    if s.startswith("usable: all"):
        return "usable", "Labelled and usable: cancers and non-cancers"
    if s.startswith("usable: train only"):
        return "usable", "Labelled and usable: actinic keratosis"
    if s.startswith("unlabelled"):
        return "unlabelled", "No label: not used"
    if s.startswith("source split"):
        part = s.split(":", 1)[1].strip()
        names = {"train": "Training", "calib": "Calibration", "test": "Test"}
        return "split", names.get(part, part.capitalize())
    if s.startswith("target draw"):
        part = s.split(":", 1)[1].strip() if ":" in s else s
        return "draw", f"{part.capitalize()} (draw 0)"
    if s.startswith("unsplit"):
        return "set_aside", "Set aside: also in ISIC 2019"
    raise ValueError(f"F1 step not recognised: {step!r}")


def _f1_label(dataset, step: str) -> str:
    return f"{_display(dataset)}: {_flow_item(step, dataset)[1]}"


def _count_text(images: int, lesions: int, clusters: int) -> str:
    def plural(n, word, plural_word):
        return f"{n:,} {word}" if n == 1 else f"{n:,} {plural_word}"

    return " / ".join([plural(images, "image", "images"), plural(lesions, "lesion", "lesions"),
                       plural(clusters, "cluster", "clusters")])


def _f1_items(ds: str, g: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """Boxes and arrows for one dataset, built from its CSV rows (images only add up; see f1_balance_problems)."""
    items: list[dict] = []
    arrows: list[tuple] = []
    recs = g.to_dict("records")

    def add(role, label, count_text="", extra=(), images=0):
        item = {"id": f"{ds}:{len(items)}", "role": role, "kind": role, "label": label, "count_text": count_text,
                "extra": list(extra), "images": int(images)}
        items.append(item)
        return item["id"]

    used_all = sum(int(r["images"]) for r in recs if str(r["step"]).lower().startswith("usable: all"))
    used_ak = sum(int(r["images"]) for r in recs if str(r["step"]).lower().startswith("usable: train only"))
    used_total = used_all + used_ak
    archive = used = None
    for r in recs:
        if int(r["images"]) == 0:  # left out; the caption says so
            continue
        step = str(r["step"]).strip().lower()
        role, label = _flow_item(r["step"], ds)
        if role in ("archive", "excluded", "unlabelled", "set_aside"):
            item = add(role, label, _count_text(int(r["images"]), int(r["lesions"]), int(r["clusters"])),
                       images=int(r["images"]))
            if role == "archive":
                archive = item
        elif role == "split" or role == "draw":
            add(role, f"{label}: {int(r['images']):,} images", images=int(r["images"]))
    if archive is None:
        raise ValueError(f"F1 {ds}: no 'rows hashed' row")
    if used_total:
        if str(ds).lower() == "isic2019":
            ak_line = f"of which actinic keratosis: {used_ak:,} (training only)"
        else:
            ak_line = f"of which actinic keratosis: {used_ak:,} {_AK_SENSITIVITY}"
        used = add("usable", f"Labelled and usable: {used_total:,} images",
                   extra=[ak_line, f"The other {used_all:,} are cancers and non-cancers"], images=used_total)
    for it in items:
        if it["role"] in ("excluded", "unlabelled"):
            arrows.append(("side", archive, it["id"]))
        if it["role"] == "set_aside" and used:
            arrows.append(("side", used, it["id"]))
        if it["role"] in ("split", "draw") and used:
            arrows.append(("down", used, it["id"]))
    if used:
        arrows.insert(0, ("down", archive, used))
    return items, arrows


def plan_f1(result) -> Plan:
    df = _f1_frame(result)
    problems = f1_balance_problems(df)
    if problems:
        raise ValueError("F1 counts do not balance: " + "; ".join(problems))
    rows, columns, study, arrows = [], {}, {}, []
    for ds, g in df.groupby("dataset", sort=False):
        ds = str(ds)
        items, arr = _f1_items(ds, g)
        columns[ds] = items
        arrows.extend(arr)
        study[ds] = sum(it["images"] for it in items if it["role"] in ("split", "draw"))
        for r in g.to_dict("records"):
            role, label = _flow_item(r["step"], ds)
            rows.append({"dataset": ds, "step": str(r["step"]), "label": f"{_display(ds)}: {label}", "kind": role,
                         "images": int(r["images"]), "lesions": int(r["lesions"]), "clusters": int(r["clusters"])})
    plan = Plan(**_common(result), width=DOUBLE_IN, height=10.0, panels=tuple(columns), rows=rows,
                columns=columns, arrows=arrows, study=study)
    plan.note_zero_rows_left_out = True
    return plan


def f1_row_labels(df: pd.DataFrame) -> list[str]:
    """The plain row labels the F1 figure prints (dataset and flow item), for tests and the figure alike."""
    return [_f1_label(r["dataset"], r["step"]) for _, r in df.iterrows()]


def _wrap_pts(text: str, width_pt: float, size: float) -> list[str]:
    """Wrap text to a box width in points, using a conservative average character width."""
    import textwrap

    return textwrap.wrap(text, max(10, int((width_pt - 8) / (0.56 * size))))


def _f1_lines(item: dict, width_pt: float) -> list[str]:
    lines = _wrap_pts(item["label"], width_pt, _F1_TEXT)
    if item["count_text"]:
        lines += _wrap_pts(item["count_text"], width_pt, _F1_TEXT)
    for extra in item["extra"]:
        lines += _wrap_pts(extra, width_pt, _F1_TEXT)
    return lines


def _f1_layout(items: list[dict], width: float) -> dict:
    """Box positions for one dataset, in points from the top of its band. Returns the boxes and the band's need.

    Row 1: the archive (left) with exclusions and no-label rows stacked to the right.
    Row 2: the labelled and usable box (left) with the set-aside box to the right.
    Row 3: the study split, one box per split side by side, each fed from the usable box.
    """
    left, right = (4.0, width * 0.56), (width * 0.62, width - 4.0)  # wide enough for the actinic keratosis line
    pos: dict = {}

    def box(item, x0, x1, top):
        lines = _f1_lines(item, (x1 - x0) - 8)
        height = len(lines) * _F1_LINE + 2 * _F1_PAD
        pos[item["id"]] = (x0, x1, top, top + height, lines)
        return top + height

    by_role = {}
    for it in items:
        by_role.setdefault(it["role"], []).append(it)
    archive_bottom = box(by_role["archive"][0], *left, _F1_HEAD)
    side_y = _F1_HEAD
    for it in by_role.get("excluded", []) + by_role.get("unlabelled", []):
        side_y = box(it, *right, side_y) + _F1_SIDE_GAP
    row1 = max(archive_bottom, side_y - _F1_SIDE_GAP)
    used_top = row1 + _F1_GAP
    used_bottom = box(by_role["usable"][0], *left, used_top) if "usable" in by_role else used_top
    set_bottom = used_top
    for it in by_role.get("set_aside", []):
        set_bottom = box(it, *right, used_top)
    row2 = max(used_bottom, set_bottom)
    bottom = by_role.get("split", []) + by_role.get("draw", [])
    row3_top = row2 + 2 * _F1_GAP
    gap = 6.0
    width_each = (width - 8.0 - gap * (len(bottom) - 1)) / len(bottom)
    need = row3_top
    for k, it in enumerate(bottom):
        x0 = 4.0 + k * (width_each + gap)
        need = max(need, box(it, x0, x0 + width_each, row3_top))
    return {"boxes": pos, "need": need}


def _draw_f1(plan: Plan, fig) -> None:
    """One band per dataset, stacked down the page. Each band is as tall as its own boxes need, and spare height is
    shared out equally. If the boxes do not fit on the page, this raises."""
    from matplotlib.patches import Rectangle

    fig_w, fig_h = fig.get_figwidth() * 72, fig.get_figheight() * 72
    width = 0.98 * fig_w
    names = list(plan.columns)
    layouts = {ds: _f1_layout(plan.columns[ds], width) for ds in names}
    available = (_F1_TOP - _F1_BOTTOM) * fig_h
    total_need = sum(layouts[ds]["need"] for ds in names)
    if total_need > available:
        raise ValueError(f"F1 does not fit one page: the bands need {total_need:.0f} pt, "
                         f"the page has {available:.0f} pt")
    spare = (available - total_need) / len(names)
    cursor = _F1_TOP
    for ds in names:
        items, lay = plan.columns[ds], layouts[ds]
        band_pt = lay["need"] + spare
        y1 = cursor
        y0 = y1 - band_pt / fig_h
        cursor = y0
        ax = fig.add_axes([0.01, y0, 0.98, y1 - y0])
        ax.set_xlim(0, width)
        ax.set_ylim(0, band_pt)
        ax.set_axis_off()
        ax.text(2, band_pt - 2, f"{_display(ds)}: {plan.study[ds]:,} images in the study",
                fontsize=7.5, va="top", ha="left", color=COLOURS["text"], weight="bold")
        pos = {k: (x0, x1, band_pt - t, band_pt - b, lines)
               for k, (x0, x1, t, b, lines) in lay["boxes"].items()}
        for kind, src, dst in plan.arrows:
            if src not in pos or dst not in pos or not str(dst).startswith(ds + ":"):
                continue
            sx0, sx1, st, sb, _ = pos[src]
            dx0, dx1, dt, db, _ = pos[dst]
            if kind == "down":
                start, end = ((sx0 + sx1) / 2, sb), ((dx0 + dx1) / 2, dt)
            else:
                start, end = (sx1, (st + sb) / 2), (dx0, (dt + db) / 2)
            ax.annotate("", xy=end, xytext=start, arrowprops=dict(
                arrowstyle="-|>", lw=0.6, color=COLOURS["grey"], shrinkA=0, shrinkB=0))
        for it in items:
            if it["id"] not in pos:
                continue
            x0, x1, t, b, lines = pos[it["id"]]
            fill = {"white": "white", "derm": COLOURS["derm"], "grey": COLOURS["grey"]}[_F1_FILL[it["role"]]]
            alpha = 1.0 if fill == "white" else (0.18 if fill == COLOURS["derm"] else 0.12)
            ax.add_patch(Rectangle((x0, b), x1 - x0, t - b, facecolor=fill, alpha=alpha,
                                   edgecolor=COLOURS["grey"], linewidth=0.6))
            for k, line in enumerate(lines):
                ax.text(x0 + 4, t - _F1_PAD - k * _F1_LINE, line, fontsize=_F1_TEXT, va="top", ha="left",
                        color=COLOURS["text"])


# F2 (review-14, round 2 ruling 3): each type's share of its dataset's cancers, one shared 0-100% scale.
_CANCER_NAMES = {"MEL": "Melanoma (MEL)", "BCC": "Basal cell carcinoma (BCC)", "SCC": "Squamous cell carcinoma (SCC)"}


def plan_f2(result) -> Plan:
    df = _table(result, ["dataset", "subtype", "images", "lesions", "clusters", "confirmed_clusters"])
    _refuse_dd(df["dataset"])
    bad = sorted(set(df["subtype"].astype(str)) - set(_SUBTYPES))
    if bad:
        raise ValueError(f"F2 subtype not recognised: {bad}")
    _require_finite(df, ["lesions"], "F2")
    datasets = tuple(dict.fromkeys(str(d) for d in df["dataset"]))
    rows, summary = [], {}
    for ds in datasets:
        g = df[df["dataset"].astype(str) == ds]
        total = int(g["lesions"].sum())
        cancers = g[g["subtype"].astype(str).isin(_CANCERS)]
        cancer_total = int(cancers["lesions"].sum())
        if total <= 0 or cancer_total <= 0:
            raise ValueError(f"F2 {ds}: needs lesions and cancers to take shares")
        for sub in _CANCERS:
            hit = cancers[cancers["subtype"].astype(str) == sub]
            if hit.empty:
                continue
            lesions = int(hit["lesions"].sum())
            rows.append({"dataset": ds, "subtype": sub, "cancer": True, "lesions": lesions,
                         "share": lesions / cancer_total})
        ak = int(g.loc[g["subtype"].astype(str) == "AK", "lesions"].sum())
        summary[ds] = {
            "cancer_share_of_lesions": f"{100 * cancer_total / total:.1f}% of lesions are cancers",
            "actinic_keratosis": f"{ak:,} actinic keratosis lesions (not cancers)",
        }
    return Plan(**_common(result), width=DOUBLE_IN, height=1.2 + 0.3 * (len(rows) + len(datasets)),
                panels=datasets, rows=rows, summary=summary)


def _draw_f2(plan: Plan, fig) -> None:
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    ax = fig.subplots(1, 1)
    ys, names, y = [], [], 0.0
    for ds in plan.panels:
        header = f"{_display(ds)}: {plan.summary[ds]['cancer_share_of_lesions']}; {plan.summary[ds]['actinic_keratosis']}"
        ax.text(0.0, y + 0.7, header, fontsize=7, fontweight="bold", va="center", ha="left", color=COLOURS["text"])
        y += 1.4
        for r in [r for r in plan.rows if r["dataset"] == ds]:
            ax.barh(y, r["share"] * 100, height=0.6, color=COLOURS["grey"])
            ax.text(r["share"] * 100 + 1, y, f"{r['lesions']:,} ({100 * r['share']:.0f}%)", va="center",
                    fontsize=6.5, color=COLOURS["text"])
            ys.append(y)
            names.append(_CANCER_NAMES[r["subtype"]])
            y += 1.0
        y += 0.6
    ax.set_yticks(ys, names, fontsize=7)
    ax.set_ylim(-0.8, y)
    ax.set_xlim(0, 100)  # one shared scale, 0 to 100 per cent of each dataset's cancers
    ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_xlabel("share of this dataset's cancers (percentage in brackets)")
    ax.invert_yaxis()


def _f12_tile(tile, dataset: str, threshold: float, group: str) -> dict:
    """A missed cancer: its dataset is checked on the tile, its score must be below the threshold, and its heat
    map must match its image pixel for pixel (in the crop frame)."""
    if not isinstance(tile, dict):
        raise ValueError(f"F12 group {group}: each tile is a dict")
    tile_ds = tile.get("dataset")
    if tile_ds is None:
        raise ValueError(f"F12 group {group}: every tile needs a dataset")
    f12_guard(tile_ds)
    if str(tile_ds).strip().lower() != str(dataset).strip().lower():
        raise ValueError(f"F12 tile dataset {tile_ds!r} differs from the figure's dataset {dataset!r}")
    score = tile.get("score")
    if not _is_number(score):
        raise ValueError(f"F12 group {group}: tile score is missing or NaN")
    if not float(score) < threshold:
        raise ValueError(
            f"F12 group {group}: a tile with score {float(score):.3f} is not a miss "
            f"(threshold {threshold:.3f}); only missed cancers are shown"
        )
    image = np.asarray(tile.get("image"))
    if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
        raise ValueError(f"F12 group {group}: tile image must be uint8 with shape (H, W, 3)")
    heat = np.asarray(tile.get("heat"), dtype=float)
    if heat.shape != image.shape[:2]:
        raise ValueError(f"F12 group {group}: heat map shape {heat.shape} does not match the image {image.shape[:2]}")
    if not (np.all(np.isfinite(heat)) and heat.min() >= 0.0 and heat.max() <= 1.0):
        raise ValueError(f"F12 group {group}: heat values must be finite and in [0, 1]")
    return {"dataset": str(tile_ds), "score": float(score), "image": image, "heat": heat}


# F12 (review-14, round 2 rulings 1 and 4): every missed cancer of every type is drawn and counted. A type under
# n_min gets an added note, never fewer misses. Rows are aligned; each drawn miss is one axes, so no empty axes.
_F12_COLS = 8
_SMALL_NOTE = "too few cancers for a promise of its own"


def plan_f12(result) -> Plan:
    if not isinstance(result, dict):
        raise TypeError("F12 input is a dict: title, population, example, dataset, threshold, groups")
    common = _common(result)
    dataset = result.get("dataset")
    if dataset is None:
        raise ValueError("F12 input needs a 'dataset'")
    f12_guard(dataset)
    threshold = result.get("threshold")
    # Re-review of cd87abd, ruling 2: a score threshold from 0 to 1 inclusive, or minus infinity (refer everyone, no misses).
    refer_everyone = isinstance(threshold, (int, float)) and not isinstance(threshold, bool) and threshold == -math.inf
    if not refer_everyone and (not _is_number(threshold) or not 0.0 <= float(threshold) <= 1.0):
        raise ValueError("F12 threshold must be a number from 0 to 1 inclusive, or minus infinity (refer everyone)")
    groups = result.get("groups")
    if not isinstance(groups, dict) or not groups:
        raise ValueError("F12 input needs 'groups' (one entry per cancer type)")
    n_min = load_study().n_min
    rows = []
    for group, spec in groups.items():
        n = spec.get("n_cancers")
        if not isinstance(n, numbers.Integral) or n < 0:
            raise ValueError(f"F12 group {group}: n_cancers must be a whole number")
        tiles = [_f12_tile(t, str(dataset), float(threshold), group) for t in spec.get("tiles", [])]
        missed = spec.get("n_missed")
        if not isinstance(missed, numbers.Integral) or isinstance(missed, bool) or missed < 0:
            raise ValueError(f"F12 group {group}: n_missed must be a whole number (every miss is drawn and counted)")
        if len(tiles) != int(missed):
            raise ValueError(f"F12 group {group}: {len(tiles)} tiles drawn but {missed} misses; every miss is drawn "
                             "and counted (review-14 final review, ruling 5)")
        under = n < n_min
        label = f"{group}: {len(tiles)} missed of {n} cancers"
        if under:
            label += f"; {_SMALL_NOTE} (n = {n})"
        rows.append({"group": group, "label": label, "refer_all": under, "n_cancers": int(n),
                     "tiles": tiles, "shown": len(tiles), "left_out": 0})
    image_rows = sum(max(1, math.ceil(len(r["tiles"]) / _F12_COLS)) for r in rows)
    plan = Plan(**common, width=DOUBLE_IN, height=1.2 + 1.3 * image_rows + 0.4 * len(rows), panels=(), rows=rows)
    # Re-review of cd87abd, ruling 1: the output check runs where the files are written (style.save). Only the built-in
    # EXAMPLE_F12 content may be written inside the repository.
    plan.carries_tiles = True
    plan.builtin_example = _same_as_example_f12(result)
    return plan


def _draw_f12(plan: Plan, fig) -> None:
    """A standard grid (tight_layout-compatible). Each type takes whole rows; its label is text above its first
    tile. The grid is as wide as the most misses in one type (at most _F12_COLS), so tiles fill the page. Unused
    cells are removed: no placeholder axes. A type with no misses gets one axes that carries its label and a note."""
    ncols = max(1, min(_F12_COLS, max(len(r["tiles"]) for r in plan.rows)))
    blocks = [max(1, math.ceil(len(r["tiles"]) / ncols)) for r in plan.rows]
    axes = fig.subplots(sum(blocks), ncols, squeeze=False, gridspec_kw={"hspace": 0.6})
    row = 0
    for r, h in zip(plan.rows, blocks):
        label = fit_label(fig, r["label"], 7, "row label", 0.9)
        used = set()
        if not r["tiles"]:
            ax = axes[row][0]
            used.add((row, 0))
            ax.set_axis_off()
            ax.text(0.0, 1.12, label, transform=ax.transAxes, fontsize=7, va="bottom", ha="left")
            ax.text(0.0, 0.2, "no misses at this threshold", transform=ax.transAxes, fontsize=6)
        for idx, tile in enumerate(r["tiles"]):
            rr, cc = row + idx // ncols, idx % ncols
            used.add((rr, cc))
            ax = axes[rr][cc]
            ax.imshow(tile["image"])
            ax.imshow(tile["heat"], cmap="magma", alpha=0.45, vmin=0.0, vmax=1.0)
            ax.set_xticks([])
            ax.set_yticks([])
            ax.set_xlabel(f"score {tile['score']:.3f}", fontsize=5, labelpad=1)
            if idx == 0:  # a text, not a title: tight_layout cannot fit a title wider than one cell
                ax.text(0.0, 1.12, label, transform=ax.transAxes, fontsize=7, va="bottom", ha="left")
        for rr in range(row, row + h):
            for cc in range(ncols):
                if (rr, cc) not in used:
                    axes[rr][cc].remove()
        row += h


def plan_f13(result) -> Plan:
    df = _table(result, list(_F13_COLUMNS))
    extra = sorted(set(map(str, df.columns)) - set(_F13_COLUMNS) - set(_F13_OPTIONAL))
    if extra:
        raise ValueError(
            f"F13 allows only the columns {list(_F13_COLUMNS + _F13_OPTIONAL)}; refused {extra} "
            "(F13 is descriptive only: no scores, no diagnosis)"
        )
    if not example_flag(result) and "dataset" not in df.columns:
        raise ValueError("a real F13 must state its origin: a dataset column (ISIC 2019 holds only dermoscopy, so a "
                         "camera map needs a stated origin)")
    if "dataset" in df.columns:
        names = {str(v).strip().lower() for v in df["dataset"]}
        _refuse_dd(names)
        if len(names) > 1:
            raise ValueError("F13 takes one dataset at a time: camera and dataset would be confounded")
    bad = sorted(set(df["camera"].astype(str)) - set(_F13_CAMERAS))
    if bad:
        raise ValueError(f"F13 camera values must be dermoscopy or clinical, got {bad}")
    _require_finite(df, ["umap1", "umap2"], "F13")
    points = [{"x": float(r["umap1"]), "y": float(r["umap2"]), "camera": str(r["camera"])}
              for r in df.to_dict("records")]
    rows = [{"camera": c, "n": sum(p["camera"] == c for p in points)} for c in _F13_CAMERAS]
    rows = [r for r in rows if r["n"] > 0]
    return Plan(**_common(result), width=DOUBLE_IN, height=3.4, panels=(), rows=rows, points=points)


def _draw_f13(plan: Plan, fig) -> None:
    ax = fig.subplots(1, 1)
    style_of = {"dermoscopy": (COLOURS["derm"], _DERM_MARKER), "clinical": (COLOURS["clinical"], _CLIN_MARKER)}
    for r in plan.rows:
        pts = [p for p in plan.points if p["camera"] == r["camera"]]
        colour, marker = style_of[r["camera"]]
        ax.scatter([p["x"] for p in pts], [p["y"] for p in pts], s=8, color=colour, marker=marker, linewidths=0,
                   label=f"{r['camera']} (n={r['n']:,})")
    ax.xaxis.set_major_locator(MaxNLocator(nbins=4))  # few ticks: neighbouring labels must not collide on a narrow axis
    ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
    ax.set_xlabel("UMAP 1 (descriptive only)")
    ax.set_ylabel("UMAP 2")
    handles, labels = ax.get_legend_handles_labels()
    fig.subplots_adjust(right=0.74)  # legend in the margin: it never sits on a point
    fig.legend(handles, labels, loc="center left", bbox_to_anchor=(0.76, 0.5), frameon=False, fontsize=7)


def f1(result, out: Path) -> Path:
    return _figure("f1", plan_f1, _draw_f1, result, out)


def f2(result, out: Path) -> Path:
    return _figure("f2", plan_f2, _draw_f2, result, out)


def f12(result, out: Path) -> Path:
    plan = plan_f12(result)
    guard.admit_figure("f12", example_flag(result), _result_datasets(result))
    return render(plan, _draw_f12, out)  # the output check is in style.save, where files are written


def f13(result, out: Path) -> Path:
    return _figure("f13", plan_f13, _draw_f13, result, out)


def _same_as_example_f12(result) -> bool:
    """True only when the F12 input is exactly the built-in EXAMPLE_F12 (same counts, scores and drawn pixels)."""
    if not isinstance(result, dict) or not example_flag(result):
        return False
    ex = EXAMPLE_F12
    if result.get("dataset") != ex["dataset"] or result.get("threshold") != ex["threshold"]:
        return False
    groups = result.get("groups") or {}
    if set(groups) != set(ex["groups"]):
        return False
    for name, spec in ex["groups"].items():
        got = groups[name]
        if got.get("n_cancers") != spec["n_cancers"] or got.get("n_missed") != spec["n_missed"]:
            return False
        if len(got.get("tiles", [])) != len(spec["tiles"]):
            return False
        for a, b in zip(got["tiles"], spec["tiles"]):
            if a.get("score") != b.get("score") or not np.array_equal(a["image"], b["image"]) \
                    or not np.array_equal(a["heat"], b["heat"]):
                return False
    return True


# Invented example inputs for F1, F2, F12, F13. Labelled EXAMPLE on every figure drawn from them.

EXAMPLE_F1 = pd.DataFrame([
    {"dataset": "example A", "step": "rows hashed (invented)", "images": 1000, "lesions": 400, "clusters": 380},
    {"dataset": "example A", "step": "excluded: invented reason", "images": 50, "lesions": 20, "clusters": 18},
    {"dataset": "example A", "step": "usable: all (invented)", "images": 900, "lesions": 360, "clusters": 342},
    {"dataset": "example A", "step": "usable: train only (invented)", "images": 50, "lesions": 20, "clusters": 20},
    {"dataset": "example A", "step": "source split: train", "images": 700, "lesions": 280, "clusters": 260},
    {"dataset": "example A", "step": "source split: calib", "images": 125, "lesions": 50, "clusters": 50},
    {"dataset": "example A", "step": "source split: test", "images": 125, "lesions": 50, "clusters": 52},
    {"dataset": "example B", "step": "rows hashed (invented)", "images": 500, "lesions": 100, "clusters": 100},
    {"dataset": "example B", "step": "usable: all (invented)", "images": 500, "lesions": 100, "clusters": 100},
])
EXAMPLE_F1.attrs = {"example": True, "title": EXAMPLE_TITLES["F1"], "population": EXAMPLE_POPULATION}

EXAMPLE_F2 = pd.DataFrame([
    {"dataset": "example A", "subtype": "MEL", "images": 60, "lesions": 40, "clusters": 40, "confirmed_clusters": 40},
    {"dataset": "example A", "subtype": "BCC", "images": 130, "lesions": 120, "clusters": 120,
     "confirmed_clusters": 100},
    {"dataset": "example A", "subtype": "SCC", "images": 35, "lesions": 30, "clusters": 30, "confirmed_clusters": 30},
    {"dataset": "example A", "subtype": "AK", "images": 45, "lesions": 40, "clusters": 40, "confirmed_clusters": 30},
    {"dataset": "example A", "subtype": "NONE", "images": 160, "lesions": 150, "clusters": 150,
     "confirmed_clusters": 60},
    {"dataset": "example B", "subtype": "MEL", "images": 15, "lesions": 15, "clusters": 15, "confirmed_clusters": 15},
    {"dataset": "example B", "subtype": "BCC", "images": 25, "lesions": 25, "clusters": 25, "confirmed_clusters": 20},
    {"dataset": "example B", "subtype": "SCC", "images": 10, "lesions": 10, "clusters": 10, "confirmed_clusters": 10},
    {"dataset": "example B", "subtype": "AK", "images": 10, "lesions": 10, "clusters": 10, "confirmed_clusters": 8},
    {"dataset": "example B", "subtype": "NONE", "images": 40, "lesions": 40, "clusters": 40, "confirmed_clusters": 15},
])
EXAMPLE_F2.attrs = {"example": True, "title": EXAMPLE_TITLES["F2"], "population": EXAMPLE_POPULATION}


def _example_tile(score: float) -> dict:
    """A flat grey placeholder with a made-up heat ramp. It is not a lesion image."""
    heat = np.outer(np.linspace(0.0, 1.0, 24), np.linspace(0.0, 1.0, 32))
    return {"dataset": "isic2019", "score": score, "image": np.full((24, 32, 3), 128, dtype=np.uint8), "heat": heat}


EXAMPLE_F12 = {
    "example": True, "title": EXAMPLE_TITLES["F12"], "population": EXAMPLE_POPULATION,
    "dataset": "isic2019", "threshold": 0.05,
    "groups": {
        "MEL": {"n_cancers": 300, "n_missed": 2, "tiles": [_example_tile(0.01), _example_tile(0.03)]},
        "BCC": {"n_cancers": 20, "n_missed": 0, "tiles": []},
    },
}

EXAMPLE_F13 = pd.DataFrame({
    "umap1": np.cos(np.linspace(0.0, 6.0, 40)) + np.repeat([0.0, 2.0], 20),
    "umap2": np.sin(np.linspace(0.0, 6.0, 40)),
    "camera": ["dermoscopy"] * 20 + ["clinical"] * 20,
    "dataset": ["example"] * 40,  # the origin a real F13 must state (round 7); the example has no real origin
})
EXAMPLE_F13.attrs = {"example": True, "title": EXAMPLE_TITLES["F13"], "population": EXAMPLE_POPULATION}

# Module EXAMPLE_* objects. Passing one of these with example=False raises (see _common).
_EXAMPLE_OBJECTS = (
    EXAMPLE_F3, EXAMPLE_F4, EXAMPLE_F5, EXAMPLE_F6, EXAMPLE_F7, EXAMPLE_F8, EXAMPLE_F9, EXAMPLE_F10, EXAMPLE_F11,
    EXAMPLE_F1, EXAMPLE_F2, EXAMPLE_F12, EXAMPLE_F13,
)
