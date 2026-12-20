"""Shared fixture for tests/figures: a real input is the EXAMPLE data with one plotted value changed.

Labels alone never make a real result (the guard in plots._common ignores them), so the helper changes a
plotted number, keeping every interval bracketing and the F6 parts summing to the excess.
"""
from __future__ import annotations

import copy

import pandas as pd
import pytest

from triage.figures import plots


def _frame_copy(example: pd.DataFrame, column: str, value, row: int = 0) -> pd.DataFrame:
    frame = example.copy()
    frame.attrs = {**example.attrs, "example": False}
    frame.loc[frame.index[row], column] = value
    return frame


def _dict_copy(example: dict) -> dict:
    out = copy.deepcopy(example)
    out["example"] = False
    return out


def make_real(name: str):
    """A real input for figure `name`, built from the EXAMPLE object with one plotted value changed."""
    if name == "f3":
        out = _dict_copy(plots.EXAMPLE_F3)
        out["rows"][0]["miss_rate"] = 0.21  # interval 0.17 to 0.24 still brackets it
        return out
    if name == "f6":
        out = _dict_copy(plots.EXAMPLE_F6)
        out["mix"] = 0.013  # parts still sum to the excess: -0.004 + 0.013 + 0.021 = 0.030
        out["excess"] = 0.030
        return out
    if name == "f7":
        out = _dict_copy(plots.EXAMPLE_F7)
        out["rows"][0]["miss_rate"] = 0.085  # interval 0.06 to 0.10 still brackets it
        return out
    frame_changes = {
        "f4": ("miss_rate", 0.035),  # a step of 1/200
        "f5": ("derm_mr", 0.05),  # interval 0.02 to 0.07
        "f8": ("diff", 0.012),  # interval -0.010 to 0.030
        "f9": ("miss_rate", 0.11),  # interval 0.09 to 0.15
        "f10": ("miss_rate", 0.06),  # interval 0.03 to 0.08
        "f11": ("observed", 0.13),  # interval 0.08 to 0.16
    }
    column, value = frame_changes[name]
    return _frame_copy(getattr(plots, f"EXAMPLE_{name.upper()}"), column, value)


@pytest.fixture
def real_copy():
    return make_real
