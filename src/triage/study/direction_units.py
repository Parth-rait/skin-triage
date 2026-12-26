"""PAD-UFES-20 target units for H2 (review-15 F5): clusters, lesion keys, patients and images, by cancer type.

Labels and split membership only. No score file is read. Eligible rows: rows of the registered draw-0 target split
(pool and test) with a cancer label (MEL, BCC, SCC) and biopsy confirmation (`biopsed == True`). Rows with a known
non-cancer label (ACK, NEV, SEK) are reported as not a target type; rows with a cancer label but no biopsy are reported
as not confirmed. An unknown diagnosis raises, and nothing is dropped silently.

Counts per type are counts of DISTINCT units of that type. A unit that holds two types (a duplicate cluster with two
diagnoses) is counted under each type, so the per-type sum can exceed the number of distinct units; both numbers are
reported. Shares use the per-type sum as the denominator, which is the convention of the draft (review-15 F5).

Mix term for one unit definition: sum_t (pi_t - s_t) * mr_t, with s_t the ISIC source shares and mr_t the ISIC
out-of-fold miss rates (plan 3.5 direction check, source rates at both ends).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

TYPES = ("MEL", "BCC", "SCC")
KNOWN_NON_TARGET = ("ACK", "NEV", "SEK")
ALL_LABELS = TYPES + KNOWN_NON_TARGET


def _check_inputs(meta: pd.DataFrame, split: pd.DataFrame) -> None:
    for name, frame, cols in (("metadata", meta, ("img_id", "diagnostic", "biopsed", "patient_id", "lesion_id")),
                              ("split", split, ("image_id", "split", "cluster_id", "patient_id", "lesion_id"))):
        missing = [c for c in cols if c not in frame.columns]
        if missing:
            raise ValueError(f"{name} is missing columns {missing}")
    bad_labels = sorted(set(meta["diagnostic"].astype(str)) - set(ALL_LABELS))
    if bad_labels:
        raise ValueError(f"unknown diagnosis labels {bad_labels}; nothing is dropped silently")
    bad_flags = sorted(set(meta["biopsed"].astype(str)) - {"True", "False"})
    if bad_flags:
        raise ValueError(f"unknown biopsy flags {bad_flags}")
    if meta["img_id"].duplicated().any():
        raise ValueError("metadata has duplicate image ids")
    if split["image_id"].duplicated().any():
        raise ValueError("split has duplicate image ids")


def _joined(meta: pd.DataFrame, split: pd.DataFrame) -> pd.DataFrame:
    joined = split.merge(meta[["img_id", "diagnostic", "biopsed", "patient_id", "lesion_id"]].rename(
        columns={"patient_id": "patient_meta", "lesion_id": "lesion_meta"}),
        left_on="image_id", right_on="img_id", how="left", validate="one_to_one")
    if joined["diagnostic"].isna().any():
        raise ValueError(f"{int(joined['diagnostic'].isna().sum())} split rows have no metadata")
    # the split's lesion_id is the composite key patient|lesion (PAD lesion key, decision 2026-12-20-07); the metadata
    # holds the bare lesion number, so the composite is rebuilt from the metadata and compared with the split
    expected = joined["patient_meta"].astype(str) + "|" + joined["lesion_meta"].astype(str)
    if (joined["patient_id"] != joined["patient_meta"]).any() or (joined["lesion_id"] != expected).any():
        raise ValueError("split patient or lesion key disagrees with the metadata")
    return joined


def unit_table(meta: pd.DataFrame, split: pd.DataFrame) -> dict:
    """Unit counts by type for the registered split, with shares and the excluded counts."""
    _check_inputs(meta, split)
    joined = _joined(meta, split)
    cancer = joined["diagnostic"].isin(TYPES)
    confirmed = joined["biopsed"].astype(str) == "True"
    eligible = joined[cancer & confirmed].copy()
    eligible["lesion_key"] = eligible["lesion_id"].astype(str)
    excluded = {"not_biopsy_confirmed": int((cancer & ~confirmed).sum()),
                "not_a_target_type": int((~cancer).sum())}

    def by_type(column: str) -> dict:
        return {t: int(eligible.loc[eligible["diagnostic"] == t, column].nunique()) for t in TYPES}

    def block(counts: dict, distinct: int, extra: dict | None = None) -> dict:
        total = sum(counts.values())
        out = {"by_type": counts, "sum_by_type": int(total), "distinct": int(distinct),
               "share": {t: (counts[t] / total if total else 0.0) for t in TYPES}}
        out.update(extra or {})
        return out

    clusters = by_type("cluster_id")
    cluster_types = eligible.groupby("cluster_id")["diagnostic"].nunique()
    lesion = by_type("lesion_key")
    patients = by_type("patient_id")
    images_counts = {t: int((eligible["diagnostic"] == t).sum()) for t in TYPES}
    return {
        "clusters": block(clusters, eligible["cluster_id"].nunique(),
                          {"multi_type_clusters": int((cluster_types > 1).sum())}),
        "lesion_keys": block(lesion, eligible["lesion_key"].nunique()),
        "patients": block(patients, eligible["patient_id"].nunique(),
                          {"patient_type_pairs": int(sum(patients.values()))}),
        "images": block(images_counts, int(eligible["image_id"].nunique())),
        "excluded": excluded,
        "split_rows": int(len(split)),
        "split_counts": {s: int((split["split"] == s).sum()) for s in sorted(split["split"].unique())},
    }


def metadata_images(meta: pd.DataFrame) -> dict:
    """Every confirmed cancer image in the metadata, by type (the brief's 1,089 counts these; no split used)."""
    bad = sorted(set(meta["diagnostic"].astype(str)) - set(ALL_LABELS))
    if bad:
        raise ValueError(f"unknown diagnosis labels {bad}; nothing is dropped silently")
    keep = meta[meta["diagnostic"].isin(TYPES) & (meta["biopsed"].astype(str) == "True")]
    return {"images_by_type": {t: int((keep["diagnostic"] == t).sum()) for t in TYPES},
            "lesion_keys_by_type": {t: int(keep.loc[keep["diagnostic"] == t, "patient_id"].astype(str).str.cat(
                keep.loc[keep["diagnostic"] == t, "lesion_id"].astype(str), sep="|").nunique()) for t in TYPES}}


def mix_term(shares: dict, s: dict, mr: dict) -> float:
    """sum_t (pi_t - s_t) * mr_t, the mix term with source rates at both ends (direction.mix_term)."""
    for name, mapping in (("shares", shares), ("s", s), ("mr", mr)):
        if set(mapping) != set(TYPES):
            raise ValueError(f"{name} must name exactly {TYPES}")
    return float(sum((shares[t] - s[t]) * mr[t] for t in TYPES))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--pad-zip", required=True, help="raw PAD-UFES-20 zip holding metadata.csv (labels only)")
    p.add_argument("--split-csv", required=True, help="registry/splits/padufes20_target_draw0.csv")
    p.add_argument("--direction-json", required=True, help="registry/results/h2_direction_dinov2_vitb14.json")
    p.add_argument("--out-json", required=True)
    args = p.parse_args(argv)
    import zipfile

    with zipfile.ZipFile(args.pad_zip) as z:
        with z.open("metadata.csv") as h:
            meta = pd.read_csv(h, dtype=str, keep_default_na=False)
    split = pd.read_csv(args.split_csv, dtype=str, keep_default_na=False)
    direction = json.loads(Path(args.direction_json).read_text(encoding="utf-8"))
    s = direction["full_train"]["mix_source"]
    mr = direction["full_train"]["mr_source"]
    table = unit_table(meta, split)
    mix = {name: mix_term(table[name]["share"], s, mr) for name in ("clusters", "lesion_keys", "patients", "images")}
    all_meta = metadata_images(meta)
    out = {"units": table, "mix_term_by_unit": mix, "source_shares": s, "source_miss_rates": mr,
           "metadata_all_confirmed": all_meta, "labels_only": True,
           "patient_composition": patient_composition(meta, split)}
    Path(args.out_json).write_text(json.dumps(out, indent=1, sort_keys=True, default=float), encoding="utf-8")
    return 0



def patient_composition(meta: pd.DataFrame, split: pd.DataFrame) -> list[dict]:
    """Per patient with at least one eligible unit: the number of distinct duplicate clusters the patient holds, by type.

    A patient with two types appears once with counts in both types. The counts sum, by type, to the cluster counts of
    `unit_table` (a cluster with two types is counted under both). Used for patient resampling (review-15 ruling 3).
    """
    _check_inputs(meta, split)
    joined = _joined(meta, split)
    eligible = joined[joined["diagnostic"].isin(TYPES) & (joined["biopsed"].astype(str) == "True")]
    out = []
    for patient, part in eligible.groupby("patient_id"):
        counts = {t: int(part.loc[part["diagnostic"] == t, "cluster_id"].nunique()) for t in TYPES}
        out.append({"patient_id": str(patient), "counts": counts})
    return sorted(out, key=lambda p: p["patient_id"])


if __name__ == "__main__":
    raise SystemExit(main())
