"""Figures F3-F11 (plan 7.2). STUB: functions raise NotImplementedError until the green run.

Every input is a dict or DataFrame with an explicit `example` flag (True or False).
Example inputs are invented and carry `example: True`.
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from triage.figures.style import Plan

nan = math.nan

EXAMPLE_F3 = {
    "example": True,
    "rows": [
        {"threshold": t, "miss_rate": m, "miss_low": m - 0.03, "miss_high": m + 0.04, "referral_rate": r}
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


EXAMPLE_F4 = _df(
    [{"miss_rate": 0.05 + 0.01 * ((i * 37) % 11 - 5) / 5, "referral_rate": 0.40 + 0.01 * ((i * 17) % 9 - 4) / 4}
     for i in range(200)],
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
    "observed_low": 0.020,
    "observed_high": 0.040,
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


def f12_guard(dataset: str) -> None:
    raise NotImplementedError


def waterfall_bars(result: dict) -> list[tuple[str, float, str]]:
    raise NotImplementedError


def plan_f3(result) -> Plan:
    raise NotImplementedError


def plan_f4(result) -> Plan:
    raise NotImplementedError


def plan_f5(result) -> Plan:
    raise NotImplementedError


def plan_f6(result) -> Plan:
    raise NotImplementedError


def plan_f7(result) -> Plan:
    raise NotImplementedError


def plan_f8(result) -> Plan:
    raise NotImplementedError


def plan_f9(result) -> Plan:
    raise NotImplementedError


def plan_f10(result) -> Plan:
    raise NotImplementedError


def f3(result, out: Path) -> Path:
    raise NotImplementedError


def f4(result, out: Path) -> Path:
    raise NotImplementedError


def f5(result, out: Path) -> Path:
    raise NotImplementedError


def f6(result, out: Path) -> Path:
    raise NotImplementedError


def f7(result, out: Path) -> Path:
    raise NotImplementedError


def f8(result, out: Path) -> Path:
    raise NotImplementedError


def f9(result, out: Path) -> Path:
    raise NotImplementedError


def f10(result, out: Path) -> Path:
    raise NotImplementedError


def f11(result, out: Path) -> Path:
    raise NotImplementedError
