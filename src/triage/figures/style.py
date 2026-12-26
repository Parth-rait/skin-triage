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
from matplotlib.text import Text  # noqa: E402
from matplotlib.ticker import MaxNLocator, PercentFormatter  # noqa: E402

from triage.config import load_study  # noqa: E402
from triage.figures import guard  # noqa: E402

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
    edges: list[float] = field(default_factory=list)  # F4 histogram bin edges
    points: list[dict] = field(default_factory=list)  # F13 embedding points (x, y, camera)
    columns: dict = field(default_factory=dict)  # F1: one list of flow items per dataset
    summary: dict = field(default_factory=dict)  # F2: plain-text facts per dataset
    arrows: list = field(default_factory=list)  # F1: (kind, from id, to id); kind is main or side
    study: dict = field(default_factory=dict)  # F1: images used for the study, per dataset
    markers: bool = True  # F3: points are drawn only when there are 15 or fewer (display ruling 1)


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


TITLE_FONT = 8
FOOTER_FONT = 6
MAX_TITLE_LINES = 3
MAX_FOOTER_LINES = 2
STAMP_RESERVE_IN = 0.9  # width kept clear for the EXAMPLE stamp in the title's top line
TITLE_GAP_IN = 0.05  # empty band kept between the title and the plot (V4)


def _wrap(fig: plt.Figure, text: str, fontsize: float, max_px: float, max_lines: int, what: str) -> str:
    """Greedy word wrap that measures each candidate line with the real renderer. Raises if too many lines."""
    renderer = fig.canvas.get_renderer()
    probe = fig.text(0, 0, "", fontsize=fontsize)
    lines: list[str] = []
    current = ""
    try:
        for word in text.split():
            candidate = word if not current else f"{current} {word}"
            probe.set_text(candidate)
            if probe.get_window_extent(renderer).width <= max_px:
                current = candidate
                continue
            if not current:
                raise ValueError(f"{what}: a single word is wider than the figure")
            lines.append(current)
            current = word
        if current:
            lines.append(current)
    finally:
        probe.remove()
    if len(lines) > max_lines:
        raise ValueError(f"{what} needs {len(lines)} lines at this width; the limit is {max_lines}")
    return "\n".join(lines)


def build(plan: Plan, draw: Callable) -> plt.Figure:
    """Draw the plan on a new figure, with the wrapped title, the EXAMPLE stamp and the wrapped footer.

    Raises if the title needs more than MAX_TITLE_LINES lines or the population more than MAX_FOOTER_LINES.
    The caller closes the figure.
    """
    apply_style()
    fig = plt.figure(figsize=(plan.width, plan.height))
    draw(plan, fig)
    px_per_in = fig.dpi
    title_max = fig.bbox.width * 0.96 - (STAMP_RESERVE_IN * px_per_in if plan.example else 0)
    title = _wrap(fig, plan.title, TITLE_FONT, title_max, MAX_TITLE_LINES, "title")
    footer = _wrap(fig, plan.population, FOOTER_FONT, fig.bbox.width * 0.96, MAX_FOOTER_LINES, "population")
    title_lines = title.count("\n") + 1
    footer_lines = footer.count("\n") + 1
    fig.suptitle(title, fontsize=TITLE_FONT, x=0.02, y=0.995, ha="left", va="top")
    if plan.example:
        fig.text(0.98, 0.99, "EXAMPLE", ha="right", va="top", fontsize=9, fontweight="bold")
    fig.text(0.02, 0.01, footer, ha="left", va="bottom", fontsize=FOOTER_FONT)
    height_in = fig.get_size_inches()[1]  # a draw function may have grown the figure for wrapped labels (F1)
    top_in = title_lines * TITLE_FONT * 1.25 / 72 + TITLE_GAP_IN
    bottom_in = footer_lines * FOOTER_FONT * 1.25 / 72 + 0.08
    _fit_inside(fig, (0, bottom_in / height_in, 1, 1 - top_in / height_in))
    return fig


OVERFLOW_TOL_PX = 0.5  # the edge tolerance the bounding-box tests use


def _overflow(fig: plt.Figure) -> tuple[float, float, float, float]:
    """Largest distance (px) by which visible text lies past the left, right, bottom and top edges."""
    width, height = fig.bbox.width, fig.bbox.height
    renderer = fig.canvas.get_renderer()
    left = right = bottom = top = 0.0
    for t in fig.findobj(Text):
        if t.get_visible() and t.get_text().strip():
            box = t.get_window_extent(renderer)
            left = max(left, -box.x0)
            right = max(right, box.x1 - width)
            bottom = max(bottom, -box.y0)
            top = max(top, box.y1 - height)
    return left, right, bottom, top


def _fit_inside(fig: plt.Figure, rect: tuple[float, float, float, float]) -> None:
    """Lay out the axes, then shrink the layout box until every text box lies inside the figure.

    tight_layout can leave an edge tick label a few pixels outside the figure, so this measures and corrects.
    After the last correction it measures again and raises if text still lies outside (F1).
    """
    width = fig.bbox.width
    left, bottom, right, top = rect
    for _ in range(6):
        fig.tight_layout(rect=(left, bottom, right, top), w_pad=2.5)  # w_pad: room between side-by-side panels
        fig.canvas.draw()
        over_left, over_right, over_bottom, over_top = _overflow(fig)
        if max(over_left, over_right, over_bottom, over_top) <= 0:
            return
        left += (over_left + 1) / width
        right -= (over_right + 1) / width
    fig.tight_layout(rect=(left, bottom, right, top), w_pad=2.5)
    fig.canvas.draw()
    over = _overflow(fig)
    if max(over) > OVERFLOW_TOL_PX:
        raise ValueError(
            "text still lies outside the figure after layout "
            f"(overflow in px: left, right, bottom, top = {tuple(round(v, 1) for v in over)}); shorten or wrap it"
        )


ROW_LABEL_FRAC = 0.22  # a row label may take this share of the figure width before it wraps (F1)
AXIS_LABEL_FRAC = 0.45  # an axis label may take this share (it sits under the wider left panel)
MAX_LABEL_LINES = 6


def fit_label(fig: plt.Figure, text: str, fontsize: float, what: str, max_frac: float) -> str:
    """The text unchanged if it fits in max_frac of the figure width; otherwise word-wrapped to that width.

    Raises if a word is wider than that, or if the wrapped label needs more than MAX_LABEL_LINES lines.
    """
    wrapped = _wrap(fig, text, fontsize, fig.bbox.width * max_frac, MAX_LABEL_LINES, what)
    return text if "\n" not in wrapped else wrapped


def _refuse_forbidden_output(plan: Plan, out: Path) -> None:
    """A plan that carries image tiles (F12) is written outside the repository unless it is the built-in EXAMPLE_F12."""
    if getattr(plan, "carries_tiles", False) and not getattr(plan, "builtin_example", False):
        guard.output_allowed(out)


def save(fig: plt.Figure, plan: Plan, out: Path) -> Path:
    """Save `<out>.pdf` and `<out>.png`. The PDF and PNG Title metadata say EXAMPLE for an example plan.

    A plan that carries image tiles (F12) is written outside the repository unless it is the built-in EXAMPLE_F12
    content (re-review of cd87abd, ruling 1). This is the lowest point where files are written, so every route is covered.
    """
    _refuse_forbidden_output(plan, out)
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
    """Build, save and close. Returns the PDF path. A forbidden output is refused before anything is drawn, and again in
    save, where the files are written."""
    _refuse_forbidden_output(plan, out)
    fig = build(plan, draw)
    try:
        return save(fig, plan, out)
    finally:
        plt.close(fig)
