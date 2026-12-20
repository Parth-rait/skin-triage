"""Perceptual hashing and duplicate clusters (plan Task 9). STUB: red-phase signatures only."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

HAMMING_THRESHOLD = 4


def phash_bytes(data: bytes) -> int:
    raise NotImplementedError("Task 9: pHash not implemented yet")


def hamming(a: int, b: int) -> int:
    raise NotImplementedError("Task 9: hamming not implemented yet")


def near_pairs(hashes: np.ndarray, threshold: int = HAMMING_THRESHOLD) -> np.ndarray:
    raise NotImplementedError("Task 9: near_pairs not implemented yet")


def distance_histogram(a: np.ndarray, b: np.ndarray | None = None) -> np.ndarray:
    raise NotImplementedError("Task 9: distance_histogram not implemented yet")


def components(n: int, pairs: np.ndarray) -> np.ndarray:
    raise NotImplementedError("Task 9: components not implemented yet")


def find_duplicates(df: pd.DataFrame, threshold: int = HAMMING_THRESHOLD) -> pd.DataFrame:
    raise NotImplementedError("Task 9: find_duplicates not implemented yet")


def hash_tars(specs: list[dict[str, Any]], workers: int) -> pd.DataFrame:
    raise NotImplementedError("Task 9: hash_tars not implemented yet")
