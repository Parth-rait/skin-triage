"""Print style and rendering for figures (plan 7.1). STUB: implemented after the red run."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

SINGLE_IN = 3.5
DOUBLE_IN = 7.2


@dataclass
class Plan:
    title: str
    example: bool
    width: float
    height: float
    panels: tuple[str, ...]
    rows: list[dict] = field(default_factory=list)
    bars: list[tuple[str, float, str]] = field(default_factory=list)
    notes: tuple[str, ...] = ()


def promised_label() -> str:
    raise NotImplementedError


def model_colour(name: str) -> str:
    raise NotImplementedError


def render(plan: Plan, draw: Callable, out: Path) -> Path:
    raise NotImplementedError
