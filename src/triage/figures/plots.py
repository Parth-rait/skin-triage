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
import numbers
from pathlib import Path

import numpy as np
import pandas as pd

from triage.config import load_study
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
    "F4": "Does the method work before any shift?",
    "F5": "Does changing the camera break it?",
    "F6": "What caused the change?",
    "F7": "What does the fix cost?",
    "F8": "Which model holds up best?",
    "F9": "How many labels does a new clinic need?",
    "F10": "For whom can we promise anything?",
    "F11": "Can the score be read as a probability?",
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
            [0.20, 0.15, 0.11, 0.08, 0.06, 0.045, 0.03, 0.02, 0.01],
            [0.90, 0.80, 0.70, 0.60, 0.50, 0.40, 0.30, 0.20, 0.10],
        )
    ],
}


def _df(rows: list[dict], fig_id: str) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    frame.attrs.update(example=True, title=EXAMPLE_TITLES[fig_id], population=EXAMPLE_POPULATION)
    return frame


_F4_RNG = np.random.default_rng(0)  # invented draws for the example only
EXAMPLE_F4 = _df(
    [{"miss_rate": float(m) / 200, "referral_rate": float(r)}
     for m, r in zip(_F4_RNG.binomial(200, 0.05, size=200), _F4_RNG.normal(0.40, 0.02, size=200))],
    "F4",
)

EXAMPLE_F4.attrs["n_cancers"] = 200  # calibration cancers behind each miss rate: rates are steps of 1/200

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

EXAMPLE_F9 = _df(
    [
        {"k": k, "referral_rate": r, "referral_low": max(0.0, r - 0.04), "referral_high": min(1.0, r + 0.04),
         "miss_rate": m, "low": max(0.0, m - 0.03), "high": m + 0.03}
        for k, r, m in zip(
            [45, 60, 77, 100, 150, 200, 300, 400],
            [0.95, 0.85, 0.75, 0.65, 0.50, 0.42, 0.33, 0.28],
            [0.12, 0.09, 0.07, 0.06, 0.05, 0.045, 0.04, 0.035],
        )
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

_F12_ALLOWED = {"isic", "milk10k"}
_F12_REFUSED = {"ddi", "midas"}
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

def plan_f3(result) -> Plan:
    df = _table(result, ["threshold", "miss_rate", "miss_low", "miss_high", *_REF])
    _require_finite(df, ["threshold"], "F3")
    rows = df.to_dict("records")
    for r in rows:
        _check_point(r, "miss_rate", "miss_low", "miss_high", f"threshold {r['threshold']}")
    return Plan(**_common(result), width=SINGLE_IN, height=3.6, panels=("miss rate", "referral rate"), rows=rows)


def _n_cancers(result) -> int:
    value = result.attrs.get("n_cancers") if isinstance(result, pd.DataFrame) else result.get("n_cancers")
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value <= 0:
        raise ValueError("F4 input needs a positive integer 'n_cancers' (the calibration cancers behind each rate)")
    return int(value)


def f4_bin_edges(result) -> np.ndarray:
    """Histogram edges centred on each possible miss rate k/n, so every bin has width 1/n. Raises off-grid rates."""
    n = _n_cancers(result)
    values = pd.to_numeric(_table(result, ["miss_rate"])["miss_rate"]).to_numpy(dtype=float)
    scaled = values * n
    if not np.allclose(scaled, np.round(scaled), atol=1e-6):
        raise ValueError(f"F4: miss rates must be steps of 1/{n}; a value is off that grid")
    k = np.round(scaled).astype(int)
    return (np.arange(k.min(), k.max() + 2) - 0.5) / n


def plan_f4(result) -> Plan:
    df = _table(result, ["miss_rate", "referral_rate"])
    _require_finite(df, ["miss_rate", "referral_rate"], "F4")
    edges = f4_bin_edges(result).tolist()
    rows = df.to_dict("records")
    return Plan(**_common(result), width=SINGLE_IN, height=3.6, panels=("miss rate", "referral rate"), rows=rows,
                notes=(f"{len(rows)} repeated calibrations",), edges=edges)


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
    return Plan(**_common(result), width=DOUBLE_IN, height=3.0, panels=datasets, rows=rows)


# Drawing -------------------------------------------------------------------------------------------

def _draw_f3(plan: Plan, fig) -> None:
    ax_m, ax_r = fig.subplots(2, 1, sharex=True)
    x = [r["threshold"] for r in plan.rows]
    ax_m.fill_between(x, [r["miss_low"] for r in plan.rows], [r["miss_high"] for r in plan.rows],
                      color=COLOURS["derm"], alpha=0.5, lw=0)
    ax_m.plot(x, [r["miss_rate"] for r in plan.rows], "-o", color=COLOURS["clinical"], ms=3, lw=1)
    promised_line(ax_m)
    percent_axis(ax_m)
    ax_m.set_ylabel(plan.panels[0])
    ax_r.fill_between(x, [r["referral_low"] for r in plan.rows], [r["referral_high"] for r in plan.rows],
                      color=COLOURS["derm"], alpha=0.5, lw=0)
    ax_r.plot(x, [r["referral_rate"] for r in plan.rows], "-o", color=COLOURS["clinical"], ms=3, lw=1)
    percent_axis(ax_r)
    ax_r.set_ylabel(plan.panels[1])
    ax_r.set_xlabel("threshold (score)")


def _draw_f4(plan: Plan, fig) -> None:
    ax_m, ax_r = fig.subplots(2, 1)
    ax_m.hist([r["miss_rate"] for r in plan.rows], bins=plan.edges, color=COLOURS["derm"], edgecolor="white")
    promised_line(ax_m, vertical=True)
    percent_axis(ax_m, "x")
    ax_m.set_xlabel(plan.panels[0])
    ax_m.set_ylabel("calibrations")
    ax_r.hist([r["referral_rate"] for r in plan.rows], bins=30, color=COLOURS["clinical"], edgecolor="white")
    percent_axis(ax_r, "x")
    ax_r.set_xlabel(plan.panels[1])
    ax_r.set_ylabel("calibrations")
    ax_r.set_title(plan.notes[0], loc="left", fontsize=7)  # the note sits on the lower panel, clear of the promise label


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
    axes = np.atleast_1d(fig.subplots(1, len(plan.panels), sharex=True, sharey=True))
    for ax, dataset in zip(axes, plan.panels):
        rows = [r for r in plan.rows if r["dataset"] == dataset]
        total_n = sum(int(r["n"]) for r in rows)
        ax.plot([0, 1], [0, 1], lw=0.8, color=COLOURS["grey"])  # solid identity line, labelled directly
        ax.text(0.02, 0.97, "observed = predicted", transform=ax.transAxes, ha="left", va="top", fontsize=6)
        ax.errorbar([r["predicted"] for r in rows], [r["observed"] for r in rows],
                    yerr=[[r["observed"] - r["low"] for r in rows], [r["high"] - r["observed"] for r in rows]],
                    fmt="o", color=COLOURS["clinical"], ms=4, capsize=2)
        ax.set_title(f"{dataset} (n={total_n})", fontsize=8)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        percent_axis(ax, "x")
        percent_axis(ax, "y")
        ax.set_xlabel("predicted probability")
    axes[0].set_ylabel("observed cancer rate")


# Public figures ------------------------------------------------------------------------------------

def f12_guard(dataset: str) -> None:
    """F12 uses ISIC and MILK10k images only. DDI and MIDAS are refused, and so is any unknown name."""
    name = str(dataset).lower()
    if name in _F12_REFUSED:
        raise ValueError(f"F12 refuses {dataset!r}: DDI and MIDAS images never leave the cluster")
    if name not in _F12_ALLOWED:
        raise ValueError(f"F12 refuses unknown dataset {dataset!r}; allowed: ISIC, MILK10k")


def f3(result, out: Path) -> Path:
    return render(plan_f3(result), _draw_f3, out)


def f4(result, out: Path) -> Path:
    return render(plan_f4(result), _draw_f4, out)


def f5(result, out: Path) -> Path:
    return render(plan_f5(result), _draw_f5, out)


def f6(result, out: Path) -> Path:
    return render(plan_f6(result), _draw_f6, out)


def f7(result, out: Path) -> Path:
    return render(plan_f7(result), _draw_f7, out)


def f8(result, out: Path) -> Path:
    return render(plan_f8(result), _draw_f8, out)


def f9(result, out: Path) -> Path:
    return render(plan_f9(result), _draw_f9, out)


def f10(result, out: Path) -> Path:
    return render(plan_f10(result), _draw_f10, out)


def f11(result, out: Path) -> Path:
    return render(plan_f11(result), _draw_f11, out)


# Module EXAMPLE_* objects. Passing one of these with example=False raises (see _common).
_EXAMPLE_OBJECTS = (
    EXAMPLE_F3, EXAMPLE_F4, EXAMPLE_F5, EXAMPLE_F6, EXAMPLE_F7, EXAMPLE_F8, EXAMPLE_F9, EXAMPLE_F10, EXAMPLE_F11,
)
