"""Figures F3-F11 (plan 7.2). Each `fN(result, out)` writes `<out>.pdf` and `<out>.png` and returns the PDF path.

Input rules:
- Every input is a dict or a DataFrame with an explicit `example` flag (True or False). For a DataFrame
  the flag lives in `df.attrs["example"]`. A missing flag raises. Example inputs are invented data.
- A miss-rate point needs its low and high interval. A missing or NaN interval raises, and the point is
  never drawn.
- A group with fewer than `n_min` cancers (configs/study.yaml) is drawn as a labelled "refer everyone"
  row with no point (F5 and F10).
- Every figure that shows a miss rate also shows the referral rate beside it, except F11.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from triage.config import load_study
from triage.figures.style import (
    COLOURS,
    DOUBLE_IN,
    SINGLE_IN,
    Plan,
    model_colour,
    percent_axis,
    promised_label,
    promised_line,
    render,
)

TITLES = {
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

nan = math.nan

# Invented example inputs (plan 7.2). They carry example=True, so every figure drawn from them is stamped.

EXAMPLE_F3 = {
    "example": True,
    "rows": [
        {"threshold": t, "miss_rate": m, "miss_low": max(0.0, m - 0.03), "miss_high": m + 0.04, "referral_rate": r}
        for t, m, r in zip(
            [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
            [0.20, 0.15, 0.11, 0.08, 0.06, 0.045, 0.03, 0.02, 0.01],
            [0.90, 0.80, 0.70, 0.60, 0.50, 0.40, 0.30, 0.20, 0.10],
        )
    ],
}


def _df(rows: list[dict], example: bool) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    frame.attrs["example"] = example
    return frame


_F4_RNG = np.random.default_rng(0)  # invented draws for the example only
EXAMPLE_F4 = _df(
    [{"miss_rate": float(m) / 100, "referral_rate": float(r)}
     for m, r in zip(_F4_RNG.binomial(200, 0.05, size=200), _F4_RNG.normal(0.40, 0.02, size=200))],
    True,
)

EXAMPLE_F5 = _df(
    [
        {"model": "DINOv2", "cancer_type": "melanoma", "n_pos": 120,
         "derm_mr": 0.04, "derm_low": 0.02, "derm_high": 0.07, "derm_referral": 0.45,
         "clin_mr": 0.09, "clin_low": 0.06, "clin_high": 0.13, "clin_referral": 0.52},
        {"model": "DINOv2", "cancer_type": "BCC", "n_pos": 60,
         "derm_mr": 0.03, "derm_low": 0.01, "derm_high": 0.06, "derm_referral": 0.44,
         "clin_mr": 0.06, "clin_low": 0.03, "clin_high": 0.10, "clin_referral": 0.50},
        {"model": "DINOv2", "cancer_type": "SCC", "n_pos": 44,
         "derm_mr": nan, "derm_low": nan, "derm_high": nan, "derm_referral": nan,
         "clin_mr": nan, "clin_low": nan, "clin_high": nan, "clin_referral": nan},
    ],
    True,
)

EXAMPLE_F6 = {
    "example": True,
    "mix": 0.012,
    "appearance": 0.021,
    "source_slack": -0.004,
    "excess": 0.029,
    "observed_low": 0.065,
    "observed_high": 0.095,
    "referral_rate": 0.55,
}

EXAMPLE_F7 = {
    "example": True,
    "mix": "estimated",
    "rows": [
        {"stage": "before", "miss_rate": 0.080, "miss_low": 0.060, "miss_high": 0.100, "referral_rate": 0.40},
        {"stage": "after", "miss_rate": 0.045, "miss_low": 0.030, "miss_high": 0.060, "referral_rate": 0.62},
    ],
}

EXAMPLE_F8 = _df(
    [
        {"model": "DINOv2", "n_pos": 300, "diff": 0.010, "low": -0.010, "high": 0.030, "referral_rate": 0.50},
        {"model": "PanDerm", "n_pos": 300, "diff": -0.005, "low": -0.025, "high": 0.015, "referral_rate": 0.48},
        {"model": "EfficientNet-B3", "n_pos": 300, "diff": 0.020, "low": 0.000, "high": 0.040, "referral_rate": 0.55},
    ],
    True,
)

EXAMPLE_F9 = _df(
    [
        {"k": k, "referral_rate": r, "miss_rate": m, "low": max(0.0, m - 0.03), "high": m + 0.03}
        for k, r, m in zip(
            [45, 60, 77, 100, 150, 200, 300, 400],
            [0.95, 0.85, 0.75, 0.65, 0.50, 0.42, 0.33, 0.28],
            [0.12, 0.09, 0.07, 0.06, 0.05, 0.045, 0.04, 0.035],
        )
    ],
    True,
)

EXAMPLE_F10 = _df(
    [
        {"group": "group A", "n_pos": 120, "threshold": 0.50, "miss_rate": 0.05, "low": 0.03, "high": 0.08, "referral_rate": 0.40},
        {"group": "group B", "n_pos": 45, "threshold": 0.50, "miss_rate": 0.07, "low": 0.03, "high": 0.12, "referral_rate": 0.45},
        {"group": "group C", "n_pos": 44, "threshold": nan, "miss_rate": nan, "low": nan, "high": nan, "referral_rate": 1.0},
        {"group": "group D", "n_pos": 0, "threshold": nan, "miss_rate": nan, "low": nan, "high": nan, "referral_rate": 1.0},
    ],
    True,
)

EXAMPLE_F11 = _df(
    [
        {"dataset": ds, "predicted": p, "observed": o, "low": max(0.0, o - 0.04), "high": o + 0.04, "n": 80}
        for ds in ("dataset A", "dataset B")
        for p, o in zip([0.1, 0.3, 0.5, 0.7, 0.9], [0.12, 0.28, 0.55, 0.66, 0.88])
    ],
    True,
)

_F12_ALLOWED = {"isic", "milk10k"}
_F12_REFUSED = {"ddi", "midas"}
_PARTS = ("source_slack", "mix", "appearance", "excess")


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


def _table(result, columns: list[str]) -> pd.DataFrame:
    example_flag(result)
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


def _check_point(record: dict, est: str, low: str, high: str, label: str, ref: str | None = "referral_rate") -> None:
    """A drawn point needs its interval and, beside a miss rate, a referral rate. Otherwise it raises."""
    for col in (est, low, high):
        if not _is_number(record.get(col)):
            raise ValueError(
                f"{label}: {col} is missing or NaN. Every point needs its interval, and a bare point is never drawn."
            )
    if ref is not None and not _is_number(record.get(ref)):
        raise ValueError(f"{label}: {ref} is missing or NaN. The referral rate is always shown beside the miss rate.")


def _height(n_rows: int) -> float:
    return max(2.4, 1.2 + 0.32 * n_rows)


# Waterfall (F6) ------------------------------------------------------------------------------------

def waterfall_bars(result: dict) -> list[tuple[str, float, str]]:
    """Bars for F6: the promise, then source slack, mix, appearance, observed. Raises if parts do not add up."""
    example_flag(result)
    missing = [k for k in _PARTS + ("observed_low", "observed_high", "referral_rate") if k not in result]
    if missing:
        raise ValueError(f"F6 input is missing keys: {missing}")
    beta = load_study().beta
    slack, mix, appearance, excess = (float(result[k]) for k in _PARTS)
    gap = slack + mix + appearance - excess
    if abs(gap) > 1e-9:
        raise ValueError(f"F6 parts do not add up to the excess: off by {gap}")
    for k in ("observed_low", "observed_high"):
        if not _is_number(result[k]):
            raise ValueError(f"F6: {k} is missing or NaN. The observed miss rate needs its interval.")
    if not _is_number(result["referral_rate"]):
        raise ValueError("F6: referral_rate is missing or NaN. The referral rate is always shown beside the miss rate.")
    observed = beta + excess
    return [
        (promised_label(), beta, "total"),
        ("source slack", slack, "delta"),
        ("mix", mix, "delta"),
        ("appearance", appearance, "delta"),
        ("observed", observed, "total"),
    ]


# Plans (checked inputs, no drawing) -------------------------------------------------------------

def plan_f3(result) -> Plan:
    df = _table(result, ["threshold", "miss_rate", "miss_low", "miss_high", "referral_rate"])
    rows = df.to_dict("records")
    for r in rows:
        _check_point(r, "miss_rate", "miss_low", "miss_high", f"threshold {r['threshold']}")
    return Plan(TITLES["F3"], example_flag(result), SINGLE_IN, 3.6, ("miss rate", "referral rate"), rows=rows)


def plan_f4(result) -> Plan:
    df = _table(result, ["miss_rate", "referral_rate"])
    rows = df.to_dict("records")
    return Plan(
        TITLES["F4"], example_flag(result), SINGLE_IN, 3.6, ("miss rate", "referral rate"), rows=rows,
        notes=(f"{len(rows)} repeated calibrations",),
    )


def plan_f5(result) -> Plan:
    cols = ["model", "cancer_type", "n_pos", "derm_mr", "derm_low", "derm_high", "derm_referral",
            "clin_mr", "clin_low", "clin_high", "clin_referral"]
    df = _table(result, cols)
    n_min = load_study().n_min

    def points(r: dict, label: str) -> list[dict]:
        _check_point(r, "derm_mr", "derm_low", "derm_high", label, ref="derm_referral")
        _check_point(r, "clin_mr", "clin_low", "clin_high", label, ref="clin_referral")
        return [
            {"name": "dermoscopy", "colour": COLOURS["derm"], "estimate": r["derm_mr"], "low": r["derm_low"],
             "high": r["derm_high"], "referral": r["derm_referral"]},
            {"name": "clinical", "colour": COLOURS["clinical"], "estimate": r["clin_mr"], "low": r["clin_low"],
             "high": r["clin_high"], "referral": r["clin_referral"]},
        ]

    rows = []
    for r in df.to_dict("records"):
        n = int(r["n_pos"])
        label = f"{r['model']} · {r['cancer_type']} (n={n})"
        if n < n_min:
            rows.append({"label": label, "kind": "refer_all", "n": n, "points": []})
        else:
            rows.append({"label": label, "kind": "point", "n": n, "points": points(r, label)})
    return Plan(TITLES["F5"], example_flag(result), DOUBLE_IN, _height(len(rows)),
                ("miss rate", "referral rate"), rows=rows)


def plan_f6(result) -> Plan:
    bars = waterfall_bars(result)
    ref = float(result["referral_rate"])
    rows = [{"observed_low": float(result["observed_low"]), "observed_high": float(result["observed_high"])}]
    notes = (f"referral rate: {ref:.0%} of people referred",)
    return Plan(TITLES["F6"], example_flag(result), SINGLE_IN, 3.2, ("miss rate",), rows=rows,
                bars=bars, notes=notes)


def plan_f7(result) -> Plan:
    if not isinstance(result, dict) or "mix" not in result:
        raise ValueError("F7 input is a dict with 'mix' ('true' or 'estimated') and 'rows'")
    mix = result["mix"]
    if mix not in ("true", "estimated"):
        raise ValueError(f"F7 mix must be 'true' or 'estimated', got {mix!r}")
    df = _table(result, ["stage", "miss_rate", "miss_low", "miss_high", "referral_rate"])
    rows = df.to_dict("records")
    for r in rows:
        _check_point(r, "miss_rate", "miss_low", "miss_high", f"stage {r['stage']}")
    note = "guarantee: true mix" if mix == "true" else "plug-in, no guarantee"
    return Plan(TITLES["F7"], example_flag(result), SINGLE_IN, 3.6, ("miss rate", "referral rate"),
                rows=rows, notes=(note,))


def plan_f8(result) -> Plan:
    df = _table(result, ["model", "n_pos", "diff", "low", "high", "referral_rate"])
    rows = []
    for r in df.to_dict("records"):
        label = f"{r['model']} (n={int(r['n_pos'])})"
        _check_point(r, "diff", "low", "high", label)
        rows.append({"label": label, "kind": "point", "n": int(r["n_pos"]), "points": [
            {"name": r["model"], "colour": model_colour(r["model"]), "estimate": r["diff"],
             "low": r["low"], "high": r["high"], "referral": r["referral_rate"]}]})
    return Plan(TITLES["F8"], example_flag(result), DOUBLE_IN, _height(len(rows)),
                ("difference in miss rate", "referral rate"), rows=rows)


def plan_f9(result) -> Plan:
    df = _table(result, ["k", "referral_rate", "miss_rate", "low", "high"])
    rows = df.to_dict("records")
    for r in rows:
        _check_point(r, "miss_rate", "low", "high", f"k={r['k']}")
    return Plan(TITLES["F9"], example_flag(result), DOUBLE_IN, 3.6, ("miss rate", "referral rate"), rows=rows,
                notes=(f"n_min = {load_study().n_min} cancers",))


def plan_f10(result) -> Plan:
    df = _table(result, ["group", "n_pos", "threshold", "miss_rate", "low", "high", "referral_rate"])
    n_min = load_study().n_min

    def points(r: dict, label: str) -> list[dict]:
        _check_point(r, "miss_rate", "low", "high", label)
        return [{"name": r["group"], "colour": COLOURS["clinical"], "estimate": r["miss_rate"],
                 "low": r["low"], "high": r["high"], "referral": r["referral_rate"]}]

    rows = []
    for r in df.to_dict("records"):
        n = int(r["n_pos"])
        label = f"{r['group']} (n={n})"
        if n < n_min:
            rows.append({"label": label, "kind": "refer_all", "n": n, "points": []})
        else:
            rows.append({"label": label, "kind": "point", "n": n, "points": points(r, label)})
    return Plan(TITLES["F10"], example_flag(result), DOUBLE_IN, _height(len(rows)),
                ("miss rate", "referral rate"), rows=rows)


def plan_f11(result) -> Plan:
    df = _table(result, ["dataset", "predicted", "observed", "low", "high", "n"])
    rows = df.to_dict("records")
    for r in rows:
        _check_point(r, "observed", "low", "high", f"{r['dataset']} at {r['predicted']}", ref=None)
    datasets = tuple(dict.fromkeys(df["dataset"]))
    return Plan(TITLES["F11"], example_flag(result), DOUBLE_IN, 3.0, datasets, rows=rows)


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
    ax_r.plot(x, [r["referral_rate"] for r in plan.rows], "-o", color=COLOURS["clinical"], ms=3, lw=1)
    percent_axis(ax_r)
    ax_r.set_ylabel(plan.panels[1])
    ax_r.set_xlabel("threshold (score)")


def _draw_f4(plan: Plan, fig) -> None:
    ax_m, ax_r = fig.subplots(2, 1)
    ax_m.hist([r["miss_rate"] for r in plan.rows], bins=30, color=COLOURS["derm"], edgecolor="white")
    promised_line(ax_m, vertical=True)
    percent_axis(ax_m, "x")
    ax_m.set_xlabel(plan.panels[0])
    ax_m.set_ylabel("calibrations")
    ax_r.hist([r["referral_rate"] for r in plan.rows], bins=30, color=COLOURS["clinical"], edgecolor="white")
    percent_axis(ax_r, "x")
    ax_r.set_xlabel(plan.panels[1])
    ax_r.set_ylabel("calibrations")


def _draw_dots(plan: Plan, fig, *, promise: bool = False, zero_line: bool = False) -> None:
    """Horizontal dots with intervals (left panel) and the referral rate beside them (right panel)."""
    ax_m, ax_r = fig.subplots(1, 2, sharey=True, gridspec_kw={"width_ratios": [2, 1]})
    n = len(plan.rows)
    ys = list(range(n))[::-1]
    for y, row in zip(ys, plan.rows):
        if row["kind"] == "refer_all":
            ax_m.text(0.5, y, "refer everyone (no point drawn)", transform=ax_m.get_yaxis_transform(),
                      ha="center", va="center", fontsize=7, bbox={"facecolor": "white", "edgecolor": "none"})
            continue
        k = len(row["points"])
        offsets = [(j - (k - 1) / 2) * 0.25 for j in range(k)]
        for p, off in zip(row["points"], offsets):
            ax_m.errorbar(p["estimate"], y + off, xerr=[[p["estimate"] - p["low"]], [p["high"] - p["estimate"]]],
                          fmt="o", color=p["colour"], ms=4, capsize=2, lw=1)
            ax_r.plot(p["referral"], y + off, "o", color=p["colour"], ms=4)
        if k == 2:
            ax_m.plot([row["points"][0]["estimate"], row["points"][1]["estimate"]],
                      [y + offsets[0], y + offsets[1]], color=COLOURS["grey"], lw=0.8, zorder=0)
    ax_m.set_yticks(ys)
    ax_m.set_yticklabels([r["label"] for r in plan.rows])
    ax_m.set_ylim(-0.7, n - 0.3)
    ax_r.set_ylim(-0.7, n - 0.3)
    ax_m.set_xlabel(plan.panels[0])
    ax_r.set_xlabel(plan.panels[1])
    percent_axis(ax_m, "x")
    percent_axis(ax_r, "x")
    if promise:
        promised_line(ax_m, vertical=True)
    if zero_line:
        ax_m.axvline(0, color=COLOURS["grey"], lw=0.8)


def _draw_f5(plan: Plan, fig) -> None:
    from matplotlib.lines import Line2D

    _draw_dots(plan, fig, promise=True)
    handles = [
        Line2D([], [], marker="o", ls="", color=COLOURS["derm"], label="dermoscopy"),
        Line2D([], [], marker="o", ls="", color=COLOURS["clinical"], label="clinical"),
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
    xs = range(len(plan.rows))
    colours = [COLOURS["grey"], COLOURS["clinical"]]
    for i, r in enumerate(plan.rows):
        colour = colours[min(i, 1)]
        ax_m.errorbar(i, r["miss_rate"], yerr=[[r["miss_rate"] - r["miss_low"]], [r["miss_high"] - r["miss_rate"]]],
                      fmt="o", color=colour, capsize=3)
        ax_r.plot(i, r["referral_rate"], "o", color=colour)
    promised_line(ax_m)
    ax_m.set_ylabel(plan.panels[0])
    ax_r.set_ylabel(plan.panels[1])
    percent_axis(ax_m)
    percent_axis(ax_r)
    ax_r.set_xticks(list(xs))
    ax_r.set_xticklabels([r["stage"] for r in plan.rows])
    ax_m.text(0.01, 0.98, plan.notes[0], transform=ax_m.transAxes, ha="left", va="top", fontsize=7)


def _draw_f9(plan: Plan, fig) -> None:
    ax_m, ax_r = fig.subplots(2, 1, sharex=True)
    k = [r["k"] for r in plan.rows]
    n_min = load_study().n_min
    ax_m.fill_between(k, [r["low"] for r in plan.rows], [r["high"] for r in plan.rows],
                      color=COLOURS["derm"], alpha=0.5, lw=0)
    ax_m.plot(k, [r["miss_rate"] for r in plan.rows], "-o", color=COLOURS["clinical"], ms=3, lw=1)
    promised_line(ax_m)
    ax_r.plot(k, [r["referral_rate"] for r in plan.rows], "-o", color=COLOURS["clinical"], ms=3, lw=1)
    for ax in (ax_m, ax_r):
        ax.axvline(n_min, color=COLOURS["grey"], ls=":", lw=0.8)
    ax_m.text(n_min, 1.02, f"n_min = {n_min}", transform=ax_m.get_xaxis_transform(), ha="left", va="bottom",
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
        ax.plot([0, 1], [0, 1], ls="--", lw=0.9, color=COLOURS["grey"])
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
