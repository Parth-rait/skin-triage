"""H1 power table (Task 15): exact and Monte Carlo power, one row per (model, scenario, n, rate, alpha).

Counts: the ELIGIBLE MILK10k cancers (ruling 1: draw-0 pool and test, one per cluster), with the draw-0 test half as a
labelled sensitivity. Rates: the ISIC test miss rate at the calibrated threshold (source quantities only).
The superseded "PAD mix" scenario is not produced here (ruling 4); the mix-only scenario with the MILK10k mix is in
power_scenarios.py.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from triage.study import power as pw

TYPES = ("MEL", "BCC", "SCC")
GRID_ALL = (0.06, 0.07, 0.08, 0.10)
GRID_MEL = (0.08, 0.10)


def _scenarios(counts: dict, isic: dict) -> list[tuple[str, int, float]]:
    n_all = counts["total"]
    n_mel = counts["MEL"]
    mr_mel = isic["per_type"]["MEL"]["misses"] / isic["per_type"]["MEL"]["n"]
    out = [
        ("false alarm: nothing changed, at the null boundary (rate = beta 0.05), all types", n_all, 0.05),
        ("false alarm: nothing changed, at the null boundary (rate = beta 0.05), melanoma alone", n_mel, 0.05),
        ("nothing changed (ISIC test miss rate, informational)", n_all, isic["miss_rate"]),
        ("melanoma alone, nothing changed (ISIC melanoma rate, informational)", n_mel, mr_mel),
    ]
    out += [("grid: all types", n_all, g) for g in GRID_ALL]
    out += [("grid: melanoma alone", n_mel, g) for g in GRID_MEL]
    return out


def build_rows(counts: dict, isic_sources: dict, alphas, runs: int, seed: int, label_prefix: str = "") -> list[dict]:
    """Rows for every model, scenario and alpha. `counts` needs MEL, BCC, SCC and total (cluster counts)."""
    for key in TYPES + ("total",):
        if key not in counts:
            raise ValueError(f"counts must include {key!r}; got {sorted(counts)}")
    rows = []
    for model, isic in isic_sources.items():
        for alpha in alphas:
            for name, n, rate in _scenarios(counts, isic):
                row = {"model": model, "scenario": label_prefix + name, "n": int(n), "true_rate": float(rate),
                       "alpha": float(alpha)}
                if not 0.0 < rate < 1.0:
                    row.update({"power_exact": None, "power_sim": None, "sim_se": None,
                                "note": "rate outside (0, 1)"})
                else:
                    sim, se = pw.simulated_power(n, rate, runs=runs, seed=seed, alpha=alpha)
                    row.update({"power_exact": pw.exact_power(n, rate, alpha=alpha), "power_sim": sim,
                                "sim_se": se, "k_reject": pw.rejection_threshold(n, alpha=alpha), "runs": runs})
                rows.append(row)
    return rows


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--eligible-counts", required=True, help="JSON with milk10k_eligible_counts")
    p.add_argument("--test-half-counts", required=True, help="JSON with milk10k_test_counts (sensitivity)")
    p.add_argument("--isic-rates", required=True, help="JSON with isic_source")
    p.add_argument("--out-json", required=True)
    p.add_argument("--runs", type=int, default=pw.N_RUNS)
    args = p.parse_args(argv)
    eligible = json.loads(Path(args.eligible_counts).read_text(encoding="utf-8"))["milk10k_eligible_counts"]
    half = json.loads(Path(args.test_half_counts).read_text(encoding="utf-8"))["milk10k_test_counts"]
    isic = json.loads(Path(args.isic_rates).read_text(encoding="utf-8"))["isic_source"]
    alphas = (0.05, 0.05 / 3)
    rows = build_rows(eligible, isic, alphas, args.runs, pw.SEED)
    rows += build_rows(half, isic, alphas, args.runs, pw.SEED,
                       label_prefix="sensitivity (draw-0 test half only, not H1): ")
    out = {"basis": "H1 and H3 use every eligible MILK10k cancer (ruling 1); test half is a sensitivity",
           "eligible_counts": eligible, "test_half_counts": half, "alphas": list(alphas), "runs": args.runs,
           "seed": pw.SEED, "rows": rows}
    Path(args.out_json).write_text(json.dumps(out, indent=2, sort_keys=True, default=float), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
