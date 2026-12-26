"""Source and target splits, contradictory duplicates, the leakage check and the build (plan Task 9).

Decision 2026-12-20-09 (duplicates), -07 (PAD by patient) and -08 (target split and seed).

Units. Every row gets a `group`: the connected component of duplicate clusters (archive lesion IDs and
verified pHash pairs, from `dedupe.find_duplicates`), joined further by shared patient_id for
PAD-UFES-20 (decision 07). A group is never split. Lesions, patients and duplicate clusters therefore
never cross a split.

Contradictory duplicates (ruling 3). A verified pair (SSIM >= SSIM_THRESHOLD) whose two rows are both
labelled and carry different subtypes: both rows are excluded (`usable_for = excluded`,
`exclude_reason = contradictory_duplicate`). No label is changed or picked. A pair with an excluded or
unlabelled partner is not compared: the excluded row's NONE is a placeholder, and is counted.

Source split (ISIC 2019): 70 / 15 / 15 by group, stratified by (subtype, confirmed), seed from
`configs/study.yaml` (seeds[0] = 0). Usable rows only; excluded rows get no split.

Target split (MILK10k, PAD-UFES-20, Fitzpatrick17k, MIDAS): 50 pool / 50 test by group, stratified by
(subtype set, confirmed), SeedSequence([20261220, draw]) (decision 08). A target group that shares a
duplicate cluster with any ISIC 2019 row is not split (it is counted in the study flow). DDI raises.

Leakage: `assert_no_leakage` raises `LeakageError` for a lesion or a duplicate cluster in two splits,
for a patient in two splits EXCEPT ISIC 2019 patients (decision 09 ruling 6: ISIC is grouped by lesion,
and `isic_patient_span` reports those patients), for a group that spans ISIC 2019 and a target
dataset, and for any DDI row not in `test`.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd

from triage.data.dedupe import (
    SSIM_THRESHOLD,
    components,
    find_duplicates,
    read_evidence,
    verified_components,
    verified_pairs,
)

SEED_ROOT = 20261220  # decision 2026-12-20-08
SOURCE_DATASET = "isic2019"
DDI = "ddi"
PAD = "padufes20"
TARGET_DATASETS = ("milk10k", "padufes20", "fitzpatrick17k", "midas")
USABLE = ("all", "train_only")
LABELLED = ("all", "train_only")
SOURCE_CUTS = (0.70, 0.85)  # cumulative: train, calib, test
TARGET_POOL = 0.50
KNOWN_DATASETS = ("isic2019", "milk10k", "padufes20", "fitzpatrick17k", "midas", "ddi")
# cluster_id is the duplicate cluster (decision 09 ruling 4); group is the split unit (PAD: patient).
CANON_COLUMNS = ("dataset", "image_id", "lesion_id", "patient_id", "group", "cluster_id", "split")
REQUIRED_COLUMNS = (
    "dataset", "image_id", "lesion_id", "patient_id", "phash", "subtype", "confirmed", "usable_for",
    "exclude_reason",
)
CONTRADICTORY = "contradictory_duplicate"
CANCERS = ("MEL", "BCC", "SCC")
H1_EXPECTED = {"MEL": 216, "BCC": 2427, "SCC": 649, "total": 3292}  # plan T9.2, before verified matches
SCC_GATE = 30  # decision 08 / plan D6


class LeakageError(ValueError):
    """A lesion, patient or duplicate cluster in two splits, a cross-dataset duplicate, or DDI outside test."""


def _missing(value) -> bool:
    return value is None or (not isinstance(value, str) and bool(pd.isna(value)))


def assign_groups(df: pd.DataFrame, evidence: pd.DataFrame) -> pd.DataFrame:
    """Return df sorted by (dataset, image_id) with `cluster_id` and `group` columns added.

    `evidence` is the SSIM evidence for every pHash match (see dedupe.find_duplicates). It is required.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"assign_groups: missing columns {missing}")
    check_dataset_names(df)
    clusters = find_duplicates(df, evidence)
    work = df.merge(clusters, on=["dataset", "image_id"], how="left", validate="one_to_one")
    work = work.sort_values(["dataset", "image_id"], kind="stable").reset_index(drop=True)
    if work["cluster_id"].isna().any():
        raise ValueError("assign_groups: a row has no duplicate cluster")

    links: list[tuple[int, int]] = []
    first_cluster: dict[str, int] = {}
    first_patient: dict[str, int] = {}
    for i, (cluster, dataset, patient) in enumerate(
        zip(work["cluster_id"], work["dataset"], work["patient_id"], strict=True)
    ):
        if cluster in first_cluster:
            links.append((first_cluster[cluster], i))
        else:
            first_cluster[cluster] = i
        if dataset == PAD and not _missing(patient):
            if patient in first_patient:
                links.append((first_patient[patient], i))
            else:
                first_patient[patient] = i

    labels = components(len(work), np.asarray(links, dtype=np.int64).reshape(-1, 2))
    work["group"] = [f"G{label:06d}" for label in labels]
    return work


SWEEP_CUTS = (0.90, 0.93, 0.95, SSIM_THRESHOLD)


def evidence_sweep(df: pd.DataFrame, evidence: pd.DataFrame) -> dict:
    """Cross-lesion pHash matches (every pair in the evidence) passing SSIM at each cut, with the
    median and 95th percentile of their SSIM. A missing lesion ID is never the same lesion."""
    lesion = {(d, i): les for d, i, les in zip(df["dataset"], df["image_id"], df["lesion_id"], strict=True)}
    values = []
    for rec in evidence.to_dict("records"):
        a = lesion.get((rec["dataset_a"], rec["image_id_a"]))
        b = lesion.get((rec["dataset_b"], rec["image_id_b"]))
        if not (isinstance(a, str) and isinstance(b, str) and a == b):
            values.append(float(rec["ssim"]))
    arr = np.asarray(values, dtype=float)
    return {
        "cross_lesion_pairs": int(len(arr)),
        "pass": {str(t): int((arr >= t).sum()) for t in SWEEP_CUTS},
        "median": float(np.median(arr)) if len(arr) else None,
        "p95": float(np.quantile(arr, 0.95)) if len(arr) else None,
    }


def contradictory_components(df: pd.DataFrame, evidence: pd.DataFrame) -> pd.DataFrame:
    """Labelled images in each verified component (verified links only, no lesion IDs) whose labelled rows
    carry two or more subtypes (decision 09, ruling 3; review-09 F-chain).

    Columns: component, dataset, image_id, subtype. `component` is "dataset/image_id" of the smallest member
    of the verified component, so it is stable. Unlabelled and excluded rows can bridge two images into one
    component, but their subtype (a placeholder) is never counted. Joins are on (dataset, image_id).
    """
    work = df.reset_index(drop=True)
    comp = verified_components(work, evidence)  # same row order as work
    key = list(zip(work["dataset"], work["image_id"], strict=True))
    members: dict[int, list[int]] = {}
    for k, label in enumerate(comp["component"].tolist()):
        members.setdefault(int(label), []).append(k)
    usable = work["usable_for"].tolist()
    subtype = work["subtype"].tolist()
    rows: list[dict] = []
    for label, ks in members.items():
        labelled = [k for k in ks if usable[k] in LABELLED]
        if len({subtype[k] for k in labelled}) < 2:
            continue
        cid = "/".join(min(key[k] for k in ks))
        for k in labelled:
            rows.append({"component": cid, "dataset": key[k][0], "image_id": key[k][1], "subtype": subtype[k]})
    return pd.DataFrame(rows, columns=["component", "dataset", "image_id", "subtype"]).sort_values(
        ["component", "dataset", "image_id"], kind="stable").reset_index(drop=True)


def mark_contradictions(df: pd.DataFrame, evidence: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Exclude contradictory duplicates (decision 09, ruling 3).

    A verified pair (both rows labelled) with two different subtypes excludes both rows. Also, every
    labelled row of a verified component whose labelled rows carry two or more subtypes is excluded
    (`contradictory_components`), so a chain A-B-C with one disagreeing end excludes all three.
    Both reasons use `exclude_reason = contradictory_duplicate`. No label is changed.

    Returns (work, pairs). `work` has usable_for and exclude_reason updated for those rows and nothing
    else changed (subtype and y stay as they were). `pairs` lists the contradictory pairs.
    """
    work = df.copy()
    rows = {(d, i): k for k, (d, i) in enumerate(zip(work["dataset"], work["image_id"], strict=True))}
    usable = work["usable_for"].tolist()
    subtype = work["subtype"].tolist()
    found: list[dict] = []
    for rec in verified_pairs(evidence).to_dict("records"):
        a = (rec["dataset_a"], rec["image_id_a"])
        b = (rec["dataset_b"], rec["image_id_b"])
        if a not in rows or b not in rows:
            raise ValueError(f"mark_contradictions: verified pair names an image not in df: {a} {b}")
        ka, kb = rows[a], rows[b]
        if usable[ka] not in LABELLED or usable[kb] not in LABELLED:
            continue  # an excluded or unlabelled partner: not compared (placeholder NONE is not a label)
        if subtype[ka] != subtype[kb]:
            found.append({"dataset_a": a[0], "image_id_a": a[1], "subtype_a": subtype[ka],
                          "dataset_b": b[0], "image_id_b": b[1], "subtype_b": subtype[kb],
                          "ssim": rec["ssim"], "pixel_identical": rec["pixel_identical"]})
    pairs = pd.DataFrame(found, columns=[
        "dataset_a", "image_id_a", "subtype_a", "dataset_b", "image_id_b", "subtype_b", "ssim",
        "pixel_identical"])
    comp_rows = contradictory_components(df, evidence)  # computed on the input df, before any exclusion
    excluded = set()
    for rec in found:
        excluded.add((rec["dataset_a"], rec["image_id_a"]))
        excluded.add((rec["dataset_b"], rec["image_id_b"]))
    for d, i in zip(comp_rows["dataset"], comp_rows["image_id"], strict=True):
        excluded.add((d, i))
    mask =[(d, i) in excluded for d, i in zip(work["dataset"], work["image_id"], strict=True)]
    work.loc[mask, "usable_for"] = "excluded"
    work.loc[mask, "exclude_reason"] = CONTRADICTORY
    return work, pairs


def verified_summary(df: pd.DataFrame, evidence: pd.DataFrame) -> dict:
    """Counts for the build report: verified pairs by partner type, and the largest verified component."""
    ver = verified_pairs(evidence)
    state = {(d, i): (u, s) for d, i, u, s in zip(df["dataset"], df["image_id"], df["usable_for"],
                                                  df["subtype"], strict=True)}
    kinds = {"both_labelled_same_subtype": 0, "both_labelled_different_subtype": 0,
             "excluded_partner": 0, "unlabelled_partner": 0}
    for rec in ver.to_dict("records"):
        ua, _ = state[(rec["dataset_a"], rec["image_id_a"])]
        ub, _ = state[(rec["dataset_b"], rec["image_id_b"])]
        if "excluded" in (ua, ub):
            kinds["excluded_partner"] += 1
        elif ua == "unlabelled" or ub == "unlabelled":
            kinds["unlabelled_partner"] += 1
        elif state[(rec["dataset_a"], rec["image_id_a"])][1] == state[(rec["dataset_b"], rec["image_id_b"])][1]:
            kinds["both_labelled_same_subtype"] += 1
        else:
            kinds["both_labelled_different_subtype"] += 1
    comp = verified_components(df, evidence)
    return {
        "verified_pairs": int(len(ver)),
        "kinds": kinds,
        "verified_components_with_more_than_one_image": int((comp.groupby("component").size() > 1).sum()),
        "max_lesions_in_a_verified_component": int(comp["lesions"].max()) if len(comp) else 0,
    }


def _stratum_table(rows: pd.DataFrame, join_subtypes: bool) -> pd.DataFrame:
    """One row per group: its subtypes and whether any image is confirmed."""
    grouped = rows.groupby("group").agg(
        subtypes=("subtype", lambda s: tuple(sorted(set(s)))),
        confirmed=("confirmed", "any"),
    )
    if not join_subtypes:
        conflicts = grouped[grouped["subtypes"].map(len) > 1]
        if len(conflicts):
            raise ValueError(
                f"{len(conflicts)} groups have conflicting subtypes, e.g. {list(conflicts.index[:3])}; "
                "nothing is chosen silently"
            )
        grouped["stratum"] = grouped["subtypes"].map(lambda t: t[0])
    else:
        grouped["stratum"] = grouped["subtypes"].map(lambda t: "+".join(t))
    grouped["stratum"] = [f"{s}|{bool(c)}" for s, c in zip(grouped["stratum"], grouped["confirmed"], strict=True)]
    return grouped


def _assign_strata(grouped: pd.DataFrame, rng: np.random.Generator, cuts: list[str]) -> dict[str, str]:
    """Within each stratum, shuffle the groups and cut them by cumulative fraction (`cuts` labels, last takes rest)."""
    assignment: dict[str, str] = {}
    fractions, labels = cuts
    for key in sorted(grouped["stratum"].unique()):
        ordered = sorted(grouped.index[grouped["stratum"] == key])
        order = rng.permutation(len(ordered))
        shuffled = [ordered[i] for i in order]
        n = len(shuffled)
        cut1 = round(fractions[0] * n)
        cut2 = round(fractions[1] * n)
        for g in shuffled[:cut1]:
            assignment[g] = labels[0]
        for g in shuffled[cut1:cut2]:
            assignment[g] = labels[1]
        for g in shuffled[cut2:]:
            assignment[g] = labels[2]
    return assignment


def make_source_split(df: pd.DataFrame, seed: int) -> pd.Series:
    """ISIC 2019 source split: train / calib / test by group, stratified by (subtype, confirmed)."""
    check_dataset_names(df)
    if (df["dataset"] != SOURCE_DATASET).any():
        raise ValueError("make_source_split takes ISIC 2019 rows only")
    usable = df["usable_for"].isin(USABLE).to_numpy()
    out = pd.Series([None] * len(df), index=df.index, dtype=object)
    rows = df[usable]
    if rows.empty:
        return out
    grouped = _stratum_table(rows, join_subtypes=False)
    rng = np.random.default_rng(seed)
    assignment = _assign_strata(grouped, rng, [SOURCE_CUTS, ("train", "calib", "test")])
    out[usable] = rows["group"].map(assignment).to_numpy()
    return out


def make_target_split(df: pd.DataFrame, draw: int) -> pd.Series:
    """Target split for one draw: pool / test by group. ISIC rows and shared groups get None."""
    check_dataset_names(df)
    if (df["dataset"] == DDI).any():
        raise LeakageError("DDI is test only and is never split (plan 6.1)")
    out = pd.Series([None] * len(df), index=df.index, dtype=object)
    isic_groups = set(df.loc[df["dataset"] == SOURCE_DATASET, "group"])
    target_rows = (df["dataset"] != SOURCE_DATASET).to_numpy()
    usable = df["usable_for"].isin(USABLE).to_numpy() & target_rows
    shared = df["group"].isin(isic_groups).to_numpy()
    eligible = usable & ~shared
    rows = df[eligible]
    if rows.empty:
        return out
    grouped = _stratum_table(rows, join_subtypes=True)
    rng = np.random.default_rng(np.random.SeedSequence([SEED_ROOT, draw]))
    assignment = _assign_strata(grouped, rng, [(TARGET_POOL, TARGET_POOL), ("pool", "pool", "test")])
    out[eligible] = rows["group"].map(assignment).to_numpy()
    return out


def check_dataset_names(df: pd.DataFrame) -> None:
    """Every dataset name must be exactly one of KNOWN_DATASETS. Matching is exact: no case folding, no
    stripping. Raises before any split or leak decision (review-09 F5)."""
    names = {v if isinstance(v, str) else repr(v) for v in df["dataset"].tolist()}
    unknown = sorted(n for n in names if n not in KNOWN_DATASETS)
    if unknown:
        raise ValueError(f"unknown dataset name(s) {unknown!r}; known names are {list(KNOWN_DATASETS)}, "
                         "matched exactly")


def _check_cross_dataset(assigned: pd.DataFrame) -> None:
    """Second line behind the group check (review-09 F7). A group that contains an ISIC 2019 row and a row of
    any target dataset is a cross-dataset duplicate. The group check catches this first in
    assert_no_leakage, because source and target split names never coincide. This function is called on
    its own by a test, so the branch is still exercised if the group check changes."""
    sets = assigned.groupby("group")["dataset"].agg(lambda s: set(s))
    crossing = [g for g, ds in sets.items() if SOURCE_DATASET in ds and (ds - {SOURCE_DATASET})]
    if crossing:
        raise LeakageError(
            f"cross-dataset duplicate: {len(crossing)} groups span ISIC 2019 and a target, e.g. {crossing[0]!r}")


def assert_no_leakage(splits: pd.DataFrame) -> None:
    """Raise LeakageError on any leak. `splits` needs dataset, image_id, lesion_id, patient_id, group, split.

    ISIC 2019 patients are exempt from the patient check only (decision 09, ruling 6). Their lesions and
    duplicate clusters are still checked, and `isic_patient_span` reports them.
    The cross-dataset branch (`_check_cross_dataset`) is a second line behind the group check, which already
    rejects a group in two splits.
    Dataset names are checked first, exactly (review-09 F5).
    """
    needed = ("dataset", "image_id", "lesion_id", "patient_id", "group", "split")
    missing = [c for c in needed if c not in splits.columns]
    if missing:
        raise ValueError(f"assert_no_leakage: missing columns {missing}")
    check_dataset_names(splits)
    df = splits
    ddi = df[df["dataset"] == DDI]
    outside = ddi[ddi["split"].map(lambda s: _missing(s) or s != "test").astype(bool)]
    if len(outside):
        raise LeakageError(f"DDI outside test in {len(outside)} rows (DDI is test only)")

    assigned = df[df["split"].map(lambda s: not _missing(s)).astype(bool)].copy()
    side = np.where(assigned["dataset"] == SOURCE_DATASET, "source", "target")
    assigned["sid"] = [f"{a}:{b}" for a, b in zip(side, assigned["split"], strict=True)]

    checks = [("lesion_id", "lesion", assigned), ("group", "duplicate cluster", assigned)]
    checks.append(("patient_id", "patient", assigned[assigned["dataset"] != SOURCE_DATASET]))
    for column, label, frame in checks:
        present = frame[frame[column].map(lambda v: not _missing(v)).astype(bool)]
        spread = present.groupby(column)["sid"].nunique()
        bad = spread[spread > 1]
        if len(bad):
            raise LeakageError(f"{label} in two splits: {len(bad)} cases, e.g. {bad.index[0]!r}")

    _check_cross_dataset(assigned)


def isic_patient_span(splits: pd.DataFrame) -> dict:
    """ISIC 2019 patients (decision 09, ruling 6): how many span two or more splits. Counts only."""
    isic = splits[(splits["dataset"] == SOURCE_DATASET) & splits["split"].map(lambda s: not _missing(s)).astype(bool)]
    isic = isic[isic["patient_id"].map(lambda v: not _missing(v)).astype(bool)]
    if isic.empty:
        return {"isic_patients": 0, "isic_patients_spanning_splits": 0,
                "isic_patients_with_more_than_one_lesion": 0}
    spread = isic.groupby("patient_id")["split"].nunique()
    lesions = isic.groupby("patient_id")["lesion_id"].nunique()
    return {
        "isic_patients": int(len(spread)),
        "isic_patients_spanning_splits": int((spread > 1).sum()),
        "isic_patients_with_more_than_one_lesion": int((lesions > 1).sum()),
    }


def canonical_csv(df: pd.DataFrame) -> bytes:
    """Canonical bytes for a split: canonical columns present in df, sorted by (dataset, image_id), LF, no index."""
    cols = [c for c in CANON_COLUMNS if c in df.columns]
    out = df[cols].copy()
    if "dataset" in out.columns and "image_id" in out.columns:
        out = out.sort_values(["dataset", "image_id"], kind="stable")
    buf = io.StringIO()
    out.to_csv(buf, index=False, lineterminator="\n", na_rep="")
    return buf.getvalue().encode("utf-8")


def _cluster_counts(rows: pd.DataFrame) -> dict[str, int]:
    """Distinct duplicate clusters per cancer type (ruling 4: one photograph filed under two IDs counts once)."""
    return {c: int(rows[rows["subtype"] == c]["cluster_id"].nunique()) for c in CANCERS}


def calibration_counts(df: pd.DataFrame, source: pd.Series) -> dict[str, int]:
    """Confirmed duplicate clusters per cancer type in the ISIC calibration split (the D6 gate counts)."""
    calib = df[(source == "calib") & df["confirmed"].astype(bool) & df["subtype"].isin(CANCERS)]
    return _cluster_counts(calib)


def h1_counts(df: pd.DataFrame) -> dict:
    """H1 confirmed MILK10k training cancers (MEL, BCC, SCC), before and after verified matches (plan 6.1).

    before: a lesion is removed if its lesion ID is one of the ISIC 2019 lesion IDs (the T9.2 rule);
            counted by lesion ID.
    after:  a row is removed if its duplicate cluster contains any ISIC 2019 image (lesion IDs and verified
            pHash pairs together); counted by duplicate cluster and by lesion ID.
    """
    isic = df[df["dataset"] == SOURCE_DATASET]
    isic_lesions = set(isic["lesion_id"].dropna())
    isic_clusters = set(isic["cluster_id"])
    milk = df[(df["dataset"] == "milk10k") & (df["usable_for"] == "all") & df["confirmed"].astype(bool)
              & df["subtype"].isin(CANCERS)]

    def tally(rows: pd.DataFrame, key: str) -> dict:
        out = {c: int(rows[rows["subtype"] == c][key].nunique()) for c in CANCERS}
        out["total"] = int(sum(out[c] for c in CANCERS))
        return out

    before_rows = milk[~milk["lesion_id"].isin(isic_lesions)]
    after_rows = milk[~milk["cluster_id"].isin(isic_clusters)]
    return {
        "before": tally(before_rows, "lesion_id"),
        "after_lesions": tally(after_rows, "lesion_id"),
        "after_clusters": tally(after_rows, "cluster_id"),
        "removed_by_verified_matches_only_lesions": int(
            len(set(before_rows["lesion_id"]) - set(after_rows["lesion_id"]))),
    }


# ---- study flow, cancer mix and the cluster build -------------------------------------------

N_DRAWS = 200
TARGET_BUILD = ("milk10k", "padufes20")


def _load_isic_api(raw_root: Path, collection: str) -> pd.DataFrame:
    """ISIC Archive API pages for one collection (the diagnosis source, Task 7). One row per image."""
    rows = []
    for page in sorted((raw_root / "isic_api" / f"collection_{collection}").glob("page_*.json")):
        for item in json.loads(page.read_text(encoding="utf-8"))["results"]:
            clin = item["metadata"].get("clinical", {})
            rows.append({
                "isic_id": item["isic_id"],
                "image_type": item["metadata"].get("acquisition", {}).get("image_type"),
                "lesion_id": clin.get("lesion_id"),
                "patient_id": clin.get("patient_id"),
                "diagnosis_1": clin.get("diagnosis_1"),
                "diagnosis_2": clin.get("diagnosis_2"),
                "diagnosis_3": clin.get("diagnosis_3"),
                "diagnosis_confirm_type": clin.get("diagnosis_confirm_type"),
            })
    return pd.DataFrame(rows)


def load_labelled(raw_root: Path) -> pd.DataFrame:
    """Harmonised rows (Task 8) for ISIC 2019, MILK10k training and PAD-UFES-20."""
    import zipfile

    from triage.data.labels import harmonise

    isic = harmonise("isic2019", _load_isic_api(raw_root, "65"))
    truth = _load_isic_api(raw_root, "425").drop(columns=["image_type"])
    meta = pd.read_csv(raw_root / "milk10k" / "MILK10k_Training_Metadata.csv", dtype=str)
    meta = meta[["isic_id", "image_type", "skin_tone_class"]]
    joined = truth.merge(meta, on="isic_id", how="inner", validate="one_to_one")
    if len(joined) != 10480:
        raise ValueError(f"expected 10,480 MILK10k training images, got {len(joined)}")
    milk = harmonise("milk10k", joined.drop(columns=["patient_id"]))
    with zipfile.ZipFile(raw_root / "padufes20" / "zr7vgbcyr2-1.zip") as archive:
        with archive.open("metadata.csv") as handle:
            pad_raw = pd.read_csv(handle, dtype=str, keep_default_na=False)
    pad = harmonise("padufes20", pad_raw)
    return pd.concat([isic, milk, pad], ignore_index=True)


def load_all(raw_root: Path, hashes_csv: Path) -> pd.DataFrame:
    """Labelled rows joined to their pHash, plus the unlabelled MILK10k test images (hash only)."""
    from triage.data.dedupe import read_hash_table

    labelled = load_labelled(raw_root)
    hashes = read_hash_table(hashes_csv)
    lab_keys = labelled[["dataset", "image_id"]]
    hashed_labelled = hashes.merge(lab_keys, on=["dataset", "image_id"], how="inner")
    if len(hashed_labelled) != len(labelled):
        raise ValueError(f"hash table misses {len(labelled) - len(hashed_labelled)} labelled rows")
    joined = labelled.merge(hashes[["dataset", "image_id", "phash"]], on=["dataset", "image_id"],
                            how="left", validate="one_to_one")
    if joined["phash"].isna().any():
        raise ValueError("a labelled row has no pHash")
    unlabelled = hashes[(hashes["archive"] == "test") & (hashes["dataset"] == "milk10k")]
    extra = unlabelled[["dataset", "image_id", "phash"]].copy()
    extra["usable_for"] = "unlabelled"
    return pd.concat([joined, extra], ignore_index=True)


def study_flow(df: pd.DataFrame) -> pd.DataFrame:
    """F1: who is in the study, with every exclusion. Counts only; no identifiers."""
    rows = []
    for dataset, sub in df.groupby("dataset", sort=True):
        def add(step: str, part: pd.DataFrame) -> None:
            rows.append({"dataset": dataset, "step": step, "images": len(part),
                         "lesions": int(part["lesion_id"].nunique()),
                         "clusters": int(part["cluster_id"].nunique())})

        add("rows hashed (all images in the archive)", sub)
        for reason, part in sub[sub["usable_for"] == "excluded"].groupby("exclude_reason", dropna=False):
            add(f"excluded: {reason}", part)
        add("usable: all (cancers and non-cancers)", sub[sub["usable_for"] == "all"])
        add("usable: train only (actinic keratosis)", sub[sub["usable_for"] == "train_only"])
        add("unlabelled, no split (test images without labels)", sub[sub["usable_for"] == "unlabelled"])
        usable = sub[sub["usable_for"].isin(USABLE)]
        for name in ("train", "calib", "test"):
            if dataset == SOURCE_DATASET:
                add(f"source split: {name}", usable[usable["split_source"] == name])
        for name in ("pool", "test"):
            if dataset != SOURCE_DATASET:
                add(f"target draw 0: {name}", usable[usable["split_target0"] == name])
        if dataset != SOURCE_DATASET:
            shared = usable[usable["split_target0"].isna() & usable["shared_with_isic"]]
            add("unsplit: group shares a duplicate cluster with ISIC 2019", shared)
    return pd.DataFrame(rows)


def cancer_mix(df: pd.DataFrame) -> pd.DataFrame:
    """F2: cancer mix by dataset, confirmed or not (usable rows only). Counts only."""
    usable = df[df["usable_for"].isin(USABLE)]
    rows = []
    for (dataset, subtype), sub in usable.groupby(["dataset", "subtype"], sort=True):
        rows.append({
            "dataset": dataset, "subtype": subtype,
            "images": len(sub),
            "lesions": int(sub["lesion_id"].nunique()),
            "clusters": int(sub["cluster_id"].nunique()),
            "confirmed_clusters": int(sub[sub["confirmed"].astype(bool)]["cluster_id"].nunique()),
        })
    return pd.DataFrame(rows)


def _draw_lines(df: pd.DataFrame, dataset: str, draw_split) -> list[str]:
    lines = []
    for d in range(N_DRAWS):
        split = draw_split(d)
        sub = df.assign(split=split)
        sub = sub[(sub["dataset"] == dataset) & sub["split"].notna()]
        digest = sha256_bytes(canonical_csv(sub))
        lines.append(f"{digest}  {dataset}/draw_{d:03d}")
    return lines


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare_split_inputs(raw_root: Path, hashes_csv: Path, evidence_csv: Path, seed: int):
    """The frame, the ISIC source split and target draw 0, computed as the build computes them.
    Used by the real F3 test, which compares the bytes with the committed sha256 (review-09 F3)."""
    raw = load_all(raw_root, hashes_csv)
    evidence = read_evidence(evidence_csv)
    df, _ = mark_contradictions(assign_groups(raw, evidence), evidence)
    isic = df["dataset"] == SOURCE_DATASET
    source = make_source_split(df[isic], seed).reindex(df.index)
    target0 = make_target_split(df, 0)
    return df, source, target0


def split_file_bytes(df: pd.DataFrame, source: pd.Series, target0: pd.Series, seed: int) -> dict[str, bytes]:
    """Canonical bytes of the three split files the registry commits (ISIC source; MILK10k and PAD draw 0)."""
    isic_out = df.assign(split=source)[df["dataset"] == SOURCE_DATASET]
    isic_out = isic_out[isic_out["split"].notna()]
    out = {f"isic2019_source_seed{seed}.csv": canonical_csv(isic_out)}
    for dataset in TARGET_BUILD:
        sub = df.assign(split=target0)
        sub = sub[(sub["dataset"] == dataset) & sub["split"].notna()]
        out[f"{dataset}_target_draw0.csv"] = canonical_csv(sub)
    return out


def build(raw_root: Path, hashes_csv: Path, evidence_csv: Path, out_dir: Path, seed: int) -> dict:
    """Build every split file, count table and draw hash into out_dir. Returns the report dictionary."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = load_all(raw_root, hashes_csv)
    evidence = read_evidence(evidence_csv)
    df0 = assign_groups(raw, evidence)
    df, contradictions = mark_contradictions(df0, evidence)

    report: dict = {"seed": seed, "rows": int(len(df)), "groups": int(df["group"].nunique())}
    report["evidence"] = {
        "file_sha256": sha256_bytes(Path(evidence_csv).read_bytes()),
        "rows": int(len(evidence)),
        "verified": verified_summary(df0, evidence),
        "cross_lesion_sweep": evidence_sweep(df0, evidence),
    }
    # images_excluded counts the final exclusions (pairs and components, decision 09 review-09 F-chain).
    # It is not a pair union, so no new key is added to build_report.json.
    flagged = df[df["exclude_reason"] == CONTRADICTORY]
    report["contradictory_duplicates"] = {
        "pairs": int(len(contradictions)),
        "images_excluded": int(len(flagged)),
        "pairs_pixel_identical": int(contradictions["pixel_identical"].sum()) if len(contradictions) else 0,
        "by_dataset": {},
    }
    for ds in sorted(set(flagged["dataset"])):
        mask = ((contradictions["dataset_a"] == ds) | (contradictions["dataset_b"] == ds)) if len(contradictions) \
            else pd.Series([], dtype=bool)
        report["contradictory_duplicates"]["by_dataset"][ds] = {
            "pairs": int(mask.sum()),
            "images_excluded": int((flagged["dataset"] == ds).sum()),
        }
    report["excluded_by_reason"] = {
        f"{d}:{r}": int(n) for (d, r), n in df[df["usable_for"] == "excluded"]
        .groupby(["dataset", "exclude_reason"], dropna=False).size().items()
    }

    isic_rows = df[df["dataset"] == SOURCE_DATASET]
    source = make_source_split(isic_rows, seed).reindex(df.index)
    isic_groups = set(df.loc[df["dataset"] == SOURCE_DATASET, "group"])
    target0 = make_target_split(df, 0)
    df = df.assign(split_source=source, split_target0=target0,
                   shared_with_isic=df["group"].isin(isic_groups))
    combined0 = df.assign(split=source.where(df["dataset"] == SOURCE_DATASET, target0))
    assert_no_leakage(combined0)

    report["duplicate_clusters"] = {
        "clusters": int(df["cluster_id"].nunique()),
        "clusters_with_more_than_one_image": int((df.groupby("cluster_id").size() > 1).sum()),
        "clusters_spanning_datasets": int(df.groupby("cluster_id")["dataset"].nunique().gt(1).sum()),
    }
    group_sizes = df.groupby("group").size()
    report["groups"] = {"largest": int(group_sizes.max()),
                        "size_histogram": {int(k): int(v) for k, v in group_sizes.value_counts().sort_index().items()}}
    report["source_split_counts"] = {k: int(v) for k, v in source.value_counts().items()}
    report["isic_patients"] = isic_patient_span(combined0)
    h1 = h1_counts(df)
    report["h1_cancers_milk10k_confirmed"] = h1
    if {k: h1["before"][k] for k in H1_EXPECTED} != H1_EXPECTED:
        raise ValueError(f"H1 before verified matches is {h1['before']}, expected {H1_EXPECTED} (plan T9.2)")
    calib = calibration_counts(df, source)
    report["calibration_confirmed_clusters"] = calib
    report["gate_scc_at_least_30"] = calib["SCC"] >= SCC_GATE

    written: dict[str, str] = {}

    def write(name: str, data: bytes) -> None:
        path = out_dir / name
        tmp = out_dir / (name + ".part")
        tmp.write_bytes(data)
        tmp.replace(path)
        written[name] = sha256_bytes(data)

    for name, data in split_file_bytes(df, source, target0, seed).items():
        write(name, data)

    draw_lines: list[str] = []
    for dataset in TARGET_BUILD:
        cache: dict[int, pd.Series] = {}

        def draw_split(d: int, _cache=cache) -> pd.Series:
            if d not in _cache:
                _cache[d] = make_target_split(df, d)
            return _cache[d]

        draw_lines.extend(_draw_lines(df, dataset, draw_split))
        for d in range(N_DRAWS):
            combined = df.assign(split=source.where(df["dataset"] == SOURCE_DATASET, draw_split(d)))
            assert_no_leakage(combined)
    write("target_draws.sha256", ("\n".join(draw_lines) + "\n").encode("utf-8"))

    write("f1_study_flow.csv", study_flow(df).to_csv(index=False, lineterminator="\n").encode("utf-8"))
    write("f2_cancer_mix.csv", cancer_mix(df).to_csv(index=False, lineterminator="\n").encode("utf-8"))
    report["files_sha256"] = written
    (out_dir / "build_report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    import argparse

    from triage.config import load_study

    parser = argparse.ArgumentParser(prog="triage.data.splits")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_build = sub.add_parser("build")
    p_build.add_argument("--raw-root", required=True)
    p_build.add_argument("--hashes", required=True)
    p_build.add_argument("--evidence", required=True)
    p_build.add_argument("--out-dir", required=True)
    p_build.add_argument("--seed", type=int, default=None, help="default: seeds[0] from configs/study.yaml")
    args = parser.parse_args(argv)
    seed = args.seed if args.seed is not None else load_study().seeds[0]
    report = build(Path(args.raw_root), Path(args.hashes), Path(args.evidence), Path(args.out_dir), seed)
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
