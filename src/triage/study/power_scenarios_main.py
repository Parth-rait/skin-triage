"""Runs the H1 scenarios for every frozen model on the ELIGIBLE MILK10k counts (ruling 1), and the plan 2.3 check at
alpha 0.05/3. Glue only: the scenario functions are in power_scenarios.py and are tested there."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from triage.study import power as pw
from triage.study.lock import read_isic2019_only
from triage.study.power_scenarios import model_scenarios, train_pools

TYPES = ("MEL", "BCC", "SCC")
MODELS = ("classic", "dinov2_vitb14", "effnet_b3", "panderm_base")
CAL_COUNTS = {"MEL": 251, "BCC": 152, "SCC": 37}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--oof-dir", required=True)
    p.add_argument("--eligible-counts", required=True, help="JSON with milk10k_eligible_counts")
    p.add_argument("--out-json", required=True)
    p.add_argument("--runs", type=int, default=10000)
    args = p.parse_args(argv)
    counts = json.loads(Path(args.eligible_counts).read_text(encoding="utf-8"))["milk10k_eligible_counts"]
    target = {t: int(counts[t]) for t in TYPES}
    out = {"eligible_counts": target, "calibration_counts": CAL_COUNTS, "runs": args.runs, "seed": pw.SEED,
           "models": {}}
    for model in MODELS:
        table = read_isic2019_only(Path(args.oof_dir) / f"isic2019_oof_{model}.parquet")
        out["models"][model] = {"pool_cancers": {t: int(len(v)) for t, v in train_pools(table).items()},
                                **model_scenarios(train_pools(table), CAL_COUNTS, target, runs=args.runs,
                                                  seed=pw.SEED)}
    plan = []
    for n, rate in ((3292, 0.06), (3292, 0.07), (216, 0.08), (216, 0.10)):
        plan.append({"n": n, "true_rate": rate, "power_alpha_0_05_over_3": pw.exact_power(n, rate, alpha=0.05 / 3),
                     "power_alpha_0_05": pw.exact_power(n, rate, alpha=0.05)})
    out["plan_2_3_check"] = plan
    Path(args.out_json).write_text(json.dumps(out, indent=2, sort_keys=True, default=float), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
