"""Task 9 tests: duplicates, splits and leak checks (plan Task 9, decisions 07, 08 and 09).

T9.1 lesion stays in one split; T9.2 (real) MILK/ISIC lesion overlap and the H1 cancer count;
T9.3 a resaved JPEG is found, end to end through verify_pair and find_duplicates; T9.4 planted leaks
raise, including on the committed split files; T9.5 DDI outside test raises; T9.6 same seed gives
the same bytes. Synthetic frames unless marked `real`.
"""

from __future__ import annotations

import functools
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
from triage.data.dedupe import (
    EVIDENCE_COLUMNS,
    HAMMING_THRESHOLD,
    MAX_LESIONS_PER_CLUSTER,
    SSIM_THRESHOLD,
    find_duplicates,
    grey_grid,
    hamming,
    near_pairs,
    phash_bytes,
    ssim_full,
    verify_pair,
)
from triage.data.labels import harmonise
from triage.data.splits import (
    LeakageError,
    assert_no_leakage,
    assign_groups,
    calibration_counts,
    _check_cross_dataset,
    canonical_csv,
    evidence_sweep,
    h1_counts,
    prepare_split_inputs,
    split_file_bytes,
    isic_patient_span,
    make_source_split,
    make_target_split,
    mark_contradictions,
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
        "exclude_reason": "collision" if usable == "excluded" else None,
        "phash": _distinct_hash(image_id) if phash is None else int(phash),
    }


def _frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def _evidence(df: pd.DataFrame, pairs: list[tuple]) -> pd.DataFrame:
    """Evidence rows for (dataset_a, id_a, dataset_b, id_b, ssim, pixel_identical). Hamming comes from df."""
    ph = {(r.dataset, r.image_id): int(r.phash) for r in df.itertuples()}
    rows = []
    for da, ia, db, ib, value, pixel in pairs:
        rows.append({
            "dataset_a": da, "image_id_a": ia, "dataset_b": db, "image_id_b": ib,
            "hamming": hamming(ph[(da, ia)], ph[(db, ib)]), "ssim": float(value),
            "pixel_identical": bool(pixel),
        })
    return pd.DataFrame(rows, columns=list(EVIDENCE_COLUMNS))


def _no_evidence() -> pd.DataFrame:
    return pd.DataFrame(columns=list(EVIDENCE_COLUMNS))


def _sf(rows: list[dict]) -> pd.DataFrame:
    """A split frame for assert_no_leakage: dataset, image_id, lesion_id, patient_id, group, split."""
    base = {"lesion_id": None, "patient_id": None, "group": None, "split": None}
    return pd.DataFrame([{**base, **r} for r in rows])


def _photo(seed: int, size: tuple[int, int] = (640, 480)) -> Image.Image:
    rng = np.random.default_rng(seed)
    coarse = rng.integers(0, 256, (size[1] // 32, size[0] // 32, 3), dtype=np.uint8)
    return Image.fromarray(coarse).resize(size, Image.Resampling.BICUBIC)


def _jpeg_bytes(img: Image.Image, quality: int = 95) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


# ---- T9.1 -----------------------------------------------------------------------------

def test_t9_1_lesion_with_three_photos_stays_in_one_split() -> None:
    rows = [_img(f"ISIC_L{i}", lesion="LES1", subtype="MEL", confirmed=True) for i in range(3)]
    rows += [_img(f"ISIC_N{i}", subtype="NONE") for i in range(300)]
    df = assign_groups(_frame(rows), _no_evidence())
    split = make_source_split(df, seed=0)
    lesion_rows = df["lesion_id"] == "LES1"
    assert split[lesion_rows].notna().all()
    assert split[lesion_rows].nunique() == 1


def test_t9_1_target_lesion_with_three_photos_stays_in_one_split() -> None:
    rows = [_img(f"MIL_{i}", dataset="milk10k", lesion="IL_1", subtype="BCC", confirmed=True) for i in range(3)]
    rows += [_img(f"MIL_N{i}", dataset="milk10k", subtype="NONE") for i in range(200)]
    df = assign_groups(_frame(rows), _no_evidence())
    split = make_target_split(df, draw=0)
    lesion_rows = df["lesion_id"] == "IL_1"
    assert split[lesion_rows].notna().all()
    assert split[lesion_rows].nunique() == 1


def test_source_split_is_70_15_15_by_lesion_and_stratified() -> None:
    rows = [_img(f"ISIC_M{i}", subtype="MEL", confirmed=True) for i in range(400)]
    rows += [_img(f"ISIC_B{i}", subtype="NONE") for i in range(400)]
    df = assign_groups(_frame(rows), _no_evidence())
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
    df = assign_groups(_frame(rows), _no_evidence())
    split = make_source_split(df, seed=0)
    assert len(split) == len(df)
    assert split[df["usable_for"] == "train_only"].notna().all()
    assert split[df["usable_for"] == "excluded"].isna().all()


def test_source_group_with_conflicting_subtypes_raises() -> None:
    # Two different labels for one lesion ID: the lesion link joins them, so the group conflicts.
    rows = [_img("ISIC_C1", subtype="MEL", confirmed=True, lesion="LX"),
            _img("ISIC_C2", subtype="NONE", lesion="LX")]
    df = assign_groups(_frame(rows), _no_evidence())
    with pytest.raises(ValueError, match="conflicting subtypes"):
        make_source_split(df, seed=0)


# ---- T9.3 and the verified-duplicate rule (decision 09) ------------------------------------

def test_t9_3_resaved_smaller_jpeg_is_found() -> None:
    original = _photo(1)
    full = _jpeg_bytes(original, 95)
    small_img = original.resize((320, 240), Image.Resampling.LANCZOS)
    small = _jpeg_bytes(small_img, 60)
    verdict = verify_pair(full, small)  # real pixels: hash distance, SSIM, pixel identity
    assert verdict["hamming"] <= HAMMING_THRESHOLD, verdict
    assert verdict["ssim"] >= SSIM_THRESHOLD, verdict

    rows = [_img("ISIC_FULL", phash=phash_bytes(full)), _img("ISIC_SMALL", phash=phash_bytes(small))]
    df = _frame(rows)
    evidence = pd.DataFrame([{
        "dataset_a": "isic2019", "image_id_a": "ISIC_FULL", "dataset_b": "isic2019", "image_id_b": "ISIC_SMALL",
        **verdict,
    }], columns=list(EVIDENCE_COLUMNS))
    clusters = find_duplicates(df, evidence)
    assert clusters["cluster_id"].nunique() == 1


def test_hash_match_without_ssim_evidence_raises() -> None:
    same = _distinct_hash("same photo")
    df = _frame([_img("ISIC_H1", phash=same), _img("ISIC_H2", phash=same)])
    with pytest.raises(ValueError, match="no SSIM evidence"):
        find_duplicates(df, _no_evidence())


def test_evidence_for_a_pair_that_is_not_a_hash_match_raises() -> None:
    df = _frame([_img("ISIC_F1", phash=0), _img("ISIC_F2", phash=(1 << 64) - 1)])
    evidence = _evidence(df, [("isic2019", "ISIC_F1", "isic2019", "ISIC_F2", 0.99, True)])
    with pytest.raises(ValueError, match="not a hash match"):
        find_duplicates(df, evidence)


def test_evidence_hamming_that_disagrees_with_the_hash_raises() -> None:
    same = _distinct_hash("same photo")
    df = _frame([_img("ISIC_G1", phash=same), _img("ISIC_G2", phash=same)])
    evidence = _evidence(df, [("isic2019", "ISIC_G1", "isic2019", "ISIC_G2", 0.99, True)])
    evidence.loc[0, "hamming"] = 3
    with pytest.raises(ValueError, match="hamming"):
        find_duplicates(df, evidence)


def test_hash_match_with_low_ssim_is_not_a_duplicate() -> None:
    same = _distinct_hash("look alike")
    df = _frame([_img("ISIC_L1", phash=same), _img("ISIC_L2", phash=same)])
    evidence = _evidence(df, [("isic2019", "ISIC_L1", "isic2019", "ISIC_L2", 0.74, False)])
    clusters = find_duplicates(df, evidence)
    assert clusters["cluster_id"].nunique() == 2


def test_verified_links_joining_more_than_five_lesions_raise() -> None:
    assert MAX_LESIONS_PER_CLUSTER == 5
    same = _distinct_hash("chain")
    ids = [f"ISIC_C{i}" for i in range(6)]
    df = _frame([_img(i, phash=same) for i in ids])  # six lesions, one hash, all pairs are near
    pairs = [("isic2019", a, "isic2019", b, 0.99, True) for k, a in enumerate(ids) for b in ids[k + 1:]]
    with pytest.raises(ValueError, match="more than 5"):
        find_duplicates(df, _evidence(df, pairs))


def test_five_verified_lesions_are_allowed() -> None:
    same = _distinct_hash("chain five")
    ids = [f"ISIC_D{i}" for i in range(5)]
    df = _frame([_img(i, phash=same) for i in ids])
    pairs = [("isic2019", a, "isic2019", b, 0.99, True) for k, a in enumerate(ids) for b in ids[k + 1:]]
    clusters = find_duplicates(df, _evidence(df, pairs))
    assert clusters["cluster_id"].nunique() == 1


def test_ssim_full_is_one_for_identical_and_low_for_unrelated() -> None:
    a = grey_grid(_jpeg_bytes(_photo(3)))
    b = grey_grid(_jpeg_bytes(_photo(4)))
    assert ssim_full(a, a) == pytest.approx(1.0)
    assert ssim_full(a, b) < SSIM_THRESHOLD


def test_components_merge_only_linked_nodes() -> None:
    labels = dedupe.components(5, np.array([[0, 1], [1, 2], [3, 4]]))
    assert labels[0] == labels[1] == labels[2]
    assert labels[3] == labels[4]
    assert labels[0] != labels[3]


def test_false_match_rate_on_distinct_images_is_zero_at_threshold() -> None:
    hashes = np.array([phash_bytes(_jpeg_bytes(_photo(seed, (256, 192)))) for seed in range(200)],
                      dtype=np.uint64)
    pairs = near_pairs(hashes, HAMMING_THRESHOLD)
    assert len(pairs) == 0, f"{len(pairs)} distinct pairs within threshold {HAMMING_THRESHOLD}"


# ---- contradictory duplicates (decision 09, ruling 3) --------------------------------------

def test_contradictory_pair_excludes_both_images_and_keeps_labels() -> None:
    same = _distinct_hash("same pixels two labels")
    rows = [_img("ISIC_K1", subtype="MEL", confirmed=True, phash=same),
            _img("ISIC_K2", subtype="BCC", confirmed=True, phash=same)]
    rows += [_img(f"ISIC_KN{i}", subtype="NONE") for i in range(20)]
    df = _frame(rows)
    evidence = _evidence(df, [("isic2019", "ISIC_K1", "isic2019", "ISIC_K2", 1.0, True)])
    work, pairs = mark_contradictions(assign_groups(df, evidence), evidence)
    for image in ("ISIC_K1", "ISIC_K2"):
        row = work[work["image_id"] == image].iloc[0]
        assert row["usable_for"] == "excluded"
        assert row["exclude_reason"] == "contradictory_duplicate"
    assert set(work.loc[work["image_id"] == "ISIC_K1", "subtype"]) == {"MEL"}
    assert set(work.loc[work["image_id"] == "ISIC_K2", "subtype"]) == {"BCC"}
    assert len(pairs) == 1
    split = make_source_split(work, seed=0)
    assert split[work["image_id"].isin(["ISIC_K1", "ISIC_K2"])].isna().all()


def test_consistent_verified_pair_is_not_contradictory() -> None:
    same = _distinct_hash("same label twice")
    df = _frame([_img("ISIC_S1", subtype="MEL", confirmed=True, phash=same),
                 _img("ISIC_S2", subtype="MEL", confirmed=True, phash=same)])
    evidence = _evidence(df, [("isic2019", "ISIC_S1", "isic2019", "ISIC_S2", 1.0, True)])
    work, pairs = mark_contradictions(assign_groups(df, evidence), evidence)
    assert len(pairs) == 0
    assert (work["usable_for"] == "all").all()


def test_pair_with_an_excluded_partner_is_not_contradictory() -> None:
    # The excluded row's NONE is a placeholder, not a label (decision 09, ruling 3).
    same = _distinct_hash("collision partner")
    df = _frame([_img("ISIC_P1", subtype="MEL", confirmed=True, phash=same),
                 _img("ISIC_P2", subtype="NONE", usable="excluded", phash=same)])
    evidence = _evidence(df, [("isic2019", "ISIC_P1", "isic2019", "ISIC_P2", 1.0, True)])
    work, pairs = mark_contradictions(assign_groups(df, evidence), evidence)
    assert work.loc[work["image_id"] == "ISIC_P1", "usable_for"].iloc[0] == "all"
    assert len(pairs) == 0


# ---- contradictions at component level (decision 09 review-09, F-chain) -------------------
# Chains use hashes 4 bits apart on each link and 8 bits apart at the ends: A-B and B-C are hash
# matches, A-C is not, so A-C never needs evidence and is never a verified pair.

def _chain(names: tuple[str, str, str], subtypes: tuple[str, str, str]) -> tuple[pd.DataFrame, list]:
    base = _distinct_hash("chain middle " + names[1])
    a, b, c = names
    rows = [_img(a, subtype=subtypes[0], confirmed=True, phash=base ^ 0b1111),
            _img(b, subtype=subtypes[1], confirmed=True, phash=base),
            _img(c, subtype=subtypes[2], confirmed=True, phash=base ^ 0b11110000)]
    df = _frame(rows)
    pairs = [("isic2019", a, "isic2019", b, 1.0, True), ("isic2019", b, "isic2019", c, 0.99, False)]
    return df, pairs


def test_f_chain_with_one_disagreeing_end_excludes_all_three() -> None:
    # A(MEL)-B(MEL) agree, B(MEL)-C(BCC) disagree, A-C not a verified pair. A shares a verified
    # component with C, so A must be excluded too (review-09 F-chain).
    df, pairs = _chain(("ISIC_CH_A", "ISIC_CH_B", "ISIC_CH_C"), ("MEL", "MEL", "BCC"))
    evidence = _evidence(df, pairs)
    work, _ = mark_contradictions(assign_groups(df, evidence), evidence)
    for image in ("ISIC_CH_A", "ISIC_CH_B", "ISIC_CH_C"):
        row = work[work["image_id"] == image].iloc[0]
        assert row["usable_for"] == "excluded", image
        assert row["exclude_reason"] == "contradictory_duplicate", image
    assert list(work.loc[work["image_id"] == "ISIC_CH_A", "subtype"]) == ["MEL"]


def test_consistent_chain_with_one_subtype_excludes_none() -> None:
    df, pairs = _chain(("ISIC_OK_A", "ISIC_OK_B", "ISIC_OK_C"), ("MEL", "MEL", "MEL"))
    evidence = _evidence(df, pairs)
    work, found = mark_contradictions(assign_groups(df, evidence), evidence)
    assert len(found) == 0
    assert (work["usable_for"] == "all").all()


def test_lesion_sibling_without_a_verified_link_stays_usable() -> None:
    # D3 shares D1's lesion ID but has no verified link: it is not in the contradictory component.
    base = _distinct_hash("sibling pair")
    rows = [_img("ISIC_SB_1", subtype="MEL", confirmed=True, phash=base),
            _img("ISIC_SB_2", subtype="BCC", confirmed=True, phash=base),
            _img("ISIC_SB_3", subtype="MEL", confirmed=True, lesion="ISIC_SB_1")]
    df = _frame(rows)
    evidence = _evidence(df, [("isic2019", "ISIC_SB_1", "isic2019", "ISIC_SB_2", 1.0, True)])
    work, _ = mark_contradictions(assign_groups(df, evidence), evidence)
    assert work.loc[work["image_id"] == "ISIC_SB_1", "usable_for"].iloc[0] == "excluded"
    assert work.loc[work["image_id"] == "ISIC_SB_2", "usable_for"].iloc[0] == "excluded"
    assert work.loc[work["image_id"] == "ISIC_SB_3", "usable_for"].iloc[0] == "all"


def test_unlabelled_partner_is_not_compared_and_keeps_its_row() -> None:
    same = _distinct_hash("unlabelled partner")
    df = _frame([_img("ISIC_UL_1", subtype="MEL", confirmed=True, phash=same),
                 _img("ISIC_UL_2", subtype="NONE", usable="unlabelled", phash=same)])
    evidence = _evidence(df, [("isic2019", "ISIC_UL_1", "isic2019", "ISIC_UL_2", 1.0, True)])
    work, found = mark_contradictions(assign_groups(df, evidence), evidence)
    assert len(found) == 0
    assert work.loc[work["image_id"] == "ISIC_UL_1", "usable_for"].iloc[0] == "all"
    assert work.loc[work["image_id"] == "ISIC_UL_2", "usable_for"].iloc[0] == "unlabelled"


def test_bridge_through_an_unlabelled_row_joins_the_component_but_not_its_subtype() -> None:
    # A(MEL)-X(unlabelled)-C(BCC): A and C share a verified component, so both are excluded.
    # X's placeholder NONE is never counted as a subtype, and X keeps its usable_for.
    base = _distinct_hash("bridge middle")
    rows = [_img("ISIC_BR_A", subtype="MEL", confirmed=True, phash=base ^ 0b1111),
            _img("ISIC_BR_X", subtype="NONE", usable="unlabelled", phash=base),
            _img("ISIC_BR_C", subtype="BCC", confirmed=True, phash=base ^ 0b11110000)]
    df = _frame(rows)
    evidence = _evidence(df, [("isic2019", "ISIC_BR_A", "isic2019", "ISIC_BR_X", 1.0, True),
                              ("isic2019", "ISIC_BR_X", "isic2019", "ISIC_BR_C", 0.99, False)])
    work, _ = mark_contradictions(assign_groups(df, evidence), evidence)
    assert work.loc[work["image_id"] == "ISIC_BR_A", "usable_for"].iloc[0] == "excluded"
    assert work.loc[work["image_id"] == "ISIC_BR_C", "usable_for"].iloc[0] == "excluded"
    assert work.loc[work["image_id"] == "ISIC_BR_X", "usable_for"].iloc[0] == "unlabelled"


def test_contradictory_components_lists_the_labelled_images_per_component() -> None:
    from triage.data.splits import contradictory_components  # new helper: its own test, not the module import

    df, pairs = _chain(("ISIC_CL_A", "ISIC_CL_B", "ISIC_CL_C"), ("MEL", "MEL", "BCC"))
    evidence = _evidence(df, pairs)
    report = contradictory_components(assign_groups(df, evidence), evidence)
    assert set(report["component"]) == {"isic2019/ISIC_CL_A"}
    assert sorted(zip(report["image_id"], report["subtype"], strict=True)) == [
        ("ISIC_CL_A", "MEL"), ("ISIC_CL_B", "MEL"), ("ISIC_CL_C", "BCC")]


# ---- lesion counts use duplicate clusters (ruling 4) --------------------------------------

def test_calibration_counts_one_photo_under_two_lesion_ids_once() -> None:
    same = _distinct_hash("one photo two lesion ids")
    rows = [_img("ISIC_Q1", subtype="MEL", confirmed=True, lesion="LQ1", phash=same),
            _img("ISIC_Q2", subtype="MEL", confirmed=True, lesion="LQ2", phash=same)]
    rows += [_img(f"ISIC_Q{i}", subtype="NONE") for i in range(3, 60)]
    df = _frame(rows)
    evidence = _evidence(df, [("isic2019", "ISIC_Q1", "isic2019", "ISIC_Q2", 1.0, True)])
    work = assign_groups(df, evidence)
    source = make_source_split(work, seed=0).reindex(work.index)
    counts = calibration_counts(work, source)
    assert counts["MEL"] <= 1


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


# ---- ISIC patient exemption (decision 09, ruling 6) -----------------------------------------

def test_isic_patient_in_two_splits_is_not_a_leak_but_is_reported() -> None:
    frame = _sf([
        {"dataset": "isic2019", "image_id": "IP1", "lesion_id": "LA", "patient_id": "PAT_I",
         "group": "G1", "split": "train"},
        {"dataset": "isic2019", "image_id": "IP2", "lesion_id": "LB", "patient_id": "PAT_I",
         "group": "G2", "split": "test"},
    ])
    assert_no_leakage(frame)
    span = isic_patient_span(frame)
    assert span["isic_patients_spanning_splits"] == 1
    assert span["isic_patients_with_more_than_one_lesion"] == 1


@pytest.mark.parametrize("dataset", ["padufes20", "milk10k"])
def test_patient_in_two_splits_raises_for_non_isic_datasets(dataset: str) -> None:
    frame = _sf([
        {"dataset": dataset, "image_id": "NP1", "lesion_id": "LN1", "patient_id": "PAT_N",
         "group": "G1", "split": "pool"},
        {"dataset": dataset, "image_id": "NP2", "lesion_id": "LN2", "patient_id": "PAT_N",
         "group": "G2", "split": "test"},
    ])
    with pytest.raises(LeakageError, match="patient"):
        assert_no_leakage(frame)


def test_isic_exemption_does_not_hide_a_lesion_leak() -> None:
    frame = _sf([
        {"dataset": "isic2019", "image_id": "EL1", "lesion_id": "LX", "patient_id": "PAT_E",
         "group": "G1", "split": "train"},
        {"dataset": "isic2019", "image_id": "EL2", "lesion_id": "LX", "patient_id": "PAT_E",
         "group": "G1", "split": "test"},
    ])
    with pytest.raises(LeakageError, match="lesion"):
        assert_no_leakage(frame)


def test_isic_exemption_does_not_hide_a_duplicate_cluster_leak() -> None:
    frame = _sf([
        {"dataset": "isic2019", "image_id": "EC1", "lesion_id": "LY1", "patient_id": "PAT_F",
         "group": "GX", "split": "train"},
        {"dataset": "isic2019", "image_id": "EC2", "lesion_id": "LY2", "patient_id": "PAT_G",
         "group": "GX", "split": "calib"},
    ])
    with pytest.raises(LeakageError, match="duplicate cluster"):
        assert_no_leakage(frame)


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
    df = assign_groups(_frame([_img("DDI_1", dataset="ddi", subtype="MEL", confirmed=True)]), _no_evidence())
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
    df = assign_groups(_frame(rows), _no_evidence())
    split = make_target_split(df, draw=0)
    patient_rows = df["patient_id"] == "PAT_1"
    assert split[patient_rows].nunique() == 1


def test_fitzpatrick_duplicate_cluster_stays_in_one_split() -> None:
    same = _distinct_hash("fitz duplicate")
    rows = [_img("md5_a", dataset="fitzpatrick17k", subtype="MEL", phash=same),
            _img("md5_b", dataset="fitzpatrick17k", subtype="MEL", phash=same)]
    rows += [_img(f"md5_n{i}", dataset="fitzpatrick17k", subtype="NONE") for i in range(100)]
    df = _frame(rows)
    work = assign_groups(df, _evidence(df, [("fitzpatrick17k", "md5_a", "fitzpatrick17k", "md5_b", 1.0, True)]))
    split = make_target_split(work, draw=0)
    assert split[work["image_id"].isin(["md5_a", "md5_b"])].nunique() == 1


def test_target_split_is_about_half_and_differs_by_draw() -> None:
    rows = [_img(f"MIL_{i}", dataset="milk10k", subtype="BCC" if i % 2 else "NONE",
                 confirmed=bool(i % 2)) for i in range(600)]
    df = assign_groups(_frame(rows), _no_evidence())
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
    df = _frame(rows)
    work = assign_groups(df, _evidence(df, [("isic2019", "ISIC_S", "milk10k", "IL_7_img", 1.0, True)]))
    target = make_target_split(work, draw=0)
    assert target[work["image_id"] == "IL_7_img"].isna().all()
    source = make_source_split(work[work["dataset"] == "isic2019"], seed=0).reindex(work.index)
    assert_no_leakage(_combined(work, source, target))


def _combined(df: pd.DataFrame, source: pd.Series, target: pd.Series) -> pd.DataFrame:
    """One split frame: ISIC rows take the source split, target rows the target split."""
    split = source.where(df["dataset"] == "isic2019", target)
    out = df.assign(split=split)
    return out[out["split"].notna()][["dataset", "image_id", "lesion_id", "patient_id", "group", "split"]]


# ---- H1 counts before and after verified matches (plan 6.1, decision 09 ruling 7) ----------

def test_h1_counts_remove_lesion_overlap_before_and_cluster_overlap_after() -> None:
    shared_hash = _distinct_hash("milk looks like isic")
    rows = [_img("ISIC_H", subtype="NONE", lesion="LS1"),
            _img("MIL_LESION_SHARED", dataset="milk10k", subtype="MEL", confirmed=True, lesion="LS1")]
    rows += [_img("MIL_CLUSTER", dataset="milk10k", subtype="BCC", confirmed=True, lesion="LS2",
                  phash=shared_hash),
             _img("ISIC_CLUSTER", subtype="NONE", lesion="LS3", phash=shared_hash)]
    rows += [_img("MIL_KEEP", dataset="milk10k", subtype="SCC", confirmed=True, lesion="LS4")]
    df = _frame(rows)
    work = assign_groups(df, _evidence(df, [("isic2019", "ISIC_CLUSTER", "milk10k", "MIL_CLUSTER", 1.0, True)]))
    counts = h1_counts(work)
    assert counts["before"] == {"MEL": 0, "BCC": 1, "SCC": 1, "total": 2}
    assert counts["after_clusters"] == {"MEL": 0, "BCC": 0, "SCC": 1, "total": 1}


# ---- T9.2 (real, cluster only) --------------------------------------------------------------

RAW = Path(os.environ.get("TRIAGE_RAW_ROOT", f"/scratch/{os.environ.get('USER', '')}/triage/raw"))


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


# ---- T9.4 on the committed split files (CI; not marked real) --------------------------------

SPLIT_FILES = ["isic2019_source_seed0.csv", "milk10k_target_draw0.csv", "padufes20_target_draw0.csv"]


def _committed_frame() -> pd.DataFrame:
    frames = []
    for name in SPLIT_FILES:
        path = SPLITS_DIR / name
        assert path.exists(), f"missing split file {name}"
        frames.append(pd.read_csv(path, dtype=str, keep_default_na=False).replace("", None))
    return pd.concat(frames, ignore_index=True)


def test_registry_split_files_pass_leak_check_and_size_limit() -> None:
    for name in SPLIT_FILES:
        path = SPLITS_DIR / name
        assert path.exists(), f"missing split file {name}"
        assert path.stat().st_size < 5 * 1024 * 1024, f"{name} is over 5 MB"
    combined = _committed_frame()
    assert not combined["dataset"].isin(["ddi", "midas"]).any(), "DDI or MIDAS rows in a committed split"
    assert_no_leakage(combined)


def _plant_lesion(frame: pd.DataFrame) -> pd.DataFrame:
    isic = frame[(frame["dataset"] == "isic2019") & frame["split"].notna()]
    counts = isic.groupby("lesion_id").size()
    lesion = counts[counts > 1].index[0]
    rows = isic[isic["lesion_id"] == lesion].index
    out = frame.copy()
    other = "test" if out.at[rows[0], "split"] != "test" else "train"
    out.at[rows[0], "split"] = other
    return out


def _plant_patient(frame: pd.DataFrame) -> pd.DataFrame:
    """Give one PAD row another patient's ID (a test-split patient). Its group and lesion are unchanged,
    so only the patient check can catch it."""
    pad = frame[(frame["dataset"] == "padufes20") & frame["split"].notna()]
    row = pad[pad["split"] == "pool"].index[0]
    other = pad[pad["split"] == "test"].iloc[0]["patient_id"]
    out = frame.copy()
    out.at[row, "patient_id"] = other
    return out


def _plant_duplicate(frame: pd.DataFrame) -> pd.DataFrame:
    isic = frame[(frame["dataset"] == "isic2019") & frame["split"].notna()]
    a = isic[isic["split"] == "train"].index[0]
    b = isic[(isic["split"] == "test") & (isic["group"] != isic.at[a, "group"])].index[0]
    out = frame.copy()
    out.at[b, "group"] = out.at[a, "group"]
    return out


def _plant_cross_dataset(frame: pd.DataFrame) -> pd.DataFrame:
    isic = frame[(frame["dataset"] == "isic2019") & frame["split"].notna()]
    milk = frame[(frame["dataset"] == "milk10k") & frame["split"].notna()]
    out = frame.copy()
    out.at[milk.index[0], "group"] = isic.iloc[0]["group"]
    return out


# The cross-dataset plant is caught by the group check: the ISIC group sits in a source split and the
# target row in a target split, so the group is in two splits before the cross-dataset check runs.
# That check cannot be reached on its own, because source and target split names never coincide.
@pytest.mark.parametrize(("plant", "match"), [
    (_plant_lesion, "lesion in two splits"),
    (_plant_patient, "patient in two splits"),
    (_plant_duplicate, "duplicate cluster in two splits"),
    (_plant_cross_dataset, "duplicate cluster in two splits"),
], ids=["lesion", "patient", "duplicate", "cross_dataset"])
def test_t9_4_planted_leak_in_committed_files_raises(plant, match: str) -> None:
    planted = plant(_committed_frame())
    with pytest.raises(LeakageError, match=match):
        assert_no_leakage(planted)


def test_registry_isic_patient_span_matches_build_report() -> None:
    combined = _committed_frame()
    span = isic_patient_span(combined)
    report = json.loads((SPLITS_DIR / "build_report.json").read_text(encoding="utf-8"))
    assert span["isic_patients_spanning_splits"] == report["isic_patients"]["isic_patients_spanning_splits"]
    assert span["isic_patients_with_more_than_one_lesion"] == report["isic_patients"][
        "isic_patients_with_more_than_one_lesion"]


def test_evidence_sweep_counts_cross_lesion_pairs_and_treats_missing_ids_as_cross() -> None:
    same = _distinct_hash("sweep photo")
    rows = [_img("ISIC_W1", subtype="NONE", lesion="LW1", phash=same),
            _img("ISIC_W2", subtype="NONE", lesion="LW1", phash=same),
            _img("ISIC_W3", subtype="NONE", lesion="LW3", phash=same),
            _img("ISIC_W4", subtype="NONE", lesion="LW4", phash=same)]
    rows[3]["lesion_id"] = None  # a missing lesion ID is never the same lesion
    df = _frame(rows)
    evidence = _evidence(df, [
        ("isic2019", "ISIC_W1", "isic2019", "ISIC_W2", 0.99, True),   # same lesion: not cross
        ("isic2019", "ISIC_W1", "isic2019", "ISIC_W3", 0.95, False),
        ("isic2019", "ISIC_W2", "isic2019", "ISIC_W4", 0.50, False),
        ("isic2019", "ISIC_W3", "isic2019", "ISIC_W4", 0.97, False),
        ("isic2019", "ISIC_W1", "isic2019", "ISIC_W4", 0.91, False),
    ])
    sweep = evidence_sweep(df, evidence)
    assert sweep["cross_lesion_pairs"] == 4
    assert sweep["pass"] == {"0.9": 3, "0.93": 2, "0.95": 2, "0.96": 1}
    assert sweep["median"] == pytest.approx(0.93)


def test_registry_sha256sums_match_files() -> None:
    sums = (SPLITS_DIR / "SHA256SUMS.txt").read_text(encoding="utf-8").split("\n")
    entries = [line.split("  ", 1) for line in sums if line.strip()]
    assert entries, "SHA256SUMS.txt is empty"
    for digest, name in entries:
        actual = hashlib.sha256((SPLITS_DIR / name).read_bytes()).hexdigest()
        assert actual == digest, f"{name}: recorded {digest}, file {actual}"


# ---- T9.6 seed determinism (in-process part; the two-run cluster check is in the report) ---

def test_t9_6_same_seed_gives_same_bytes_and_other_seed_differs() -> None:
    rows = [_img(f"ISIC_{i}", subtype="MEL" if i % 5 == 0 else "NONE", confirmed=i % 5 == 0)
            for i in range(500)]
    df = assign_groups(_frame(rows), _no_evidence())
    first = canonical_csv(df.assign(split=make_source_split(df, seed=0)))
    again = canonical_csv(df.assign(split=make_source_split(df, seed=0)))
    other = canonical_csv(df.assign(split=make_source_split(df, seed=1)))
    assert hashlib.sha256(first).hexdigest() == hashlib.sha256(again).hexdigest()
    assert first != other


# ---- review-09 repair: O1 cluster_id, F5 dataset names, F7 cross-dataset line, F8 paths ------

KNOWN_DATASETS = ("isic2019", "milk10k", "padufes20", "fitzpatrick17k", "midas", "ddi")


def test_o1_pad_rows_of_one_patient_can_have_different_clusters_in_one_group() -> None:
    rows = [_img("PAT_7_1_1.png", dataset="padufes20", lesion="PAT_7|1", patient="PAT_7", subtype="BCC",
                 confirmed=True),
            _img("PAT_7_2_1.png", dataset="padufes20", lesion="PAT_7|2", patient="PAT_7", subtype="NONE")]
    df = assign_groups(_frame(rows), _no_evidence())
    assert df["cluster_id"].nunique() == 2, "two photographs with no link are two clusters"
    assert df["group"].nunique() == 1, "one patient is one group (decision 07)"


def test_o1_committed_split_files_carry_cluster_id() -> None:
    for name in SPLIT_FILES:
        header = (SPLITS_DIR / name).read_text(encoding="utf-8").split("\n", 1)[0].split(",")
        assert "cluster_id" in header, f"{name} has no cluster_id column: {header}"


@pytest.mark.parametrize("name", ["DDI", "ddi ", " midas", "MIDAS", "Milk10k", "isic2019 ", "pad", ""])
def test_f5_unknown_dataset_name_raises_before_any_split_decision(name: str) -> None:
    assert name not in KNOWN_DATASETS
    isic_row = _img("ISIC_F5", subtype="NONE")
    bad_row = _img("F5_BAD", dataset=name, subtype="NONE")
    frame = _frame([isic_row, bad_row])
    with pytest.raises(ValueError, match="unknown dataset"):
        assign_groups(frame, _no_evidence())
    with pytest.raises(ValueError, match="unknown dataset"):
        make_source_split(_frame([bad_row]), seed=0)
    target = _frame([_img("MIL_F5", dataset="milk10k", subtype="MEL", confirmed=True), bad_row])
    with pytest.raises(ValueError, match="unknown dataset"):
        make_target_split(target, draw=0)
    with pytest.raises(ValueError, match="unknown dataset"):
        assert_no_leakage(_sf([{"dataset": name, "image_id": "F5", "lesion_id": "L", "patient_id": None,
                                "group": "G", "split": "pool"}]))


@pytest.mark.parametrize("name", ["milk10k", "midas", "padufes20", "fitzpatrick17k"])
def test_f5_exact_known_names_are_not_rejected_as_unknown(name: str) -> None:
    frame = _sf([{"dataset": name, "image_id": "K1", "lesion_id": "KL", "patient_id": None,
                  "group": "GK", "split": "pool"}])
    assert_no_leakage(frame)


def test_f7_cross_dataset_branch_alone_catches_a_shared_group() -> None:
    # Built to bypass the group check: this helper is the second line on its own.
    assigned = pd.DataFrame({"dataset": ["isic2019", "milk10k"], "group": ["G1", "G1"],
                             "split": ["train", "pool"]})
    with pytest.raises(LeakageError, match="cross-dataset duplicate"):
        _check_cross_dataset(assigned)
    clean = pd.DataFrame({"dataset": ["isic2019", "milk10k"], "group": ["G1", "G2"],
                          "split": ["train", "pool"]})
    _check_cross_dataset(clean)


def test_f8_no_personal_paths_in_task9_code() -> None:
    repo = Path(__file__).resolve().parents[2]
    forbidden = ["/home/", "/Users/", "pa" + "rth"]
    for rel in ["src/triage/data/dedupe.py", "src/triage/data/splits.py", "slurm/task9_span_check.sh"]:
        text = (repo / rel).read_text(encoding="utf-8")
        for word in forbidden:
            assert word not in text, f"{rel} contains {word!r}"


# ---- review-09 repair: F3 real rebuild against the committed sha256; F2 lesion keys ------------

def _real_path(env: str, default: Path) -> Path:
    return Path(os.environ.get(env, str(default)))


PERSIST = _real_path("TRIAGE_PERSIST_ROOT", Path.home() / "skin-triage-run" / "persist" / "task9")
DERIVED = _real_path("TRIAGE_DERIVED_ROOT", Path(f"/scratch/{os.environ.get('USER', '')}/triage/derived"))


def _sums() -> dict[str, str]:
    out = {}
    for line in (SPLITS_DIR / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split("  ", 1)
            out[name] = digest
    return out


@functools.lru_cache(maxsize=1)
def _real_prepared():
    evidence = PERSIST / "verified_pairs.csv"
    hashes = PERSIST / "image_hashes.csv"
    assert evidence.exists(), f"missing persisted evidence {evidence}"
    assert hashes.exists(), f"missing persisted hash table {hashes}"
    return prepare_split_inputs(RAW, hashes, evidence, seed=0)


@pytest.mark.real
def test_f3_real_rebuild_of_source_and_target_draw0_matches_committed_sha256() -> None:
    df, source, target0 = _real_prepared()
    report = json.loads((SPLITS_DIR / "build_report.json").read_text(encoding="utf-8"))
    evidence_sha = hashlib.sha256((PERSIST / "verified_pairs.csv").read_bytes()).hexdigest()
    assert evidence_sha == report["evidence"]["file_sha256"], "persisted evidence is not the build's evidence"
    sums = _sums()
    for name, data in split_file_bytes(df, source, target0, seed=0).items():
        assert hashlib.sha256(data).hexdigest() == sums[name], f"{name} does not rebuild to the committed sha256"


@pytest.mark.real
def test_f3_changed_seed_root_is_caught_by_the_rebuild(monkeypatch) -> None:
    df, source, _ = _real_prepared()
    sums = _sums()
    monkeypatch.setattr(splits, "SEED_ROOT", splits.SEED_ROOT + 1)
    changed = split_file_bytes(df, source, make_target_split(df, 0), seed=0)
    assert hashlib.sha256(changed["milk10k_target_draw0.csv"]).hexdigest() != sums["milk10k_target_draw0.csv"], \
        "a changed SEED_ROOT must change the draw-0 file, so the real check would fail"


@pytest.mark.real
def test_f2_isic_metadata_and_api_lesion_keys_define_the_same_lesions() -> None:
    meta = pd.read_csv(RAW / "isic2019" / "ISIC_2019_Training_Metadata.csv", dtype=str, keep_default_na=False)
    meta["image"] = meta["image"].str.replace("_downsampled", "", regex=False)
    api = _api_frame("65")[["isic_id", "lesion_id"]].rename(columns={"isic_id": "image", "lesion_id": "api_lesion"})
    both = meta[["image", "lesion_id"]].merge(api, on="image", validate="one_to_one")
    # API lesion_id is missing for some images (1,667 are missing under both keys; the build uses the image).
    assert len(both) == 25331
    api_blank = both["api_lesion"].isna() | (both["api_lesion"] == "")
    assert int(api_blank.sum()) == 1667, f"API blank rows: {int(api_blank.sum())}"
    assert int(((both["lesion_id"] == "") & ~api_blank).sum()) == 417, "rows with only the API key"
    assert int(((both["lesion_id"] != "") & api_blank).sum()) == 0, "rows with only the metadata key"
    present = both[(both["lesion_id"] != "") & ~api_blank]
    assert len(present) == 23247, f"expected 23,247 rows with both keys, got {len(present)}"
    assert present["lesion_id"].nunique() == 11847, "distinct metadata lesions"
    assert present["api_lesion"].nunique() == 11847, "distinct API lesions"
    assert present.groupby("lesion_id")["api_lesion"].nunique().max() == 1, "a metadata lesion maps to two API lesions"
    assert present.groupby("api_lesion")["lesion_id"].nunique().max() == 1, "an API lesion maps to two metadata lesions"
    # No lesion under either key crosses a source split (committed file; API key = build lesion_id).
    split = pd.read_csv(SPLITS_DIR / "isic2019_source_seed0.csv", dtype=str, keep_default_na=False)
    split = split.merge(meta[["image", "lesion_id"]].rename(columns={"image": "image_id", "lesion_id": "meta_lesion"}),
                        on="image_id", how="left", validate="one_to_one")
    by_api = split.groupby("lesion_id")["split"].nunique()
    assert int((by_api > 1).sum()) == 0, "an API lesion crosses a source split"
    with_meta = split[split["meta_lesion"] != ""]
    by_meta = with_meta.groupby("meta_lesion")["split"].nunique()
    assert int((by_meta > 1).sum()) == 0, "a metadata lesion crosses a source split"
