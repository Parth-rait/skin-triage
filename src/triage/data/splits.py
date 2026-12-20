"""Source and target splits, and the leakage check (plan Task 9). STUB: red-phase signatures only."""

from __future__ import annotations

import pandas as pd


class LeakageError(ValueError):
    """A lesion, patient or duplicate cluster in two splits, a cross-dataset duplicate, or DDI outside test."""


def assign_groups(df: pd.DataFrame) -> pd.DataFrame:
    raise NotImplementedError("Task 9: assign_groups not implemented yet")


def make_source_split(df: pd.DataFrame, seed: int) -> pd.Series:
    raise NotImplementedError("Task 9: make_source_split not implemented yet")


def make_target_split(df: pd.DataFrame, draw: int) -> pd.Series:
    raise NotImplementedError("Task 9: make_target_split not implemented yet")


def assert_no_leakage(splits: pd.DataFrame) -> None:
    raise NotImplementedError("Task 9: assert_no_leakage not implemented yet")


def canonical_csv(df: pd.DataFrame) -> bytes:
    raise NotImplementedError("Task 9: canonical_csv not implemented yet")
