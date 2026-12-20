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
from matplotlib.ticker import MaxNLocator, PercentFormatter  # noqa: E402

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
    population: str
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
    """The dashed grey promise line at beta. Its label sits outside the data area, so it never covers a bar or point."""
    beta = load_study().beta
    label = promised_label()
    if vertical:
        ax.axvline(beta, ls="--", lw=0.9, color=COLOURS["grey"])
        ax.text(beta, 1.02, label, transform=ax.get_xaxis_transform(), ha="center", va="bottom",
                fontsize=7, clip_on=False)
    else:
        ax.axhline(beta, ls="--", lw=0.9, color=COLOURS["grey"])
        ax.text(1.01, beta, label, transform=ax.get_yaxis_transform(), ha="left", va="center",
                fontsize=7, clip_on=False)


def percent_axis(ax, axis: str = "y") -> None:
    """Percent ticks, at most five, with as many decimals as the ticks need."""
    target = ax.yaxis if axis == "y" else ax.xaxis
    target.set_major_formatter(PercentFormatter(1.0, decimals=None))
    target.set_major_locator(MaxNLocator(nbins=5))


def build(plan: Plan, draw: Callable) -> plt.Figure:
    """Draw the plan on a new figure and add the title and the EXAMPLE stamp. The caller closes it."""
    apply_style()
    fig = plt.figure(figsize=(plan.width, plan.height))
    draw(plan, fig)
    fig.suptitle(plan.title, fontsize=8, x=0.02, ha="left")
    if plan.example:
        fig.text(0.98, 0.99, "EXAMPLE", ha="right", va="top", fontsize=9, fontweight="bold")
    fig.text(0.02, 0.01, plan.population, ha="left", va="bottom", fontsize=6)
    fig.tight_layout(rect=(0, 0.05, 1, 0.93))
    return fig


def save(fig: plt.Figure, plan: Plan, out: Path) -> Path:
    """Save `<out>.pdf` and `<out>.png`. The PDF and PNG Title metadata say EXAMPLE for an example plan."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf = out.parent / (out.name + ".pdf")
    png = out.parent / (out.name + ".png")
    meta = {
        "Title": f"EXAMPLE - {plan.title}" if plan.example else plan.title,
        "Subject": plan.population,
    }
    fig.savefig(pdf, metadata=meta)
    fig.savefig(png, dpi=DPI, metadata=meta)
    return pdf


def render(plan: Plan, draw: Callable, out: Path) -> Path:
    """Build, save and close. Returns the PDF path."""
    fig = build(plan, draw)
    try:
        return save(fig, plan, out)
    finally:
        plt.close(fig)
