"""H3 size and power on an INVENTED grid (plan Task 18; review-15 F8). No real score is read.

Three models, index 0 = PanDerm, 1 = DINOv2, 2 = EfficientNet-B3. Calibration: 440 cancers per model, score N(0, 1)
for each model, with a shared lesion factor of correlation rho between models. Target: 3,287 cancers per model with
mean mu_m = -(s0 + d_m) (PanDerm d_0 = 0): a larger d_m means that model misses more. The true miss rate of model m at
threshold lambda is P(score < lambda) = Phi(lambda - mu_m).

Test (plan Task 18): each model at its OWN threshold, refit in every bootstrap round. Statistics D_DINO = MR_DINO -
MR_PanDerm and D_EFF = MR_EFF - MR_PanDerm; one-sided p for each is stats.inference.one_sided_p (share of draws <= 0,
(1 + count) / (n + 1)). H3 p = max of the two. H3 is supported only if p_H3 is at most alpha.

The paired bootstrap uses one calibration index and one target index per round, shared by all three models.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from triage.guarantee.threshold import tolerated_misses
from triage.stats.inference import one_sided_p

MODELS = ("PanDerm", "DINOv2", "EffNet")
N_CAL = 440
N_TGT = 3287
BETA = 0.05
DELTA = 0.10
ROUNDS_SIM = 1000        # simulation rounds; the registered test uses 10,000 (review-15 F9); see the report
ALPHAS = (0.05, 0.05 / 3)
SEED = 20261223


def _rows(x, name: str, expected: int | None = None) -> np.ndarray:
    lengths = {len(row) for row in x}
    if len(x) != 3:
        raise ValueError(f"{name} must hold exactly the three models, got {len(x)}")
    if len(lengths) != 1:
        raise ValueError(f"{name}: models must be scored on the same lesions; row lengths are {sorted(lengths)}")
    if expected is not None and lengths != {expected}:
        raise ValueError(f"{name}: expected {expected} lesions per model")
    arr = np.asarray(x, dtype=float)
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must be finite")
    return arr


def paired_bootstrap(cal, tgt, rounds: int, seed: int):
    """Returns (lambda[rounds, 3], miss[rounds, 3]): each model's refit threshold and its target miss rate per round."""
    cal = _rows(cal, "calibration", N_CAL)
    tgt = _rows(tgt, "target", N_TGT)
    rounds = int(rounds)
    if rounds < 1:
        raise ValueError("rounds must be at least 1")
    r = tolerated_misses(cal.shape[1], beta=BETA, delta=DELTA)
    if r < 0:
        raise ValueError("calibration too small")
    rng = np.random.default_rng(seed)
    cal_idx = rng.integers(0, cal.shape[1], size=(rounds, cal.shape[1]))
    tgt_idx = rng.integers(0, tgt.shape[1], size=(rounds, tgt.shape[1]))
    lam = np.empty((rounds, 3))
    miss = np.empty((rounds, 3))
    for m in range(3):
        lam[:, m] = np.sort(cal[m][cal_idx], axis=1)[:, r]
        miss[:, m] = np.mean(tgt[m][tgt_idx] < lam[:, m][:, None], axis=1)
    return lam, miss


def h3_differences(miss) -> np.ndarray:
    """Columns: MR_DINO - MR_PanDerm and MR_EFF - MR_PanDerm, per round (positive = PanDerm misses less)."""
    miss = np.asarray(miss, dtype=float)
    return np.column_stack([miss[:, 1] - miss[:, 0], miss[:, 2] - miss[:, 0]])


def true_miss_rate(lam: float, mu: float) -> float:
    """P(score < lambda) for a normal score with mean mu and SD 1."""
    return float(norm.cdf(lam - mu))


def one_run(mu_target, rho: float, rounds: int, rng: np.random.Generator) -> dict:
    """One simulated study: p-values, and the true miss-rate differences at the realised full-calibration thresholds."""
    mu = np.asarray(mu_target, dtype=float)
    if mu.shape != (3,):
        raise ValueError("mu_target must give one mean per model")
    rho = float(rho)
    if not 0.0 <= rho < 1.0:
        raise ValueError(f"rho must lie in [0, 1), got {rho}")
    u_c = rng.normal(size=N_CAL)
    cal = np.sqrt(rho) * u_c[None, :] + np.sqrt(1 - rho) * rng.normal(size=(3, N_CAL))
    u_t = rng.normal(size=N_TGT)
    tgt = mu[:, None] + np.sqrt(rho) * u_t[None, :] + np.sqrt(1 - rho) * rng.normal(size=(3, N_TGT))
    seed_b = int(rng.integers(0, 2**31 - 1))
    lam_b, miss = paired_bootstrap(cal, tgt, rounds, seed_b)
    diffs = h3_differences(miss)
    lam_full = np.array([np.sort(cal[m])[tolerated_misses(N_CAL, beta=BETA, delta=DELTA)] for m in range(3)])
    true_mr = np.array([true_miss_rate(lam_full[m], mu[m]) for m in range(3)])
    p_d = one_sided_p(diffs[:, 0])
    p_e = one_sided_p(diffs[:, 1])
    return {"p_dino": p_d, "p_effnet": p_e, "p_h3": max(p_d, p_e),
            "truth_diff_dino": float(true_mr[1] - true_mr[0]), "truth_diff_effnet": float(true_mr[2] - true_mr[0])}


def one_run_p(mu_target, rho: float, runs_seed: int, rounds: int, run_index: int):
    """(p_dino, p_effnet, p_h3) for one simulated study, with its own stream (runs_seed, run_index)."""
    out = one_run(mu_target, rho, rounds, np.random.default_rng([runs_seed, run_index]))
    return out["p_dino"], out["p_effnet"], out["p_h3"]


SCENARIOS = (
    ("null: all three equal", 0.0, 0.0),
    ("partial null: PanDerm equal to DINOv2, EffNet 0.6 worse", 0.0, 0.6),
    ("partial null: PanDerm equal to EffNet, DINOv2 0.6 worse", 0.6, 0.0),
    ("alternative: PanDerm better than both by d (0.1 to 0.6)", None, None),
)
ALT_D = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6)


def h3_grid(runs: int, seed: int, rounds: int = ROUNDS_SIM, scenarios=SCENARIOS, rhos=(0.5, 0.8),
            s0s=(0.2, 0.5), alt_d=ALT_D) -> pd.DataFrame:
    """Power (and size, in the null) of H3 at both alphas. scenarios: (name, d_dino, d_effnet); None = use ALT_D."""
    runs = int(runs)
    if runs < 1:
        raise ValueError("runs must be at least 1")
    rows = []
    for name, d_dino, d_eff in scenarios:
        pairs = [(d_dino, d_eff)] if d_dino is not None else [(d, d) for d in alt_d]
        for dd, de in pairs:
            for rho in rhos:
                for s0 in s0s:
                    mu = np.array([-s0, -(s0 + dd), -(s0 + de)])
                    rng = np.random.default_rng([seed, int(round(dd * 1000)), int(round(de * 1000)),
                                                 int(round(rho * 1000)), int(round(s0 * 1000))])
                    hits = {a: 0 for a in ALPHAS}
                    tdd, tde = 0.0, 0.0
                    for _ in range(runs):
                        out = one_run(mu, rho, rounds, rng)
                        for a in ALPHAS:
                            hits[a] += int(out["p_h3"] <= a)
                        tdd += out["truth_diff_dino"]
                        tde += out["truth_diff_effnet"]
                    for a in ALPHAS:
                        rate = hits[a] / runs
                        rows.append({"scenario": name, "rho": float(rho), "s0": float(s0), "d_dino": float(dd),
                                     "d_effnet": float(de), "alpha": float(a), "power": rate,
                                     "se": float(np.sqrt(max(rate * (1 - rate), 0.0) / runs)),
                                     "truth_diff_dino": tdd / runs, "truth_diff_effnet": tde / runs,
                                     "runs": runs, "rounds": int(rounds), "seed": int(seed), "invented": True})
    return pd.DataFrame(rows)


def smallest_difference_80(grid_rows):
    """Smallest true miss-rate difference (DINOv2 minus PanDerm) with power at least 0.80, interpolated along the
    alternative grid. grid_rows: dicts with d, power and truth_diff sorted by d. Returns (d, truth_diff) or (None, None)."""
    rows = sorted(grid_rows, key=lambda row: row["d"])
    for i, row in enumerate(rows):
        if row["power"] >= 0.80:
            if i == 0:
                return float(row["d"]), float(row["truth_diff"])
            prev = rows[i - 1]
            frac = (0.80 - prev["power"]) / (row["power"] - prev["power"])
            d_star = prev["d"] + frac * (row["d"] - prev["d"])
            diff_star = prev["truth_diff"] + frac * (row["truth_diff"] - prev["truth_diff"])
            return float(d_star), float(diff_star)
    return None, None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=3000)
    p.add_argument("--rounds", type=int, default=ROUNDS_SIM)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--scenario", choices=("null", "partial_dino", "partial_effnet", "alt"), required=True)
    p.add_argument("--rhos", default="0.5,0.8")
    p.add_argument("--s0s", default="0.2,0.5")
    p.add_argument("--alt-d", default=",".join(str(x) for x in ALT_D))
    p.add_argument("--out-json", required=True)
    args = p.parse_args(argv)
    pick = {"null": SCENARIOS[0:1], "partial_dino": SCENARIOS[1:2], "partial_effnet": SCENARIOS[2:3],
            "alt": SCENARIOS[3:4]}[args.scenario]
    rhos = tuple(float(x) for x in args.rhos.split(","))
    s0s = tuple(float(x) for x in args.s0s.split(","))
    alt_d = tuple(float(x) for x in args.alt_d.split(","))
    df = h3_grid(args.runs, args.seed, rounds=args.rounds, scenarios=pick, rhos=rhos, s0s=s0s, alt_d=alt_d)
    payload = {"basis": "INVENTED normal scores (labelled grid); paired bootstrap with threshold refit per round",
               "runs": args.runs, "rounds": args.rounds, "seed": args.seed, "scenario": args.scenario,
               "rows": df.to_dict(orient="records")}
    Path(args.out_json).write_text(json.dumps(payload, indent=1, sort_keys=True, default=float), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
