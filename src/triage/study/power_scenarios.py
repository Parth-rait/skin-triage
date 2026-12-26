"""H1 power scenarios that need an input table (Task 15 part B, review of the draft by the advisor).

Inputs: the merged out-of-fold ISIC train scores of each frozen model (produced by direction_run.py, stage merge),
the registered calibration cancer counts per type (251 MEL, 152 BCC, 37 SCC), and the MILK10k draw-0 TEST half counts
per type (from power_run.py). No MILK10k or PAD-UFES-20 score is read.

Scenarios:
- nothing changed, with the threshold's own sampling (calib_draw_false_alarm; n_cal 440), all types and melanoma;
- only the cancer mix changed to the MILK10k test mix (mix_only_false_alarm), with ISIC train out-of-fold per-type
  score distributions (no appearance change);
- plan 2.3 check: exact power at alpha 0.05/3 (the strictest Holm level) for the plan's three figures.
Output: one JSON with every number. Not unit-tested beyond the power functions it calls (tested in test_power.py).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from triage.scoring.heads import one_per_group
from triage.study import power as pw
from triage.study.lock import read_isic2019_only

TYPES = ("MEL", "BCC", "SCC")
MODELS = ("classic", "dinov2_vitb14", "effnet_b3", "panderm_base")
CAL_COUNTS = {"MEL": 251, "BCC": 152, "SCC": 37}  # registered calibration cancers (counts.md, Task 9)


def train_pools(table: pd.DataFrame) -> dict:
    usable = table[table["usable_for"] == "all"]
    rows = one_per_group(usable)
    cancers = rows[(rows["y"].astype(int) == 1) & rows["confirmed"].astype(bool)]
    return {t: cancers.loc[cancers["subtype"] == t, "score"].to_numpy(dtype=float) for t in TYPES}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--oof-dir", required=True)
    p.add_argument("--milk-test-counts", required=True, help="JSON from power_run.py (milk10k_test_counts)")
    p.add_argument("--out-json", required=True)
    p.add_argument("--runs", type=int, default=10000)
    args = p.parse_args(argv)
    counts = json.loads(Path(args.milk_test_counts).read_text(encoding="utf-8"))["milk10k_test_counts"]
    milk = {t: int(counts[t]) for t in TYPES}
    n_t = sum(milk.values())
    mix = {t: milk[t] / n_t for t in TYPES}
    result = {"milk10k_test_mix_counts": milk, "n_target_all_types": n_t,
              "calibration_counts": CAL_COUNTS, "runs": args.runs, "models": {}}
    for model in MODELS:
        table = read_isic2019_only(Path(args.oof_dir) / f"isic2019_oof_{model}.parquet")
        pool = train_pools(table)
        rate_all, se_all = pw.calibration_draw_false_alarm(sum(CAL_COUNTS.values()), n_t, alpha=0.05,
                                                           runs=args.runs, seed=pw.SEED)
        rate_mel, se_mel = pw.calibration_draw_false_alarm(sum(CAL_COUNTS.values()), milk["MEL"], alpha=0.05,
                                                           runs=args.runs, seed=pw.SEED)
        mix_rate, mix_se = pw.mix_only_false_alarm(pool, CAL_COUNTS, mix, n_target=n_t, alpha=0.05,
                                                   runs=args.runs, seed=pw.SEED)
        result["models"][model] = {
            "pool_cancers": {t: int(len(pool[t])) for t in TYPES},
            "nothing_changed_calib_draw_all_types": {"false_alarm": rate_all, "se": se_all},
            "nothing_changed_calib_draw_melanoma_alone": {"false_alarm": rate_mel, "se": se_mel,
                                                          "n": milk["MEL"]},
            "mix_only_milk10k_mix": {"rejection": mix_rate, "se": mix_se},
        }
    plan = []
    for n, rate in ((3292, 0.06), (3292, 0.07), (216, 0.08), (216, 0.10)):
        plan.append({"n": n, "true_rate": rate, "alpha": 0.05 / 3, "power_exact": pw.exact_power(n, rate, alpha=0.05 / 3),
                     "alpha_0_05_power_exact": pw.exact_power(n, rate, alpha=0.05)})
    result["plan_2_3_check"] = plan
    Path(args.out_json).write_text(json.dumps(result, indent=2, sort_keys=True, default=float), encoding="utf-8")
    print(json.dumps(result["plan_2_3_check"], sort_keys=True))
    return 0



def model_scenarios(pool_scores, cal_counts, target_counts, runs, seed):
    """The H1 scenarios for one model: nothing changed with threshold sampling (all eligible cancers and melanoma
    alone), and only the cancer mix changed to the eligible MILK10k mix. Each returns {'rate', 'se'}."""
    from triage.study import power as pw

    types = ("MEL", "BCC", "SCC")
    for name, mapping in (("cal_counts", cal_counts), ("target_counts", target_counts)):
        if set(mapping) != set(types) | {"total"} and set(mapping) != set(types):
            raise ValueError(f"{name} must name {types}, got {sorted(mapping)}")
    n_all = int(sum(int(target_counts[t]) for t in types))
    n_mel = int(target_counts["MEL"])
    n_cal = int(sum(int(cal_counts[t]) for t in types))
    mix = {t: int(target_counts[t]) / n_all for t in types}
    rate_all, se_all = pw.calibration_draw_false_alarm(n_cal, n_all, alpha=0.05, runs=runs, seed=seed)
    rate_mel, se_mel = pw.calibration_draw_false_alarm(n_cal, n_mel, alpha=0.05, runs=runs, seed=seed)
    rate_mix, se_mix = pw.mix_only_false_alarm(pool_scores, cal_counts, mix, n_target=n_all, alpha=0.05,
                                               runs=runs, seed=seed)
    return {"calib_draw_all": {"rate": rate_all, "se": se_all},
            "calib_draw_melanoma": {"rate": rate_mel, "se": se_mel},
            "mix_only_eligible": {"rate": rate_mix, "se": se_mix}}


if __name__ == "__main__":
    raise SystemExit(main())
