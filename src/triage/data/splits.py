"""Source and target splits, and the leakage check (plan Task 9; decisions 07 and 08).

Units. Every row gets a `group`: the connected component of duplicate clusters (lesion IDs and pHash
matches, from `dedupe.find_duplicates`), joined further by shared patient_id for PAD-UFES-20 (decision
07). A group is never split. Lesions, patients and duplicate clusters therefore never cross a split.

Source split (ISIC 2019): 70 / 15 / 15 by group, stratified by (subtype, confirmed), seed from
`configs/study.yaml` (seeds[0] = 0). Usable rows only; excluded rows get no split.

Target split (MILK10k, PAD-UFES-20, Fitzpatrick17k, MIDAS): 50 pool / 50 test by group, stratified by
(subtype set, confirmed), SeedSequence([20261220, draw]) (decision 08). A target group that shares a
duplicate cluster with any ISIC 2019 row is not split (it is counted in the study flow). DDI raises.

Leakage: `assert_no_leakage` raises `LeakageError` for a lesion, patient or group in two splits, a
group that spans ISIC 2019 and a target dataset, and any DDI row not in `test`.
"""

from __future__ import annotations

import io

import numpy as np
import pandas as pd

from triage.data.dedupe import components, find_duplicates

SEED_ROOT = 20261220  # decision 2026-12-20-08
SOURCE_DATASET = "isic2019"
DDI = "ddi"
PAD = "padufes20"
TARGET_DATASETS = ("milk10k", "padufes20", "fitzpatrick17k", "midas")
USABLE = ("all", "train_only")
SOURCE_CUTS = (0.70, 0.85)  # cumulative: train, calib, test
TARGET_POOL = 0.50
CANON_COLUMNS = ("dataset", "image_id", "lesion_id", "patient_id", "group", "split")
REQUIRED_COLUMNS = (
    "dataset", "image_id", "lesion_id", "patient_id", "phash", "subtype", "confirmed", "usable_for",
)


class LeakageError(ValueError):
    """A lesion, patient or duplicate cluster in two splits, a cross-dataset duplicate, or DDI outside test."""


def _missing(value) -> bool:
    return value is None or (not isinstance(value, str) and bool(pd.isna(value)))


def assign_groups(df: pd.DataFrame) -> pd.DataFrame:
    """Return df sorted by (dataset, image_id) with `cluster_id` and `group` columns added."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"assign_groups: missing columns {missing}")
    clusters = find_duplicates(df)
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
    if (df["dataset"] == DDI).any():
        raise LeakageError("DDI is test only and is never split (plan 6.1)")
    known = set(TARGET_DATASETS) | {SOURCE_DATASET}
    unknown = sorted(set(df["dataset"]) - known)
    if unknown:
        raise ValueError(f"make_target_split: unknown dataset {unknown}; map it first")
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


def assert_no_leakage(splits: pd.DataFrame) -> None:
    """Raise LeakageError on any leak. `splits` needs dataset, image_id, lesion_id, patient_id, group, split."""
    needed = ("dataset", "image_id", "lesion_id", "patient_id", "group", "split")
    missing = [c for c in needed if c not in splits.columns]
    if missing:
        raise ValueError(f"assert_no_leakage: missing columns {missing}")
    df = splits
    ddi = df[df["dataset"] == DDI]
    outside = ddi[ddi["split"].map(lambda s: _missing(s) or s != "test")]
    if len(outside):
        raise LeakageError(f"DDI outside test in {len(outside)} rows (DDI is test only)")

    assigned = df[df["split"].map(lambda s: not _missing(s))].copy()
    side = np.where(assigned["dataset"] == SOURCE_DATASET, "source", "target")
    assigned["sid"] = [f"{a}:{b}" for a, b in zip(side, assigned["split"], strict=True)]

    for column, label in (("lesion_id", "lesion"), ("patient_id", "patient"), ("group", "duplicate cluster")):
        present = assigned[assigned[column].map(lambda v: not _missing(v))]
        spread = present.groupby(column)["sid"].nunique()
        bad = spread[spread > 1]
        if len(bad):
            raise LeakageError(f"{label} in two splits: {len(bad)} cases, e.g. {bad.index[0]!r}")

    sets = assigned.groupby("group")["dataset"].agg(lambda s: set(s))
    crossing = [g for g, ds in sets.items() if SOURCE_DATASET in ds and (ds - {SOURCE_DATASET})]
    if crossing:
        raise LeakageError(f"cross-dataset duplicate: {len(crossing)} groups span ISIC 2019 and a target, e.g. {crossing[0]!r}")


def canonical_csv(df: pd.DataFrame) -> bytes:
    """Canonical bytes for a split: canonical columns present in df, sorted by (dataset, image_id), LF, no index."""
    cols = [c for c in CANON_COLUMNS if c in df.columns]
    out = df[cols].copy()
    if "dataset" in out.columns and "image_id" in out.columns:
        out = out.sort_values(["dataset", "image_id"], kind="stable")
    buf = io.StringIO()
    out.to_csv(buf, index=False, lineterminator="\n", na_rep="")
    return buf.getvalue().encode("utf-8")
