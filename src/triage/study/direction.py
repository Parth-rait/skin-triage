"""H2 direction check (plan Task 15, part A). Reads ISIC `train` out-of-fold rows and PAD-UFES-20 cancer COUNTS only.

The mix term is  Σ (target share − source share) × miss rate, the part of `decompose` that is about the mix. The true
term averages the source and target miss rates. The target miss rates cannot be seen before registration, so the
direction check uses the SOURCE rates for both ends (`mr_t = mr_s`). That is a stated approximation, not an estimate:
with it, the sign of the mix term is the sign of Σ (Δshare × source miss rate). The appearance term is zero by
construction. The expected sign is therefore right only if no type-specific appearance effect is present.

Uncertainty: a cluster bootstrap over ISIC `train` groups, refitting the threshold each round (triage.stats.inference
.bootstrap), and a multinomial redraw of the PAD-UFES-20 cancer counts in each round. Nothing here is a p-value.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from triage.guarantee.threshold import fit_threshold
from triage.stats.decompose import decompose
from triage.stats.inference import bootstrap

TYPES = ("MEL", "BCC", "SCC")
N_MIN = 45
N_BOOT = 2000


def mix_term(mix_s: dict, mix_t: dict, mr_s: dict) -> float:
    """Σ (mix_t − mix_s) × mr_s, through `decompose` with the source rates at both ends (see the module docstring)."""
    return float(decompose(mix_s, mix_t, mr_s, mr_s)["mix"])


def sign_label(low: float, high: float) -> str:
    """'positive' if the whole interval is above 0, 'negative' if below 0, otherwise 'unclear'."""
    if low is None or high is None or math.isnan(low) or math.isnan(high):
        raise ValueError("the interval has a missing end")
    if low > high:
        raise ValueError(f"the interval is inverted: low {low} > high {high}")
    if low > 0:
        return "positive"
    if high < 0:
        return "negative"
    return "unclear"


def interval_from_draws(valid) -> tuple[float, float]:
    """The 95% interval of the defined bootstrap draws: the 2.5th and 97.5th percentiles (linear)."""
    arr = np.asarray(valid, dtype=float)
    if arr.size == 0 or not np.isfinite(arr).all():
        raise ValueError("interval needs at least one finite draw")
    low, high = np.percentile(arr, [2.5, 97.5])
    return float(low), float(high)


def _cancers(rows: pd.DataFrame) -> pd.DataFrame:
    return rows[(rows["y"].astype(int) == 1) & rows["confirmed"].astype(bool)]


def miss_rates(cancers: pd.DataFrame, lam: float) -> dict:
    """Per type: the share of confirmed cancers scored below lam (a miss)."""
    out = {}
    for t in TYPES:
        part = cancers[cancers["subtype"] == t]
        if part.empty:
            raise ValueError(f"no confirmed {t} cancers; the miss rate for that type is undefined")
        out[t] = float(np.mean(part["score"].to_numpy(dtype=float) < lam))
    return out


def _shares(cancers: pd.DataFrame) -> dict:
    counts = cancers["subtype"].value_counts()
    total = float(sum(int(counts.get(t, 0)) for t in TYPES))
    return {t: float(counts.get(t, 0)) / total for t in TYPES}


def direction_for_model(rows: pd.DataFrame, pad_counts: dict, n_boot: int = N_BOOT, seed: int = 0) -> dict:
    """Direction of the mix term for one model. `rows`: one row per group, ISIC train out-of-fold scores with columns
    score, y, confirmed, subtype, group. `pad_counts`: confirmed PAD-UFES-20 cancers per type (counts)."""
    if set(pad_counts) != set(TYPES):
        raise ValueError(f"pad_counts must name exactly {TYPES}, got {sorted(pad_counts)}")
    cancers = _cancers(rows)
    if cancers.empty:
        raise ValueError("no confirmed cancers in the rows")
    lam = float(fit_threshold(cancers["score"].to_numpy(dtype=float)))
    if not math.isfinite(lam):
        raise ValueError(f"fewer than {N_MIN} confirmed cancers: the threshold is refer-everyone (no direction)")
    mr_s = miss_rates(cancers, lam)
    mix_s = _shares(cancers)
    counts = np.array([float(pad_counts[t]) for t in TYPES])
    if np.any(counts < 0) or counts.sum() <= 0:
        raise ValueError("pad_counts must be non-negative with a positive total")
    p_pad = counts / counts.sum()
    n_pad = int(round(counts.sum()))
    mix_t = {t: float(p_pad[i]) for i, t in enumerate(TYPES)}
    point = mix_term(mix_s, mix_t, mr_s)

    rng = np.random.default_rng(seed + 1)

    def stat(lam_b: float, tgt: pd.DataFrame) -> float:
        c = _cancers(tgt)
        try:
            mr_b = miss_rates(c, lam_b)
        except ValueError:
            return float("nan")
        draw = rng.multinomial(n_pad, p_pad) / n_pad
        return mix_term(_shares(c), {t: float(draw[i]) for i, t in enumerate(TYPES)}, mr_b)

    cancers = cancers.reset_index(drop=True)
    draws = bootstrap(cancers, cancers, stat, cluster="group", n_boot=n_boot, seed=seed)
    valid = draws[np.isfinite(draws)]
    if valid.size < 0.9 * n_boot:
        raise ValueError(f"only {valid.size} of {n_boot} bootstrap rounds were defined")
    low, high = interval_from_draws(valid)
    return {
        "lam": lam, "n_cancers": int(len(cancers)),
        "n_by_type": {t: int((cancers["subtype"] == t).sum()) for t in TYPES},
        "mix_source": mix_s, "mix_target": mix_t, "mr_source": mr_s,
        "mix_point": point, "mix_low": low, "mix_high": high,
        "sign": sign_label(low, high), "n_boot": int(n_boot), "n_valid": int(valid.size), "seed": int(seed),
    }
