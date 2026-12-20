"""Task 8 tests: label harmonisation (plan 3.3).

T8.1-T8.5 use synthetic fixtures. T8.6 and T8.7 are `real` and read the
raw ISIC Archive JSON on the cluster (TRIAGE_RAW). Images are never opened.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import pytest

from triage.data.labels import LESION_FIELDS, UnknownLabel, harmonise
from triage.records import Lesion

from .fixtures_labels import fitz_frame, isic_frame, milk_frame, pad_frame

EXTRA_COLUMNS = ("raw_label", "mapping_rule", "source_columns")


def _row(df: pd.DataFrame, i: int = 0) -> pd.Series:
    return df.iloc[i]


# ---- T8.1: Bowen's / SCC in situ / keratoacanthoma are SCC, y = 1 -----------------

def test_t8_1_scc_family_is_scc_with_y1() -> None:
    isic = harmonise(
        "isic2019",
        isic_frame(
            {"isic_id": "ISIC_1", "diagnosis_1": "Malignant",
             "diagnosis_2": "Malignant epidermal proliferations",
             "diagnosis_3": "Squamous cell carcinoma, NOS"},
        ),
    )
    milk = harmonise(
        "milk10k",
        milk_frame(
            {"isic_id": "ISIC_2", "lesion_id": "IL_1", "diagnosis_1": "Malignant",
             "diagnosis_2": "Malignant epidermal proliferations",
             "diagnosis_3": "Squamous cell carcinoma in situ"},
            {"isic_id": "ISIC_3", "lesion_id": "IL_2", "diagnosis_1": "Malignant",
             "diagnosis_2": "Malignant epidermal proliferations",
             "diagnosis_3": "Keratoacanthoma"},
        ),
    )
    fitz = harmonise("fitzpatrick17k", fitz_frame({"md5hash": "a1", "label": "squamous cell carcinoma"}))
    for df in (isic, milk, fitz):
        assert (df["subtype"] == "SCC").all()
        assert (df["y"] == 1).all()
        assert (df["usable_for"] == "all").all()


# ---- T8.2: actinic keratosis is AK, y = 0, train_only -----------------------------

def test_t8_2_actinic_keratosis_is_ak_train_only() -> None:
    isic = harmonise(
        "isic2019",
        isic_frame({"isic_id": "ISIC_4", "diagnosis_1": "Malignant",
                    "diagnosis_2": "Malignant epidermal proliferations",
                    "diagnosis_3": "Solar or actinic keratosis"}),
    )
    pad = harmonise("padufes20", pad_frame({"diagnostic": "ACK"}))
    fitz = harmonise("fitzpatrick17k", fitz_frame({"label": "actinic keratosis"}))
    for df in (isic, pad, fitz):
        row = _row(df)
        assert row["subtype"] == "AK"
        assert row["y"] == 0
        assert row["usable_for"] == "train_only"
        assert row["exclude_reason"] is None or pd.isna(row["exclude_reason"])


# ---- T8.3: listed exclusions carry an exclude_reason -------------------------------

@pytest.mark.parametrize(
    "name, frame",
    [
        ("fitzpatrick17k", fitz_frame({"label": "mycosis fungoides"})),
        ("fitzpatrick17k", fitz_frame({"label": "kaposi sarcoma"})),
        ("milk10k", milk_frame({"diagnosis_3": "Melanoma metastasis"})),
        (
            "milk10k",
            milk_frame({"diagnosis_3": None, "diagnosis_1": "Malignant",
                        "diagnosis_2": "Collision - At least one malignant proliferation"}),
        ),
        (
            "isic2019",
            isic_frame({"diagnosis_3": None, "diagnosis_1": "Benign",
                        "diagnosis_2": "Collision - Only benign proliferations"}),
        ),
        ("isic2019", isic_frame({"diagnosis_3": "Atypical melanocytic neoplasm",
                                 "diagnosis_1": "Indeterminate"})),
    ],
)
def test_t8_3_listed_exclusions_have_reason_and_no_y(name: str, frame: pd.DataFrame) -> None:
    out = harmonise(name, frame)
    row = _row(out)
    assert row["usable_for"] == "excluded"
    assert isinstance(row["exclude_reason"], str) and row["exclude_reason"]
    assert row["y"] is None or pd.isna(row["y"])


# ---- T8.4: unseen labels raise UnknownLabel and name the label --------------------

def test_t8_4_unseen_isic_label_raises_and_names_it() -> None:
    with pytest.raises(UnknownLabel) as info:
        harmonise("isic2019", isic_frame({"diagnosis_3": "Mystery lesion"}))
    assert "Mystery lesion" in str(info.value)
    assert info.value.name == "isic2019"


def test_t8_4_unseen_fitzpatrick_and_pad_labels_raise() -> None:
    with pytest.raises(UnknownLabel, match="made up disease"):
        harmonise("fitzpatrick17k", fitz_frame({"label": "made up disease"}))
    with pytest.raises(UnknownLabel, match="XYZ"):
        harmonise("padufes20", pad_frame({"diagnostic": "XYZ"}))


def test_t8_4_unseen_malignant_milk_label_is_pending_not_dropped() -> None:
    out = harmonise(
        "milk10k",
        milk_frame({"diagnosis_3": None, "diagnosis_1": "Malignant",
                    "diagnosis_2": "Some unplaced malignant group"}),
    )
    row = _row(out)
    assert row["usable_for"] == "excluded"
    assert row["exclude_reason"].startswith("PENDING_REVIEW")
    assert len(out) == 1


def test_ddi_and_midas_are_not_mapped_yet() -> None:
    for name in ("ddi", "midas"):
        with pytest.raises(NotImplementedError, match="map by name on arrival"):
            harmonise(name, pd.DataFrame())


# ---- T8.5: MILK tone 0 and Fitzpatrick I never share a tone_group ------------------

def test_t8_5_milk_and_fitzpatrick_never_share_a_group() -> None:
    milk = harmonise("milk10k", milk_frame({"skin_tone_class": 0}))
    fitz = harmonise("fitzpatrick17k", fitz_frame({"fitzpatrick_scale": "1"}))
    m, f = _row(milk), _row(fitz)
    assert m["tone_scale"] == "milk" and f["tone_scale"] == "fitzpatrick"
    assert m["tone_group"] != f["tone_group"]
    assert str(m["tone_group"]).startswith("M:")
    assert f["tone_group"] == "F:I-II"


@pytest.mark.parametrize(
    "tone, group",
    [(0, "M:0-1"), (1, "M:0-1"), (2, "M:2-3"), (3, "M:2-3"), (4, "M:4-5"), (5, "M:4-5")],
)
def test_milk_tone_pairs_per_decision_06(tone: int, group: str) -> None:
    out = harmonise("milk10k", milk_frame({"skin_tone_class": tone}))
    row = _row(out)
    assert row["tone_group"] == group
    assert row["tone_value"] == tone
    assert row["tone_scale"] == "milk"


@pytest.mark.parametrize("tone", [6, -1])
def test_milk_out_of_range_tone_raises_not_dropped(tone: int) -> None:
    with pytest.raises(UnknownLabel, match="skin_tone_class"):
        harmonise("milk10k", milk_frame({"skin_tone_class": tone}))


def test_fitzpatrick_groups_and_unknown_tone() -> None:
    out = harmonise(
        "fitzpatrick17k",
        fitz_frame({"fitzpatrick_scale": "3"}, {"fitzpatrick_scale": "6"}, {"fitzpatrick_scale": "-1"}),
    )
    assert list(out["tone_group"].iloc[:2]) == ["F:III-IV", "F:V-VI"]
    assert out["tone_scale"].iloc[2] is None or pd.isna(out["tone_scale"].iloc[2])
    assert out["tone_group"].iloc[2] is None or pd.isna(out["tone_group"].iloc[2])


def test_pad_fitzpatrick_blank_tone_is_none() -> None:
    out = harmonise("padufes20", pad_frame({"fitspatrick": ""}, {"fitspatrick": "5.0"}))
    assert out["tone_group"].iloc[1] == "F:V-VI"
    assert out["tone_value"].iloc[1] == 5
    assert out["tone_scale"].iloc[0] is None or pd.isna(out["tone_scale"].iloc[0])


# ---- Confirmation and device -------------------------------------------------------

def test_confirmed_only_for_histopathology_and_never_fitzpatrick() -> None:
    isic = harmonise(
        "isic2019",
        isic_frame(
            {"isic_id": "A", "diagnosis_confirm_type": "histopathology"},
            {"isic_id": "B", "diagnosis_confirm_type": "single image expert consensus"},
            {"isic_id": "C", "diagnosis_confirm_type": "serial imaging showing no change"},
            {"isic_id": "D", "diagnosis_confirm_type": "confocal microscopy with consensus dermoscopy"},
            {"isic_id": "E", "diagnosis_confirm_type": None},
        ),
    )
    assert list(isic["confirmed"]) == [True, False, False, False, False]
    fitz = harmonise("fitzpatrick17k", fitz_frame({"label": "melanoma"}))
    assert _row(fitz)["confirmed"] is False


def test_unknown_confirm_type_raises() -> None:
    with pytest.raises(UnknownLabel, match="telepathy"):
        harmonise("isic2019", isic_frame({"diagnosis_confirm_type": "telepathy"}))


def test_device_mapping() -> None:
    isic = harmonise("isic2019", isic_frame({}))
    milk = harmonise(
        "milk10k",
        milk_frame({"isic_id": "X1", "image_type": "dermoscopic"},
                   {"isic_id": "X2", "image_type": "clinical: close-up"}),
    )
    pad = harmonise("padufes20", pad_frame({}))
    fitz = harmonise("fitzpatrick17k", fitz_frame({}))
    assert _row(isic)["device"] == "dermoscopy"
    assert list(milk["device"]) == ["dermoscopy", "clinical"]
    assert _row(pad)["device"] == "clinical"
    assert _row(fitz)["device"] == "clinical"


# ---- Lesion identity ----------------------------------------------------------------

def test_isic_image_without_lesion_id_is_its_own_lesion() -> None:
    out = harmonise("isic2019", isic_frame({"isic_id": "ISIC_7", "lesion_id": None}))
    row = _row(out)
    assert row["lesion_id"] == "ISIC_7"
    assert row["image_id"] == "ISIC_7"
    assert row["patient_id"] is None or pd.isna(row["patient_id"])


def test_pad_lesion_id_is_scoped_by_patient() -> None:
    out = harmonise(
        "padufes20",
        pad_frame({"img_id": "a.png", "patient_id": "PAT_1", "lesion_id": "5"},
                  {"img_id": "b.png", "patient_id": "PAT_2", "lesion_id": "5"}),
    )
    assert out["lesion_id"].nunique() == 2
    assert _row(out)["patient_id"] == "PAT_1"


# ---- Output contract -----------------------------------------------------------------

def test_output_has_lesion_fields_and_keeps_raw_label_and_rule() -> None:
    raw = isic_frame(
        {"isic_id": "ISIC_11", "diagnosis_3": "Melanoma, NOS", "diagnosis_1": "Malignant",
         "diagnosis_2": "Malignant melanocytic proliferations"},
        {"isic_id": "ISIC_12", "diagnosis_3": "Nevus"},
    )
    out = harmonise("isic2019", raw)
    assert len(out) == len(raw)
    assert list(out.columns) == list(LESION_FIELDS) + list(EXTRA_COLUMNS)
    assert list(out["raw_label"]) == ["Melanoma, NOS", "Nevus"]
    assert all(isinstance(r, str) and r for r in out["mapping_rule"])
    assert all(isinstance(r, str) and r for r in out["source_columns"])
    for record in out.to_dict(orient="records"):
        Lesion(**{k: record[k] for k in LESION_FIELDS})


def test_unseen_benign_diagnosis_2_with_missing_diagnosis_3_raises() -> None:
    # The fallback only covers the diagnosis_2 groups seen in the real files.
    # A new benign group must raise, not be recoded to NONE silently.
    with pytest.raises(UnknownLabel, match="Benign - Brand new group"):
        harmonise(
            "isic2019",
            isic_frame({"diagnosis_3": None, "diagnosis_1": "Benign",
                        "diagnosis_2": "Benign - Brand new group"}),
        )


def test_benign_missing_diagnosis_3_is_none_by_hierarchy() -> None:
    out = harmonise(
        "isic2019",
        isic_frame({"diagnosis_3": None, "diagnosis_1": "Benign",
                    "diagnosis_2": "Benign soft tissue proliferations - Vascular"}),
    )
    row = _row(out)
    assert row["subtype"] == "NONE" and row["y"] == 0
    assert row["usable_for"] == "all"
    assert "diagnosis_3" in row["mapping_rule"]


# ---- Real data (cluster only): T8.6 and T8.7 ----------------------------------------

RAW = Path(os.environ.get("TRIAGE_RAW", f"/scratch/{os.environ.get('USER', '')}/triage/raw"))


def _isic_collection_frame(collection: str) -> pd.DataFrame:
    rows = []
    for page in sorted((RAW / "isic_api" / f"collection_{collection}").glob("page_*.json")):
        for item in json.loads(page.read_text())["results"]:
            clin = item["metadata"].get("clinical", {})
            rows.append({
                "isic_id": item["isic_id"],
                "lesion_id": clin.get("lesion_id"),
                "patient_id": clin.get("patient_id"),
                "diagnosis_1": clin.get("diagnosis_1"),
                "diagnosis_2": clin.get("diagnosis_2"),
                "diagnosis_3": clin.get("diagnosis_3"),
                "diagnosis_confirm_type": clin.get("diagnosis_confirm_type"),
            })
    return pd.DataFrame(rows)


def _milk_frame() -> pd.DataFrame:
    truth = _isic_collection_frame("425")
    meta = pd.read_csv(RAW / "milk10k" / "MILK10k_Training_Metadata.csv", dtype=str)
    meta = meta[["isic_id", "image_type", "skin_tone_class"]]
    joined = truth.merge(meta, on="isic_id", how="inner", validate="one_to_one")
    assert len(joined) == 10480, f"expected 10,480 MILK10k images, got {len(joined)}"
    return joined.drop(columns=["patient_id"])


def _lesion_counts(out: pd.DataFrame) -> dict[str, int]:
    usable = out[out["usable_for"] != "excluded"]
    counts = {
        sub: int(usable[usable["subtype"] == sub]["lesion_id"].nunique())
        for sub in ("MEL", "BCC", "SCC", "AK", "NONE")
    }
    counts["excluded"] = int(out[out["usable_for"] == "excluded"]["lesion_id"].nunique())
    return counts


@pytest.mark.real
def test_t8_6_real_isic2019_image_counts() -> None:
    out = harmonise("isic2019", _isic_collection_frame("65"))
    usable = out[out["usable_for"] != "excluded"]
    counts = {sub: int((usable["subtype"] == sub).sum()) for sub in ("MEL", "BCC", "SCC", "AK", "NONE")}
    counts["excluded"] = int((out["usable_for"] == "excluded").sum())
    assert counts == {"MEL": 4522, "BCC": 3323, "SCC": 628, "AK": 867, "NONE": 15988, "excluded": 3}


@pytest.mark.real
def test_t8_7_real_milk10k_lesion_counts() -> None:
    out = harmonise("milk10k", _milk_frame())
    # one subtype and one usable_for per lesion, across both of its images
    per_lesion = out.groupby("lesion_id")[["subtype", "usable_for"]].nunique()
    assert (per_lesion == 1).all().all(), "a lesion has conflicting labels across images"
    counts = _lesion_counts(out)
    assert counts == {"MEL": 436, "BCC": 2522, "SCC": 653, "AK": 123, "NONE": 1476, "excluded": 30}
