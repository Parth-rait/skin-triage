"""Print style and rendering for figures (plan 7.1).

The 5% promise line and its label come from configs/study.yaml, never from a literal.
Matplotlib runs on the non-interactive Agg backend.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

from triage.config import load_study  # noqa: E402

SINGLE_IN = 3.5
DOUBLE_IN = 7.2
DPI = 300

COLOURS = {
    "text": "#333333",
    "grey": "#8c8c8c",
    "derm": "#84b9f3",
    "clinical": "#1757ac",
    "pos": "#ec4647",
    "neg": "#257de0",
}
MODEL_COLOURS = {
    "DINOv2": "#257de0",
    "PanDerm": "#f47230",
    "EfficientNet-B3": "#00b894",
}


@dataclass
class Plan:
    """What a figure draws. Built by the plan_fN functions, so tests can check it without drawing."""

    title: str
    example: bool
    width: float
    height: float
    panels: tuple[str, ...]
    rows: list[dict] = field(default_factory=list)
    bars: list[tuple[str, float, str]] = field(default_factory=list)
    notes: tuple[str, ...] = ()


def promised_label() -> str:
    return f"promised {load_study().beta * 100:g}%"


def model_colour(name: str) -> str:
    return MODEL_COLOURS.get(name, COLOURS["grey"])


def apply_style() -> None:
    plt.rcParams.update(
        {
            "font.size": 8,
            "axes.titlesize": 8,
            "axes.labelsize": 8,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "legend.fontsize": 7,
            "text.color": COLOURS["text"],
            "axes.labelcolor": COLOURS["text"],
            "xtick.color": COLOURS["text"],
            "ytick.color": COLOURS["text"],
            "axes.spines.top": False,
            "axes.spines.right": False,
            "pdf.fonttype": 42,
            "savefig.dpi": DPI,
        }
    )


def promised_line(ax, *, vertical: bool = False) -> None:
    """The dashed grey promise line at beta, always labelled 'promised 5%' at beta = 5%."""
    beta = load_study().beta
    box = {"facecolor": "white", "edgecolor": "none", "pad": 0.5}
    if vertical:
        ax.axvline(beta, ls="--", lw=0.9, color=COLOURS["grey"])
        ax.text(beta, 0.98, promised_label(), transform=ax.get_xaxis_transform(), ha="left", va="top",
                fontsize=7, bbox=box)
    else:
        ax.axhline(beta, ls="--", lw=0.9, color=COLOURS["grey"])
        ax.text(0.99, beta, promised_label(), transform=ax.get_yaxis_transform(), ha="right", va="bottom",
                fontsize=7, bbox=box)


def percent_axis(ax, axis: str = "y") -> None:
    formatter = PercentFormatter(1.0, decimals=0)
    if axis == "y":
        ax.yaxis.set_major_formatter(formatter)
    else:
        ax.xaxis.set_major_formatter(formatter)


def render(plan: Plan, draw: Callable, out: Path) -> Path:
    """Draw the plan and save `<out>.pdf` and `<out>.png`. Returns the PDF path.

    An example plan is stamped 'EXAMPLE' on the figure and in the PDF and PNG Title metadata.
    A real plan is never stamped.
    """
    apply_style()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf = out.parent / (out.name + ".pdf")
    png = out.parent / (out.name + ".png")
    meta = {"Title": f"EXAMPLE - {plan.title}" if plan.example else plan.title}
    fig = plt.figure(figsize=(plan.width, plan.height))
    try:
        draw(plan, fig)
        fig.suptitle(plan.title, fontsize=8, x=0.02, ha="left")
        if plan.example:
            fig.text(0.98, 0.99, "EXAMPLE", ha="right", va="top", fontsize=9, fontweight="bold")
        fig.tight_layout(rect=(0, 0, 1, 0.93))
        fig.savefig(pdf, metadata=meta)
        fig.savefig(png, dpi=DPI, metadata=meta)
    finally:
        plt.close(fig)
    return pdf
