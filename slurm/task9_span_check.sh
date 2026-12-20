#!/bin/bash
#SBATCH --job-name=task9-span-check
#SBATCH --account=general
#SBATCH --partition=rtx
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --output=/home/parth.rait.pg26/skin-triage-run/task9/logs/%x-%j.out
#SBATCH --error=/home/parth.rait.pg26/skin-triage-run/task9/logs/%x-%j.err
# Task 9 diagnostic (decision 2026-12-20-09, ruling 6; counts.md Task 9). Aggregate numbers only, no IDs.
#   1. ISIC patient span under the build's groups, and under lesion-only groups (the plan's rule A),
#      with and without the contradictory exclusions.
#   2. Calibration counts: the stratified split gives round(0.85 n) - round(0.70 n) groups per stratum.
#      Checks the formula against the built split, per cancer type.
# Usage (cluster, from a clone of the task 9 bundle):  bash slurm/task9_span_check.sh
set -u
module load python >/dev/null 2>&1 || true
source "${HOME}/envs/triage/bin/activate"
export XDG_CACHE_HOME="/scratch/${USER}/triage/cache"
export PYTHONPATH="${PWD}/src"
OUT_DIR="/scratch/${USER}/triage/derived/task9-diagnostics"
mkdir -p "${OUT_DIR}"
python - "${OUT_DIR}" <<'PY'
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from triage.data import splits
from triage.data.dedupe import read_evidence

USER = os.environ["USER"]
RAW = Path(f"/scratch/{USER}/triage/raw")
DER = Path(f"/scratch/{USER}/triage/derived")
HASHES = DER / "image_hashes.csv"
EVIDENCE = DER / "task9-final" / "verified_pairs.csv"
SEED = 0
ISIC = "isic2019"
CANCERS = splits.CANCERS

raw = splits.load_all(RAW, HASHES)
ev = read_evidence(EVIDENCE)
df0 = splits.assign_groups(raw, ev)
df, contra = splits.mark_contradictions(df0, ev)
is_isic = (df["dataset"] == ISIC).to_numpy()
report: dict = {"seed": SEED}


def strata(rows: pd.DataFrame, split: pd.Series) -> dict:
    """For each cancer stratum (subtype|confirmed): groups, cut sizes, formula and observed calib groups."""
    grouped = splits._stratum_table(rows, join_subtypes=False)
    group_split = rows.groupby("group")["split"].first()
    out = {}
    for key in sorted(grouped["stratum"].unique()):
        if key.split("|")[0] not in CANCERS:
            continue
        members = grouped.index[grouped["stratum"] == key]
        n = len(members)
        cut1 = round(splits.SOURCE_CUTS[0] * n)
        cut2 = round(splits.SOURCE_CUTS[1] * n)
        observed = int((group_split.reindex(members) == "calib").sum())
        out[key] = {"groups": n, "round_70": cut1, "round_85": cut2,
                    "calib_formula": cut2 - cut1, "calib_observed": observed}
    return out


# 1a. The build's groups (duplicate clusters, PAD patients), with contradictory rows excluded.
usable = df[is_isic & df["usable_for"].isin(splits.USABLE).to_numpy()]
src_build = splits.make_source_split(df[is_isic], SEED).reindex(df.index)
report["build_groups_isic_patient_span"] = splits.isic_patient_span(df.assign(split=src_build))
report["build_groups_calibration_clusters"] = splits.calibration_counts(df, src_build)
report["build_groups_strata"] = strata(usable.assign(split=src_build[usable.index]), src_build)

# 1b. Lesion-only groups (rule A), same exclusions.
dfA = df.assign(group=df["lesion_id"])
srcA = splits.make_source_split(dfA[is_isic], SEED).reindex(df.index)
report["lesion_groups_with_exclusions_isic_patient_span"] = splits.isic_patient_span(
    dfA.assign(split=srcA))
usableA = dfA[is_isic & dfA["usable_for"].isin(splits.USABLE).to_numpy()]
report["lesion_groups_with_exclusions_strata"] = strata(usableA.assign(split=srcA[usableA.index]), srcA)

# 1c. Lesion-only groups without any exclusion (the measurement's exact rule A, job 23262).
df0A = df0.assign(group=df0["lesion_id"])
is_isic0 = (df0["dataset"] == ISIC).to_numpy()
try:
    src0 = splits.make_source_split(df0A[is_isic0], SEED).reindex(df0.index)
    report["lesion_groups_no_exclusions_isic_patient_span"] = splits.isic_patient_span(
        df0A.assign(split=src0))
except ValueError as exc:
    report["lesion_groups_no_exclusions_isic_patient_span"] = {"raised": str(exc)[:200]}

# 1d. Multi-lesion patients with two lesions in one build group (expected 0: no verified link joins
#     two lesions of one patient; measurement job 23262 says 0).
iu = usable.dropna(subset=["patient_id"])
per = iu.groupby(["patient_id", "group"])["lesion_id"].nunique()
report["patients_with_two_lesions_in_one_build_group"] = int(per[per > 1].reset_index()["patient_id"].nunique())

out_dir = Path(sys.argv[1])
(out_dir / "span_and_calibration.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n",
                                                   encoding="utf-8")
print(json.dumps(report, indent=1, sort_keys=True))
PY
rc=$?
echo "SPAN_CHECK_EXIT=${rc}"
exit ${rc}
