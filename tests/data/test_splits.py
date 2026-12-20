"""Task 9 tests: duplicates, splits and leak checks (plan Task 9, decisions 07 and 08).

T9.1 lesion stays in one split; T9.2 (real) MILK/ISIC lesion overlap and the H1 cancer count;
T9.3 resaved JPEG is found; T9.4 planted leaks raise; T9.5 DDI outside test raises;
T9.6 same seed gives the same bytes. Synthetic frames only, except the `real` test.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image

from triage.data import dedupe, splits
from triage.data.dedupe import HAMMING_THRESHOLD, find_duplicates, hamming, near_pairs, phash_bytes
from triage.data.labels import harmonise
from triage.data.splits import (
    LeakageError,
    assert_no_leakage,
    assign_groups,
    canonical_csv,
    make_source_split,
    make_target_split,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SPLITS_DIR = REPO_ROOT / "registry" / "splits"


# ---- synthetic helpers -------------------------------------------------------------------

def _distinct_hash(key: str) -> int:
    """A deterministic 64-bit value. Two different keys are about 32 bits apart on average."""
    return int(hashlib.sha256(key.encode()).hexdigest()[:16], 16)


def _img(
    image_id: str,
    *,
    dataset: str = "isic2019",
    lesion: str | None = None,
    patient: str | None = None,
    subtype: str = "NONE",
    confirmed: bool = False,
    usable: str = "all",
    phash: int | None = None,
) -> dict:
    return {
        "dataset": dataset,
        "image_id": image_id,
        "lesion_id": lesion if lesion is not None else image_id,
        "patient_id": patient,
        "subtype": subtype,
        "confirmed": confirmed,
        "usable_for": usable,
        "phash": _distinct_hash(image_id) if phash is None else int(phash),
    }


def _frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def _sf(rows: list[dict]) -> pd.DataFrame:
    """A split frame for assert_no_leakage: dataset, image_id, lesion_id, patient_id, group, split."""
    base = {"lesion_id": None, "patient_id": None, "group": None, "split": None}
    return pd.DataFrame([{**base, **r} for r in rows])


def _photo(seed: int, size: tuple[int, int] = (640, 480)) -> Image.Image:
    rng = np.random.default_rng(seed)
    coarse = rng.integers(0, 256, (size[1] // 32, size[0] // 32, 3), dtype=np.uint8)
    return Image.fromarray(coarse).resize(size, Image.Resampling.BICUBIC)


# ---- T9.1 -----------------------------------------------------------------------------

def test_t9_1_lesion_with_three_photos_stays_in_one_split() -> None:
    rows = [_img(f"ISIC_L{i}", lesion="LES1", subtype="MEL", confirmed=True) for i in range(3)]
    rows += [_img(f"ISIC_N{i}", subtype="NONE") for i in range(300)]
    df = assign_groups(_frame(rows))
    split = make_source_split(df, seed=0)
    lesion_rows = df["lesion_id"] == "LES1"
    assert split[lesion_rows].notna().all()
    assert split[lesion_rows].nunique() == 1


def test_t9_1_target_lesion_with_three_photos_stays_in_one_split() -> None:
    rows = [_img(f"MIL_{i}", dataset="milk10k", lesion="IL_1", subtype="BCC", confirmed=True) for i in range(3)]
    rows += [_img(f"MIL_N{i}", dataset="milk10k", subtype="NONE") for i in range(200)]
    df = assign_groups(_frame(rows))
    split = make_target_split(df, draw=0)
    lesion_rows = df["lesion_id"] == "IL_1"
    assert split[lesion_rows].notna().all()
    assert split[lesion_rows].nunique() == 1


def test_source_split_is_70_15_15_by_lesion_and_stratified() -> None:
    rows = [_img(f"ISIC_M{i}", subtype="MEL", confirmed=True) for i in range(400)]
    rows += [_img(f"ISIC_B{i}", subtype="NONE") for i in range(400)]
    df = assign_groups(_frame(rows))
    split = make_source_split(df, seed=0)
    for subtype in ("MEL", "NONE"):
        sub = split[df["subtype"] == subtype]
        fractions = sub.value_counts(normalize=True)
        assert abs(fractions["train"] - 0.70) < 0.01
        assert abs(fractions["calib"] - 0.15) < 0.01
        assert abs(fractions["test"] - 0.15) < 0.01


def test_source_split_includes_ak_and_leaves_excluded_rows_unsplit() -> None:
    rows = [_img(f"ISIC_A{i}", subtype="AK", usable="train_only") for i in range(20)]
    rows += [_img("ISIC_X1", subtype="NONE", usable="excluded")]
    df = assign_groups(_frame(rows))
    split = make_source_split(df, seed=0)
    assert len(split) == len(df)
    assert split[df["usable_for"] == "train_only"].notna().all()
    assert split[df["usable_for"] == "excluded"].isna().all()


def test_source_group_with_conflicting_subtypes_raises_and_counts() -> None:
    same = _distinct_hash("same photo")
    rows = [_img("ISIC_C1", subtype="MEL", confirmed=True, phash=same),
            _img("ISIC_C2", subtype="NONE", phash=same)]
    df = assign_groups(_frame(rows))
    with pytest.raises(ValueError, match="conflicting subtypes"):
        make_source_split(df, seed=0)


# ---- T9.3 and false-match rate -------------------------------------------------------------

def test_t9_3_resaved_smaller_jpeg_is_found() -> None:
    original = _photo(1)
    full = io.BytesIO()
    original.save(full, format="JPEG", quality=95)
    small = io.BytesIO()
    original.resize((320, 240), Image.Resampling.LANCZOS).save(small, format="JPEG", quality=60)
    d = hamming(phash_bytes(full.getvalue()), phash_bytes(small.getvalue()))
    assert d <= HAMMING_THRESHOLD, f"resaved JPEG is {d} bits away, threshold {HAMMING_THRESHOLD}"

    rows = [_img("ISIC_FULL", phash=phash_bytes(full.getvalue())),
            _img("ISIC_SMALL", phash=phash_bytes(small.getvalue()))]
    clusters = find_duplicates(_frame(rows))
    assert clusters["cluster_id"].nunique() == 1


def test_false_match_rate_on_distinct_images_is_zero_at_threshold() -> None:
    # 200 distinct synthetic photos: 19,900 pairs. The threshold must give no false match.
    hashes = np.array([phash_bytes(_jpeg_bytes(_photo(seed, (256, 192)))) for seed in range(200)],
                      dtype=np.uint64)
    pairs = near_pairs(hashes, HAMMING_THRESHOLD)
    assert len(pairs) == 0, f"{len(pairs)} distinct pairs within threshold {HAMMING_THRESHOLD}"
    assert len(hashes) * (len(hashes) - 1) // 2 == 19900


def _jpeg_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def test_components_merge_only_linked_nodes() -> None:
    labels = dedupe.components(5, np.array([[0, 1], [1, 2], [3, 4]]))
    assert labels[0] == labels[1] == labels[2]
    assert labels[3] == labels[4]
    assert labels[0] != labels[3]


# ---- T9.4 planted leaks --------------------------------------------------------------------

def _leak_frames() -> dict[str, pd.DataFrame]:
    return {
        "lesion": _sf([
            {"dataset": "isic2019", "image_id": "A", "lesion_id": "L1", "group": "G1", "split": "train"},
            {"dataset": "isic2019", "image_id": "B", "lesion_id": "L1", "group": "G2", "split": "test"},
        ]),
        "patient": _sf([
            {"dataset": "padufes20", "image_id": "P1", "patient_id": "PAT_9", "group": "G1", "split": "pool"},
            {"dataset": "padufes20", "image_id": "P2", "patient_id": "PAT_9", "group": "G2", "split": "test"},
        ]),
        "duplicate": _sf([
            {"dataset": "isic2019", "image_id": "D1", "lesion_id": "L5", "group": "G7", "split": "train"},
            {"dataset": "isic2019", "image_id": "D2", "lesion_id": "L6", "group": "G7", "split": "calib"},
        ]),
        "cross_dataset": _sf([
            {"dataset": "isic2019", "image_id": "X1", "lesion_id": "L8", "group": "G9", "split": "train"},
            {"dataset": "milk10k", "image_id": "X2", "lesion_id": "L9", "group": "G9", "split": "test"},
        ]),
    }


@pytest.mark.parametrize("kind", ["lesion", "patient", "duplicate", "cross_dataset"])
def test_t9_4_planted_leak_raises(kind: str) -> None:
    with pytest.raises(LeakageError):
        assert_no_leakage(_leak_frames()[kind])


def test_clean_split_frame_passes_leak_check() -> None:
    clean = _sf([
        {"dataset": "isic2019", "image_id": "A", "lesion_id": "L1", "group": "G1", "split": "train"},
        {"dataset": "isic2019", "image_id": "B", "lesion_id": "L2", "group": "G2", "split": "test"},
        {"dataset": "milk10k", "image_id": "C", "lesion_id": "L3", "group": "G3", "split": "pool"},
        {"dataset": "milk10k", "image_id": "D", "lesion_id": "L4", "group": "G4", "split": "test"},
        {"dataset": "isic2019", "image_id": "E", "lesion_id": "L5", "group": "G5", "split": None},
    ])
    assert_no_leakage(clean)


# ---- T9.5 DDI ------------------------------------------------------------------------------

@pytest.mark.parametrize("split", ["pool", "calib", "train", None])
def test_t9_5_ddi_outside_test_raises(split: str | None) -> None:
    frame = _sf([{"dataset": "ddi", "image_id": "DDI_1", "lesion_id": "DL1", "group": "G1", "split": split}])
    with pytest.raises(LeakageError):
        assert_no_leakage(frame)


def test_t9_5_ddi_in_test_passes() -> None:
    frame = _sf([{"dataset": "ddi", "image_id": "DDI_1", "lesion_id": "DL1", "group": "G1", "split": "test"}])
    assert_no_leakage(frame)


def test_t9_5_make_target_split_never_splits_ddi() -> None:
    df = assign_groups(_frame([_img("DDI_1", dataset="ddi", subtype="MEL", confirmed=True)]))
    with pytest.raises(LeakageError):
        make_target_split(df, draw=0)


# ---- PAD by patient; Fitzpatrick by duplicate cluster; target split ------------------------

def test_pad_patient_with_two_lesions_stays_in_one_split() -> None:
    rows = [
        _img("PAT_1_1_1.png", dataset="padufes20", lesion="PAT_1|1", patient="PAT_1", subtype="BCC", confirmed=True),
        _img("PAT_1_2_1.png", dataset="padufes20", lesion="PAT_1|2", patient="PAT_1", subtype="NONE"),
    ]
    rows += [_img(f"PAT_{i}_1_1.png", dataset="padufes20", lesion=f"PAT_{i}|1", patient=f"PAT_{i}",
                  subtype="NONE") for i in range(2, 80)]
    df = assign_groups(_frame(rows))
    split = make_target_split(df, draw=0)
    patient_rows = df["patient_id"] == "PAT_1"
    assert split[patient_rows].nunique() == 1


def test_fitzpatrick_duplicate_cluster_stays_in_one_split() -> None:
    same = _distinct_hash("fitz duplicate")
    rows = [_img("md5_a", dataset="fitzpatrick17k", subtype="MEL", phash=same),
            _img("md5_b", dataset="fitzpatrick17k", subtype="MEL", phash=same)]
    rows += [_img(f"md5_n{i}", dataset="fitzpatrick17k", subtype="NONE") for i in range(100)]
    df = assign_groups(_frame(rows))
    split = make_target_split(df, draw=0)
    assert split[df["image_id"].isin(["md5_a", "md5_b"])].nunique() == 1


def test_target_split_is_about_half_and_differs_by_draw() -> None:
    rows = [_img(f"MIL_{i}", dataset="milk10k", subtype="BCC" if i % 2 else "NONE",
                 confirmed=bool(i % 2)) for i in range(600)]
    df = assign_groups(_frame(rows))
    d0 = make_target_split(df, draw=0)
    assert set(d0.dropna().unique()) == {"pool", "test"}
    assert abs((d0 == "pool").mean() - 0.5) < 0.05
    assert canonical_csv(df.assign(split=d0)) == canonical_csv(df.assign(split=make_target_split(df, draw=0)))
    assert canonical_csv(df.assign(split=d0)) != canonical_csv(df.assign(split=make_target_split(df, draw=1)))


def test_target_row_sharing_a_cluster_with_isic_is_unsplit_and_passes_leak_check() -> None:
    shared = _distinct_hash("shared photo")
    rows = [_img("ISIC_S", subtype="MEL", confirmed=True, lesion="IL_7", phash=shared),
            _img("IL_7_img", dataset="milk10k", subtype="MEL", confirmed=True, lesion="IL_7", phash=shared)]
    rows += [_img(f"MIL_{i}", dataset="milk10k", subtype="NONE") for i in range(60)]
    rows += [_img(f"ISIC_{i}", subtype="NONE") for i in range(60)]
    df = assign_groups(_frame(rows))
    target = make_target_split(df, draw=0)
    assert target[df["image_id"] == "IL_7_img"].isna().all()
    source = make_source_split(df[df["dataset"] == "isic2019"], seed=0).reindex(df.index)
    assert_no_leakage(_combined(df, source, target))


def _combined(df: pd.DataFrame, source: pd.Series, target: pd.Series) -> pd.DataFrame:
    """One split frame: ISIC rows take the source split, target rows the target split."""
    split = source.where(df["dataset"] == "isic2019", target)
    out = df.assign(split=split)
    return out[out["split"].notna()][["dataset", "image_id", "lesion_id", "patient_id", "group", "split"]]


# ---- T9.6 seed determinism (in-process part; the two-run cluster check is in the report)

def test_t9_6_same_seed_gives_same_bytes_and_other_seed_differs() -> None:
    rows = [_img(f"ISIC_{i}", subtype="MEL" if i % 5 == 0 else "NONE", confirmed=i % 5 == 0)
            for i in range(500)]
    df = assign_groups(_frame(rows))
    first = canonical_csv(df.assign(split=make_source_split(df, seed=0)))
    again = canonical_csv(df.assign(split=make_source_split(df, seed=0)))
    other = canonical_csv(df.assign(split=make_source_split(df, seed=1)))
    assert hashlib.sha256(first).hexdigest() == hashlib.sha256(again).hexdigest()
    assert first != other


# ---- T9.2 (real, cluster only) --------------------------------------------------------------

RAW = Path(os.environ.get("TRIAGE_RAW", f"/scratch/{os.environ.get('USER', '')}/triage/raw"))


def _api_frame(collection: str) -> pd.DataFrame:
    rows = []
    for page in sorted((RAW / "isic_api" / f"collection_{collection}").glob("page_*.json")):
        for item in json.loads(page.read_text())["results"]:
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


def _milk_real() -> pd.DataFrame:
    truth = _api_frame("425").drop(columns=["image_type"])
    meta = pd.read_csv(RAW / "milk10k" / "MILK10k_Training_Metadata.csv", dtype=str)
    meta = meta[["isic_id", "image_type", "skin_tone_class"]]
    joined = truth.merge(meta, on="isic_id", how="inner", validate="one_to_one")
    assert len(joined) == 10480
    return joined.drop(columns=["patient_id"])


@pytest.mark.real
def test_t9_2_real_milk_lesions_shared_with_isic_leave_h1() -> None:
    isic = harmonise("isic2019", _api_frame("65"))
    milk = harmonise("milk10k", _milk_real())
    shared = set(milk["lesion_id"]) & set(isic["lesion_id"])
    assert len(shared) == 859, f"expected 859 shared MILK10k lesion IDs, got {len(shared)}"
    cancers = milk[(milk["usable_for"] == "all") & milk["confirmed"] & milk["subtype"].isin(["MEL", "BCC", "SCC"])]
    h1 = cancers[~cancers["lesion_id"].isin(shared)].drop_duplicates("lesion_id")
    counts = h1["subtype"].value_counts().to_dict()
    assert int(len(h1)) == 3292, f"expected 3,292 confirmed cancers, got {len(h1)}"
    assert counts == {"MEL": 216, "BCC": 2427, "SCC": 649}, counts


# ---- the committed split files (CI; runs on the real split files once built) -----------------

def test_registry_split_files_pass_leak_check_and_size_limit() -> None:
    names = ["isic2019_source_seed0.csv", "milk10k_target_draw0.csv", "padufes20_target_draw0.csv"]
    frames = []
    for name in names:
        path = SPLITS_DIR / name
        assert path.exists(), f"missing split file {name}"
        assert path.stat().st_size < 5 * 1024 * 1024, f"{name} is over 5 MB"
        frames.append(pd.read_csv(path, dtype=str, keep_default_na=False).replace("", None))
    combined = pd.concat(frames, ignore_index=True)
    assert not combined["dataset"].isin(["ddi", "midas"]).any(), "DDI or MIDAS rows in a committed split"
    assert_no_leakage(combined)


def test_registry_sha256sums_match_files() -> None:
    sums = (SPLITS_DIR / "SHA256SUMS.txt").read_text(encoding="utf-8").split("\n")
    entries = [line.split("  ", 1) for line in sums if line.strip()]
    assert entries, "SHA256SUMS.txt is empty"
    for digest, name in entries:
        actual = hashlib.sha256((SPLITS_DIR / name).read_bytes()).hexdigest()
        assert actual == digest, f"{name}: recorded {digest}, file {actual}"
