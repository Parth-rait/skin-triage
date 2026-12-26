"""H2 Part B: the three candidate statistics A, B and C (decision 2026-12-23-20, OPEN), simulated under their own names.

INVENTED source curves only (labelled below). No MILK10k or PAD-UFES-20 score is read. Nothing here chooses an option.

Symbols (all per cancer type t in MEL, BCC, SCC):
  pi_t   target share of the PAD-UFES-20 target units of type t (the unit is a supervisor choice; see direction_units)
  s_t    source share: the registered ISIC calibration shares (251, 152, 37 of 440 confirmed cancers)
  b_t    source miss rate of type t at the REPAIRED threshold lambda*, estimated on ISIC test (251, 153, 37 cancers)
  r_t    target miss rate of type t at lambda*, estimated on the target units
  beta   0.05

lambda* = fit_reweighted(source calibration scores, target mix pi): the repaired threshold, the same for A, B and C.

  A  T_A = sum_t 1/2 (pi_t - s_t) r_t  +  sum_t 1/2 (pi_t + s_t) b_t  -  beta      (= mix + source slack, plan 3.5)
  B  T_B = sum_t pi_t r_t - beta                                               (= MR(target) - 5%)
  C  T_C = sum_t pi_t b_t - beta                                               (= reweighted source - 5%; no target outcome)

Test (plan Task 17 Part B form, margin 1 point = 0.01): one-sided passes when (T - 0.01) / SE <= -z_(1 - alpha);
TOST passes when, in addition, (T + 0.01) / SE >= z_(1 - alpha). SE is the plug-in delta-method SE of the statistic.

Simulation (Wald form of the test). Each run draws the source calibration (invented Beta curves, registered counts),
fits lambda* once, and then, for each scenario, sets the TRUE source rates b_t = F_t(lambda*) + o, where the common
shift o makes T_C exactly the requested excess g; applies the appearance shift a_t to the target; and draws the
binomial estimates. The registered test is a bootstrap with threshold refit (Task 17); this module approximates it
with the Wald form and reports that approximation as a limit.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta as beta_dist
from scipy.stats import norm

from triage.guarantee.reweight import fit_reweighted

TYPES = ("MEL", "BCC", "SCC")
OPTIONS = ("A", "B", "C")
RULES = ("one_sided", "tost")
BETA = 0.05
DELTA = 0.10
MARGIN = 0.01
ALPHAS = (0.05, 0.05 / 3)
MIN_B_PLUS_ONE_EXCESS = -3.0  # points: the lowest source excess used for the B = +1 rows
CAL_COUNTS = {"MEL": 251, "BCC": 152, "SCC": 37}        # registered calibration cancers (counts.md; 440)
SRC_TEST_COUNTS = {"MEL": 251, "BCC": 153, "SCC": 37}   # ISIC test confirmed cancers, one per group (441)
SOURCE_SHAPES = {"MEL": (2.0, 2.0), "BCC": (4.0, 1.0), "SCC": (2.0, 2.0)}  # INVENTED curves, labelled
SEED = 20261223
RUNS = 10000
G_POINTS = (-2.0, -1.0, 0.0, 0.5, 1.0, 2.0)
APPEARANCES = (("none", 0), ("mel", 2), ("mel", 5), ("mel", 10), ("mel", 15),
               ("shared", 2), ("shared", 5), ("shared", 10), ("shared", 15))
APPEARANCE_KINDS = ("none", "mel", "shared")


def _check_types(mapping: dict, name: str) -> None:
    if set(mapping) != set(TYPES):
        raise ValueError(f"{name} must name exactly {TYPES}, got {sorted(mapping)}; a missing type is never zero")


def _check_shares(mapping: dict, name: str) -> None:
    _check_types(mapping, name)
    values = np.array([float(mapping[t]) for t in TYPES])
    if np.any(~np.isfinite(values)) or np.any(values < 0) or abs(values.sum() - 1.0) > 1e-9:
        raise ValueError(f"{name} must be finite, non-negative and sum to 1, got {values.sum()!r}")


def option_weights(option: str, pi: dict, s: dict) -> tuple[dict, dict]:
    """Coefficients (w on r_t, v on b_t) so that T = sum_t w_t r_t + v_t b_t - beta."""
    _check_shares(pi, "pi")
    _check_shares(s, "s")
    if option == "A":
        w = {t: 0.5 * (pi[t] - s[t]) for t in TYPES}
        v = {t: 0.5 * (pi[t] + s[t]) for t in TYPES}
    elif option == "B":
        w = {t: float(pi[t]) for t in TYPES}
        v = {t: 0.0 for t in TYPES}
    elif option == "C":
        w = {t: 0.0 for t in TYPES}
        v = {t: float(pi[t]) for t in TYPES}
    else:
        raise ValueError(f"option must be one of {OPTIONS}, got {option!r}")
    return w, v


def option_statistic(option: str, pi: dict, s: dict, b: dict, r: dict, beta: float = BETA) -> float:
    """The statistic T_option at source rates b and target rates r (true values, or estimates)."""
    w, v = option_weights(option, pi, s)
    _check_types(b, "b")
    _check_types(r, "r")
    return float(sum(w[t] * r[t] + v[t] * b[t] for t in TYPES) - beta)


def option_variance(option: str, pi: dict, s: dict, b: dict, r: dict, n_src: dict, n_tgt: dict) -> float:
    """Plug-in delta-method variance of T_option: target binomials with n_tgt, source binomials with n_src."""
    w, v = option_weights(option, pi, s)
    total = 0.0
    for t in TYPES:
        total += w[t] ** 2 * r[t] * (1.0 - r[t]) / n_tgt[t] if w[t] != 0.0 else 0.0
        total += v[t] ** 2 * b[t] * (1.0 - b[t]) / n_src[t] if v[t] != 0.0 else 0.0
    return float(total)


def pass_rule(stat: float, se: float, alpha: float, rule: str, margin: float = MARGIN) -> bool:
    """One-sided (T - margin) / se <= -z, or TOST (also (T + margin) / se >= z). z = z_(1 - alpha)."""
    if rule not in RULES:
        raise ValueError(f"rule must be one of {RULES}, got {rule!r}")
    z = float(norm.ppf(1.0 - alpha))
    se = max(float(se), 1e-12)
    below = (stat - margin) / se <= -z
    if rule == "one_sided":
        return bool(below)
    above = (stat + margin) / se >= z
    return bool(below and above)


def appearance_rates(b: dict, kind: str, x_points: float) -> dict:
    """Target rates r = b + a. kind 'none' (no shift), 'mel' (melanoma only) or 'shared' (every type), x in points."""
    _check_types(b, "b")
    if kind not in APPEARANCE_KINDS:
        raise ValueError(f"appearance kind must be one of {APPEARANCE_KINDS}, got {kind!r}")
    a = float(x_points) / 100.0
    if kind == "none" and a != 0.0:
        raise ValueError("appearance kind 'none' takes no shift")
    shifts = {t: (a if kind == "shared" or (kind == "mel" and t == "MEL") else 0.0) for t in TYPES}
    r = {t: float(b[t]) + shifts[t] for t in TYPES}
    if any(not 0.0 <= r[t] <= 1.0 for t in TYPES):
        raise ValueError("appearance pushes a target miss rate outside [0, 1]")
    return r


def appearance_mix_shift(pi: dict, kind: str, x_points: float) -> float:
    """sum_t pi_t a_t: how far the appearance shift moves MR(target) (as a fraction)."""
    _check_shares(pi, "pi")
    a = float(x_points) / 100.0
    if kind == "none":
        return 0.0
    if kind == "shared":
        return a
    if kind == "mel":
        return float(pi["MEL"]) * a
    raise ValueError(f"appearance kind must be one of {APPEARANCE_KINDS}, got {kind!r}")


def shifted_world(base: dict, pi: dict, g_points: float, beta: float = BETA) -> tuple[dict, bool]:
    """True source rates b_t = base_t + o, one common shift o chosen so that T_C = g exactly (g in points).

    o = g + beta - sum_t pi_t base_t. A rate outside [0, 1] is clipped and the flag says so; then T_C is not exactly g,
    and the simulation reports the realised truth and the clipped share. Under the registered repaired thresholds the
    clipping is rare, and the grid stops at a source excess of -3 points (see simulate_repair)."""
    _check_types(base, "base")
    _check_shares(pi, "pi")
    o = float(g_points) / 100.0 + beta - sum(pi[t] * float(base[t]) for t in TYPES)
    raw = {t: float(base[t]) + o for t in TYPES}
    clipped = any(raw[t] < 0.0 or raw[t] > 1.0 for t in TYPES)
    return {t: min(1.0, max(0.0, raw[t])) for t in TYPES}, bool(clipped)


def g_for_B_excess(target_points: float, pi: dict, kind: str, x_points: float) -> float:
    """The source excess g (points) at which MR(target) - 5% equals target_points for this appearance."""
    return float(target_points) - 100.0 * appearance_mix_shift(pi, kind, x_points)


def _shares(counts: dict) -> dict:
    _check_types(counts, "counts")
    total = float(sum(counts[t] for t in TYPES))
    if total <= 0:
        raise ValueError("counts must have a positive total")
    return {t: float(counts[t]) / total for t in TYPES}


def simulate_repair(runs: int, seed: int, pi_counts: dict, n_src: dict | None = None,
                    cal_counts: dict | None = None, n_tgt_scale: float = 1.0, g_points=G_POINTS,
                    appearances=APPEARANCES, alphas=ALPHAS) -> pd.DataFrame:
    """Pass rates of A, B and C under one-sided and TOST, at each appearance, for each g on the grid and for the g at
    which MR(target) - 5% = +1 point. Refer-everyone repairs count as not passing (plan Task 17, T17.4)."""
    runs = int(runs)
    if runs < 1:
        raise ValueError("runs must be at least 1")
    n_src = dict(SRC_TEST_COUNTS if n_src is None else n_src)
    cal_counts = dict(CAL_COUNTS if cal_counts is None else cal_counts)
    _check_types(n_src, "n_src")
    _check_types(cal_counts, "cal_counts")
    pi = _shares(pi_counts)
    s = _shares(cal_counts)
    n_tgt = {t: max(1, int(round(float(n_tgt_scale) * pi_counts[t]))) for t in TYPES}
    scenarios = []
    for kind, x in appearances:
        for g in g_points:
            scenarios.append({"kind": kind, "x": float(x), "g_label": "grid", "g": float(g)})
        g_b = g_for_B_excess(1.0, pi, kind, x)
        if g_b >= MIN_B_PLUS_ONE_EXCESS:  # below this the additive world needs negative source rates (see module note)
            scenarios.append({"kind": kind, "x": float(x), "g_label": "B=+1", "g": g_b})
    n_s = len(scenarios)
    passes = {}
    clipped_count = np.zeros(n_s)
    truth_sum = np.zeros((n_s, len(OPTIONS)))
    rng = np.random.default_rng(seed)
    refer_all = 0
    n_valid = 0
    for _ in range(runs):
        cal = {t: rng.beta(*SOURCE_SHAPES[t], size=int(cal_counts[t])) for t in TYPES}
        lam = float(fit_reweighted(cal, pi, beta=BETA, delta=DELTA))
        if not math.isfinite(lam):
            refer_all += 1
            continue
        n_valid += 1
        base = {t: float(beta_dist.cdf(lam, *SOURCE_SHAPES[t])) for t in TYPES}
        for j, sc in enumerate(scenarios):
            b, clipped = shifted_world(base, pi, sc["g"])
            clipped_count[j] += int(clipped)
            r = appearance_rates(b, sc["kind"], sc["x"])
            b_hat = {t: rng.binomial(int(n_src[t]), b[t]) / n_src[t] for t in TYPES}
            r_hat = {t: rng.binomial(n_tgt[t], r[t]) / n_tgt[t] for t in TYPES}
            for k, opt in enumerate(OPTIONS):
                stat = option_statistic(opt, pi, s, b_hat, r_hat)
                se = math.sqrt(max(option_variance(opt, pi, s, b_hat, r_hat, n_src, n_tgt), 0.0))
                truth_sum[j, k] += option_statistic(opt, pi, s, b, r)
                for alpha in alphas:
                    for rule in RULES:
                        key = (j, opt, rule, alpha)
                        passes[key] = passes.get(key, 0) + int(pass_rule(stat, se, alpha, rule))
    rows = []
    for j, sc in enumerate(scenarios):
        for k, opt in enumerate(OPTIONS):
            for alpha in alphas:
                for rule in RULES:
                    count = passes.get((j, opt, rule, alpha), 0)
                    rate = count / runs
                    rows.append({
                        "option": opt, "rule": rule, "alpha": float(alpha),
                        "appearance": "none" if sc["kind"] == "none" else f"{sc['kind']} +{sc['x']:g}",
                        "kind": sc["kind"], "x_points": sc["x"], "g_label": sc["g_label"], "g_points": sc["g"],
                        "power": rate, "se": math.sqrt(max(rate * (1 - rate), 0.0) / runs),
                        "truth_mean": float(truth_sum[j, k] / n_valid) if n_valid else float("nan"),
                        "refer_all_share": refer_all / runs, "clipped_share": clipped_count[j] / max(n_valid, 1),
                        "runs": runs, "seed": int(seed),
                        "n_tgt_scale": float(n_tgt_scale), "n_tgt_MEL": n_tgt["MEL"], "n_tgt_BCC": n_tgt["BCC"],
                        "n_tgt_SCC": n_tgt["SCC"],
                    })
    return pd.DataFrame(rows)


def simulate_natural(runs: int, seed: int, pi_counts: dict, n_src: dict | None = None,
                     cal_counts: dict | None = None, n_tgt_scale: float = 1.0, appearances=APPEARANCES,
                     alphas=ALPHAS) -> pd.DataFrame:
    """The NATURAL world: no imposed shift. The true source rates are F_t(lambda*) at the repaired threshold, so option
    C's truth is the natural source slack (about -3.8 points for the registered counts, review-15 reviewer jobs 24454 and
    24457). Appearance shifts are added on top, as in simulate_repair. A separate stream from simulate_repair, so the
    imposed grid's numbers do not move. Refer-everyone runs count as failures."""
    runs = int(runs)
    if runs < 1:
        raise ValueError("runs must be at least 1")
    n_src = dict(SRC_TEST_COUNTS if n_src is None else n_src)
    cal_counts = dict(CAL_COUNTS if cal_counts is None else cal_counts)
    _check_types(n_src, "n_src")
    _check_types(cal_counts, "cal_counts")
    pi = _shares(pi_counts)
    s = _shares(cal_counts)
    n_tgt = {t: max(1, int(round(float(n_tgt_scale) * pi_counts[t]))) for t in TYPES}
    n_s = len(appearances)
    passes: dict = {}
    truth_sum = np.zeros((n_s, len(OPTIONS)))
    rng = np.random.default_rng(seed)
    refer_all = 0
    n_valid = 0
    for _ in range(runs):
        cal = {t: rng.beta(*SOURCE_SHAPES[t], size=int(cal_counts[t])) for t in TYPES}
        lam = float(fit_reweighted(cal, pi, beta=BETA, delta=DELTA))
        if not math.isfinite(lam):
            refer_all += 1
            continue
        n_valid += 1
        base = {t: float(beta_dist.cdf(lam, *SOURCE_SHAPES[t])) for t in TYPES}
        for j, (kind, x) in enumerate(appearances):
            r = appearance_rates(base, kind, float(x))
            b_hat = {t: rng.binomial(int(n_src[t]), base[t]) / n_src[t] for t in TYPES}
            r_hat = {t: rng.binomial(n_tgt[t], r[t]) / n_tgt[t] for t in TYPES}
            for k, opt in enumerate(OPTIONS):
                stat = option_statistic(opt, pi, s, b_hat, r_hat)
                se = math.sqrt(max(option_variance(opt, pi, s, b_hat, r_hat, n_src, n_tgt), 0.0))
                truth_sum[j, k] += option_statistic(opt, pi, s, base, r)
                for alpha in alphas:
                    for rule in RULES:
                        key = (j, opt, rule, alpha)
                        passes[key] = passes.get(key, 0) + int(pass_rule(stat, se, alpha, rule))
    rows = []
    for j, (kind, x) in enumerate(appearances):
        for k, opt in enumerate(OPTIONS):
            for alpha in alphas:
                for rule in RULES:
                    count = passes.get((j, opt, rule, alpha), 0)
                    rate = count / runs
                    rows.append({
                        "option": opt, "rule": rule, "alpha": float(alpha),
                        "appearance": "none" if kind == "none" else f"{kind} +{float(x):g}",
                        "kind": kind, "x_points": float(x), "g_label": "natural", "g_points": float("nan"),
                        "power": rate, "se": math.sqrt(max(rate * (1 - rate), 0.0) / runs),
                        "truth_mean": float(truth_sum[j, k] / n_valid) if n_valid else float("nan"),
                        "refer_all_share": refer_all / runs, "clipped_share": 0.0, "runs": runs,
                        "seed": int(seed), "n_tgt_scale": float(n_tgt_scale), "n_tgt_MEL": n_tgt["MEL"],
                        "n_tgt_BCC": n_tgt["BCC"], "n_tgt_SCC": n_tgt["SCC"],
                    })
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=RUNS)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--pi-counts", default="36,646,140", help="target units MEL,BCC,SCC (the unit is a choice)")
    p.add_argument("--scale", type=float, default=1.0, help="multiplies the target unit counts (sample-size scan)")
    p.add_argument("--natural", action="store_true", help="no imposed shift: the repaired threshold's own slack")
    p.add_argument("--out-json", required=True)
    args = p.parse_args(argv)
    counts = dict(zip(TYPES, (int(v) for v in args.pi_counts.split(","))))
    if args.natural:
        df = simulate_natural(args.runs, args.seed, counts, n_tgt_scale=args.scale)
    else:
        df = simulate_repair(args.runs, args.seed, counts, n_tgt_scale=args.scale)
    payload = {"basis": "INVENTED Beta source curves (labelled), registered calibration counts, ISIC test counts for "
                        "source rates, Wald form of the test; not the registered bootstrap; "
                        + ("natural world (no imposed shift)" if args.natural else "imposed excess grid"),
               "runs": args.runs, "seed": args.seed, "pi_counts": counts, "scale": args.scale,
               "cal_counts": CAL_COUNTS, "src_test_counts": SRC_TEST_COUNTS, "source_shapes": SOURCE_SHAPES,
               "rows": df.to_dict(orient="records")}
    Path(args.out_json).write_text(json.dumps(payload, indent=1, sort_keys=True, default=float), encoding="utf-8")
    return 0



def patient_variance(k, n) -> float:
    """Cluster-robust (patient) variance of a pooled miss rate: sum over patients of (k - n r_hat)^2 / (sum n)^2,
    with r_hat = sum k / sum n. k: misses per patient, n: units per patient, for one cancer type."""
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)
    total = float(n.sum())
    if total <= 0:
        return 0.0
    r_hat = float(k.sum()) / total
    return float(np.sum((k - n * r_hat) ** 2) / total ** 2)


def option_variance_patient(option: str, pi: dict, s: dict, b: dict, var_r: dict, n_src: dict) -> float:
    """Variance of the statistic when the target is resampled by patient: var_r is the patient variance per type."""
    w, v = option_weights(option, pi, s)
    total = 0.0
    for t in TYPES:
        total += w[t] ** 2 * float(var_r[t])
        total += v[t] ** 2 * b[t] * (1.0 - b[t]) / n_src[t] if v[t] != 0.0 else 0.0
    return float(total)


def simulate_patient_natural(runs: int, seed: int, pi_counts: dict, composition, n_src: dict | None = None,
                             cal_counts: dict | None = None, appearances=APPEARANCES, alphas=ALPHAS) -> pd.DataFrame:
    """The natural world with the TARGET resampled by patient (review-15 ruling 3).

    composition: one dict per patient, units by type ({"MEL": n, "BCC": n, "SCC": n}). Each run draws each patient's
    misses (binomial over that patient's units of each type, independent given the rate: an assumption, not a
    within-patient correlation estimate) and uses the patient variance for the target part of the SE. The source part
    is the ISIC test binomial, as in simulate_natural. Cross-type covariance from patients with two types is not in the
    Wald SE (a limit; the registered bootstrap would carry it). Refer-everyone runs count as failures.
    """
    runs = int(runs)
    if runs < 1:
        raise ValueError("runs must be at least 1")
    n_src = dict(SRC_TEST_COUNTS if n_src is None else n_src)
    cal_counts = dict(CAL_COUNTS if cal_counts is None else cal_counts)
    _check_types(n_src, "n_src")
    _check_types(cal_counts, "cal_counts")
    pi = _shares(pi_counts)
    s = _shares(cal_counts)
    n_pt = {t: np.array([float(p.get(t, 0)) for p in composition if float(p.get(t, 0)) > 0]) for t in TYPES}
    n_tgt = {t: int(n_pt[t].sum()) for t in TYPES}
    n_patients = len(composition)
    n_s = len(appearances)
    passes: dict = {}
    truth_sum = np.zeros((n_s, len(OPTIONS)))
    rng = np.random.default_rng(seed)
    refer_all = 0
    n_valid = 0
    for _ in range(runs):
        cal = {t: rng.beta(*SOURCE_SHAPES[t], size=int(cal_counts[t])) for t in TYPES}
        lam = float(fit_reweighted(cal, pi, beta=BETA, delta=DELTA))
        if not math.isfinite(lam):
            refer_all += 1
            continue
        n_valid += 1
        base = {t: float(beta_dist.cdf(lam, *SOURCE_SHAPES[t])) for t in TYPES}
        for j, (kind, x) in enumerate(appearances):
            r = appearance_rates(base, kind, float(x))
            b_hat = {t: rng.binomial(int(n_src[t]), base[t]) / n_src[t] for t in TYPES}
            r_hat, var_r = {}, {}
            for t in TYPES:
                if n_tgt[t] == 0:
                    r_hat[t], var_r[t] = 0.0, 0.0
                    continue
                k = rng.binomial(n_pt[t].astype(np.int64), r[t]).astype(float)
                r_hat[t] = float(k.sum()) / n_tgt[t]
                var_r[t] = patient_variance(k, n_pt[t])
            for k_opt, opt in enumerate(OPTIONS):
                stat = option_statistic(opt, pi, s, b_hat, r_hat)
                se = math.sqrt(max(option_variance_patient(opt, pi, s, b_hat, var_r, n_src), 0.0))
                truth_sum[j, k_opt] += option_statistic(opt, pi, s, base, r)
                for alpha in alphas:
                    for rule in RULES:
                        key = (j, opt, rule, alpha)
                        passes[key] = passes.get(key, 0) + int(pass_rule(stat, se, alpha, rule))
    rows = []
    for j, (kind, x) in enumerate(appearances):
        for k_opt, opt in enumerate(OPTIONS):
            for alpha in alphas:
                for rule in RULES:
                    count = passes.get((j, opt, rule, alpha), 0)
                    rate = count / runs
                    rows.append({
                        "option": opt, "rule": rule, "alpha": float(alpha),
                        "appearance": "none" if kind == "none" else f"{kind} +{float(x):g}",
                        "kind": kind, "x_points": float(x), "g_label": "natural", "g_points": float("nan"),
                        "power": rate, "se": math.sqrt(max(rate * (1 - rate), 0.0) / runs),
                        "truth_mean": float(truth_sum[j, k_opt] / n_valid) if n_valid else float("nan"),
                        "refer_all_share": refer_all / runs, "clipped_share": 0.0, "runs": runs,
                        "seed": int(seed), "resampling": "patient", "n_patients": n_patients,
                        "n_tgt_MEL": n_tgt["MEL"], "n_tgt_BCC": n_tgt["BCC"], "n_tgt_SCC": n_tgt["SCC"],
                    })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    raise SystemExit(main())
