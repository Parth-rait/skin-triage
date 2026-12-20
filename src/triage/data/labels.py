"""Label harmonisation (plan 3.3, Task 8).

Input: one raw DataFrame per dataset, one row per image, with the columns below.
Output: one row per image with the Lesion fields (plan 5.3) plus `raw_label`,
`mapping_rule` and `source_columns`. Raw label, mapped label and rule are always kept.

Raw columns relied on (exact names; the loaders build these frames, see Task 7):

isic2019 (ISIC Archive collection 65 JSON, flattened to one row per image)
    isic_id                    top-level "isic_id"                    -> image_id
    lesion_id                  metadata.clinical.lesion_id            -> lesion_id (blank: image_id is the lesion)
    patient_id                 metadata.clinical.patient_id           -> patient_id
    diagnosis_1, diagnosis_2   metadata.clinical.diagnosis_1 / _2     -> hierarchy checks
    diagnosis_3                metadata.clinical.diagnosis_3          -> label
    diagnosis_confirm_type     metadata.clinical.diagnosis_confirm_type -> confirmed
milk10k (ISIC Archive collection 425 JSON joined to MILK10k Training Metadata on isic_id;
         Training files only, the Test metadata has no labels)
    isic_id, lesion_id         as above (lesion_id is always present)
    image_type                 MILK10k_Training_Metadata.csv image_type -> device
    skin_tone_class            MILK10k_Training_Metadata.csv skin_tone_class -> tone (scale "milk")
    diagnosis_1, _2, _3, diagnosis_confirm_type   as for isic2019
padufes20 (metadata.csv inside the PAD-UFES-20 zip)
    img_id                     -> image_id
    patient_id                 -> patient_id
    lesion_id                  -> lesion_id, scoped as "<patient_id>|<lesion_id>" (ids repeat across patients)
    diagnostic                 -> label (ACK, BCC, MEL, NEV, SCC, SEK)
    biopsed                    -> confirmed ("True" / "False")
    fitspatrick                -> tone (scale "fitzpatrick"); the file spells it this way; blank = unknown
fitzpatrick17k (fitzpatrick17k.csv; labels only, images not yet available)
    md5hash                    -> image_id and lesion_id (no lesion ID, one image per lesion)
    label                      -> label
    fitzpatrick_scale          -> tone (scale "fitzpatrick"); -1 = unknown
    (fitzpatrick_centaur is NOT used: its counts do not match plan 2.1)

Mapping rules for diagnosis_3 are in the tables below. Anything not listed raises UnknownLabel.

Fallback (ISIC and MILK): when diagnosis_3 is missing, the row maps to NONE only if
diagnosis_1 == "Benign" and diagnosis_2 is in BENIGN_DX2_WHEN_DX3_MISSING. Anything else
raises UnknownLabel. Nothing is routed to a pending category. Where each whitelisted group
occurs in the real data: "Benign soft tissue proliferations - Vascular" is on ISIC 2019
(253 images) and on MILK10k (4 images); "Benign soft tissue proliferations - Fibro-histiocytic",
"Inflammatory or infectious diseases", "Benign - Other" and "Exogenous" occur only on MILK10k.
The whitelist is for the human R8 reader to confirm.

Consistency check (M5): when diagnosis_3 is present, a Malignant diagnosis_1 may not map to
NONE or AK, and a Benign diagnosis_1 may not map to MEL, BCC or SCC. Either case raises
HierarchyConflict. The real data has no such rows.

Exclusions (plan 3.3): every excluded row has y = None, usable_for = "excluded" and
subtype = "NONE" (the Lesion Literal has no EXCLUDED value; records.py is unchanged).
Counts must therefore filter on usable_for or y, never on subtype alone.

Device: ISIC 2019 takes the archive's image_type when that column is present (dermoscopic ->
dermoscopy, clinical: close-up -> clinical; any other value raises). If the column is
absent, every ISIC 2019 image is assumed to be dermoscopy. The real archive reports
"dermoscopic" for all 25,331 images (test_l2_real_isic2019_archive_image_type_is_dermoscopic).

Lesion key for PAD-UFES-20 is provisional (decision 2026-12-20-07); Task 9 splits PAD by patient.
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from triage.records import Lesion

LESION_FIELDS: tuple[str, ...] = (
    "image_id",
    "lesion_id",
    "patient_id",
    "dataset",
    "device",
    "y",
    "subtype",
    "confirmed",
    "usable_for",
    "exclude_reason",
    "tone_scale",
    "tone_value",
    "tone_group",
)
EXTRA_COLUMNS: tuple[str, ...] = ("raw_label", "mapping_rule", "source_columns")
OUTPUT_COLUMNS: tuple[str, ...] = LESION_FIELDS + EXTRA_COLUMNS

NAMES: tuple[str, ...] = ("isic2019", "milk10k", "padufes20", "fitzpatrick17k")
NOT_YET_MAPPED: tuple[str, ...] = ("ddi", "midas")

# Kinds used in the tables.
MEL, BCC, SCC, AK, NONE, EXCLUDE = "MEL", "BCC", "SCC", "AK", "NONE", "EXCLUDE"

REASON_ATYPICAL = "atypical melanocytic neoplasm (plan 3.3 [my call]: excluded)"
REASON_METASTASIS = "melanoma metastasis (plan 3.3 [my call]: excluded)"
REASON_COLLISION = "collision lesion (plan 3.3 [my call]: excluded)"
REASON_MF = "mycosis fungoides (plan 3.3: excluded)"
REASON_KS = "kaposi sarcoma (plan 3.3: excluded)"

# ISIC 2019 diagnosis_3 (collection 65). Counts checked against T8.6.
ISIC_DX3: dict[str, tuple[str, str | None]] = {
    "Melanoma, NOS": (MEL, None),
    "Melanoma in situ": (MEL, None),
    "Melanoma Invasive": (MEL, None),
    "Basal cell carcinoma": (BCC, None),
    "Squamous cell carcinoma, NOS": (SCC, None),
    "Solar or actinic keratosis": (AK, None),
    "Nevus": (NONE, None),
    "Seborrheic keratosis": (NONE, None),
    "Pigmented benign keratosis": (NONE, None),
    "Dermatofibroma": (NONE, None),
    "Solar lentigo": (NONE, None),
    "Epidermal nevus": (NONE, None),
    "Atypical melanocytic neoplasm": (EXCLUDE, REASON_ATYPICAL),
}

# MILK10k diagnosis_3 (collection 425). Counts checked against T8.7.
MILK_DX3: dict[str, tuple[str, str | None]] = {
    "Melanoma in situ": (MEL, None),
    "Melanoma Invasive": (MEL, None),
    "Basal cell carcinoma": (BCC, None),
    "Squamous cell carcinoma, Invasive": (SCC, None),
    "Squamous cell carcinoma in situ": (SCC, None),
    "Keratoacanthoma": (SCC, None),
    "Solar or actinic keratosis": (AK, None),
    "Melanoma metastasis": (EXCLUDE, REASON_METASTASIS),
    "Nevus": (NONE, None),
    "Seborrheic keratosis": (NONE, None),
    "Lichen planus like keratosis": (NONE, None),
    "Solar lentigo": (NONE, None),
    "Dermatofibroma": (NONE, None),
    "Hemangioma": (NONE, None),
    "Angiokeratoma": (NONE, None),
    "Mucosal melanotic macule": (NONE, None),
    "Pyogenic granuloma": (NONE, None),
    "Clear cell acanthoma": (NONE, None),
    "Juvenile xanthogranuloma": (NONE, None),
    "Porokeratosis": (NONE, None),
    "Trichoblastoma": (NONE, None),
    "Ink-spot lentigo": (NONE, None),
    "Infundibular or epidermal cyst": (NONE, None),
    "Sebaceous hyperplasia": (NONE, None),
    "Mastocytosis": (NONE, None),
    "Molluscum": (NONE, None),
    "Supernumerary nipple": (NONE, None),
}

PAD_DX: dict[str, tuple[str, str | None]] = {
    "MEL": (MEL, None),
    "BCC": (BCC, None),
    "SCC": (SCC, None),
    "ACK": (AK, None),
    "NEV": (NONE, None),
    "SEK": (NONE, None),
}

# Fitzpatrick17k `label` (114 distinct values in the file). Malignant partition
# labels are all listed here; benign and non-neoplastic labels are NONE.
FITZ_DX: dict[str, tuple[str, str | None]] = {
    "melanoma": (MEL, None),
    "malignant melanoma": (MEL, None),
    "superficial spreading melanoma ssm": (MEL, None),
    "lentigo maligna": (MEL, None),  # plan 3.3 lists it under MEL
    "basal cell carcinoma": (BCC, None),
    "basal cell carcinoma morpheiform": (BCC, None),
    "solid cystic basal cell carcinoma": (BCC, None),
    "squamous cell carcinoma": (SCC, None),
    "actinic keratosis": (AK, None),
    "mycosis fungoides": (EXCLUDE, REASON_MF),
    "kaposi sarcoma": (EXCLUDE, REASON_KS),
}
_FITZ_NONE: tuple[str, ...] = (
    "acanthosis nigricans", "acne", "acne vulgaris",
    "acquired autoimmune bullous diseaseherpes gestationis", "acrodermatitis enteropathica",
    "allergic contact dermatitis", "aplasia cutis", "becker nevus", "behcets disease",
    "calcinosis cutis", "cheilitis", "congenital nevus", "dariers disease", "dermatofibroma",
    "dermatomyositis", "disseminated actinic porokeratosis", "drug eruption",
    "drug induced pigmentary changes", "dyshidrotic eczema", "eczema", "ehlers danlos syndrome",
    "epidermal nevus", "epidermolysis bullosa", "erythema annulare centrifigum",
    "erythema elevatum diutinum", "erythema multiforme", "erythema nodosum",
    "factitial dermatitis", "fixed eruptions", "folliculitis", "fordyce spots",
    "granuloma annulare", "granuloma pyogenic", "hailey hailey disease", "halo nevus",
    "hidradenitis", "ichthyosis vulgaris", "incontinentia pigmenti", "juvenile xanthogranuloma",
    "keloid", "keratosis pilaris", "langerhans cell histiocytosis", "lichen amyloidosis",
    "lichen planus", "lichen simplex", "livedo reticularis", "lupus erythematosus",
    "lupus subacute", "lyme disease", "lymphangioma", "milia", "mucinosis", "mucous cyst",
    "myiasis", "naevus comedonicus", "necrobiosis lipoidica", "nematode infection",
    "neurodermatitis", "neurofibromatosis", "neurotic excoriations", "neutrophilic dermatoses",
    "nevocytic nevus", "nevus sebaceous of jadassohn", "papilomatosis confluentes and reticulate",
    "paronychia", "pediculosis lids", "perioral dermatitis", "photodermatoses", "pilar cyst",
    "pilomatricoma", "pityriasis lichenoides chronica", "pityriasis rosea",
    "pityriasis rubra pilaris", "porokeratosis actinic", "porokeratosis of mibelli", "porphyria",
    "port wine stain", "prurigo nodularis", "psoriasis", "pustular psoriasis",
    "pyogenic granuloma", "rhinophyma", "rosacea", "sarcoidosis", "scabies", "scleroderma",
    "scleromyxedema", "seborrheic dermatitis", "seborrheic keratosis", "stasis edema",
    "stevens johnson syndrome", "striae", "sun damaged skin", "syringoma", "telangiectases",
    "tick bite", "tuberous sclerosis", "tungiasis", "urticaria", "urticaria pigmentosa",
    "vitiligo", "xanthomas", "xeroderma pigmentosum",
)
FITZ_DX.update({label: (NONE, None) for label in _FITZ_NONE})

# diagnosis_2 groups observed on rows with diagnosis_3 missing and diagnosis_1 == "Benign"
# (ISIC 2019: 253 images; MILK10k: 63 lesions). Each is a benign, non-cancer group. Any other
# benign diagnosis_2 raises UnknownLabel.
BENIGN_DX2_WHEN_DX3_MISSING: frozenset[str] = frozenset({
    "Benign soft tissue proliferations - Vascular",
    "Benign soft tissue proliferations - Fibro-histiocytic",
    "Inflammatory or infectious diseases",
    "Benign - Other",
    "Exogenous",
})

# ISIC / MILK confirmation types. Only histopathology counts as confirmed.
CONFIRM_TYPES: dict[str, bool] = {
    "histopathology": True,
    "serial imaging showing no change": False,
    "single image expert consensus": False,
    "confocal microscopy with consensus dermoscopy": False,
    "single contributor clinical assessment": False,
}

MILK_DEVICE: dict[str, str] = {"dermoscopic": "dermoscopy", "clinical: close-up": "clinical"}

REQUIRED: dict[str, tuple[str, ...]] = {
    "isic2019": (
        "isic_id", "lesion_id", "patient_id", "diagnosis_1", "diagnosis_2", "diagnosis_3",
        "diagnosis_confirm_type",
    ),
    "milk10k": (
        "isic_id", "lesion_id", "image_type", "skin_tone_class", "diagnosis_1", "diagnosis_2",
        "diagnosis_3", "diagnosis_confirm_type",
    ),
    "padufes20": ("img_id", "patient_id", "lesion_id", "diagnostic", "biopsed", "fitspatrick"),
    "fitzpatrick17k": ("md5hash", "label", "fitzpatrick_scale"),
}
SOURCE_COLUMNS: dict[str, str] = {name: ",".join(cols) for name, cols in REQUIRED.items()}

TONE_GROUPS_FITZ: dict[int, str] = {
    1: "F:I-II", 2: "F:I-II", 3: "F:III-IV", 4: "F:III-IV", 5: "F:V-VI", 6: "F:V-VI",
}
# MILK10k tone (0 = darkest, 5 = lightest). Provisional, decision 2026-12-20-06.
TONE_GROUPS_MILK: dict[int, str] = {
    0: "M:0-1", 1: "M:0-1", 2: "M:2-3", 3: "M:2-3", 4: "M:4-5", 5: "M:4-5",
}


class UnknownLabel(ValueError):
    """A raw label or code that Task 8 has no rule for. Names the dataset and the value."""

    def __init__(self, name: str, label: object) -> None:
        self.name = name
        self.label = label
        super().__init__(f"unknown raw label for {name}: {label!r}")


class HierarchyConflict(ValueError):
    """diagnosis_1 disagrees with the subtype that diagnosis_3 maps to (M5)."""

    def __init__(self, name: str, d1: str, d3: str, kind: str) -> None:
        super().__init__(
            f"{name}: diagnosis_1={d1!r} conflicts with diagnosis_3={d3!r} mapped to {kind}"
        )


def _clean(value: Any) -> str | None:
    """None, pd.NA and NaN, and blank strings, all become None. Everything else is a stripped string."""
    if value is None or value is pd.NA:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    return text or None


def _int_or_none(value: Any, name: str, column: str) -> int | None:
    text = _clean(value)
    if text is None:
        return None
    try:
        number = float(text)
    except ValueError as exc:
        raise UnknownLabel(name, f"{column}={value!r}") from exc
    if not number.is_integer():
        raise UnknownLabel(name, f"{column}={value!r}")
    return int(number)


def _require(raw: pd.DataFrame, name: str) -> None:
    missing = [c for c in REQUIRED[name] if c not in raw.columns]
    if missing:
        raise ValueError(f"{name}: raw frame is missing columns {missing}")


def _fitz_group(scale: int | None) -> tuple[str | None, str | None]:
    """Returns (tone_scale, tone_group). Unknown tone gives (None, None)."""
    if scale is None or scale == -1:
        return None, None
    if scale not in TONE_GROUPS_FITZ:
        raise UnknownLabel("fitzpatrick", scale)
    return "fitzpatrick", TONE_GROUPS_FITZ[scale]


def _record(
    *,
    dataset: str,
    image_id: str,
    lesion_id: str,
    patient_id: str | None,
    device: str,
    kind: str,
    reason: str | None,
    confirmed: bool,
    tone_scale: str | None,
    tone_value: int | None,
    tone_group: str | None,
    raw_label: str,
    rule: str,
    source_columns: str,
) -> dict[str, Any]:
    if kind == EXCLUDE:
        subtype, y, usable = NONE, None, "excluded"
    elif kind == AK:
        subtype, y, usable = AK, 0, "train_only"
        reason = None
    elif kind == NONE:
        subtype, y, usable = NONE, 0, "all"
        reason = None
    else:
        subtype, y, usable = kind, 1, "all"
        reason = None
    record: dict[str, Any] = {
        "image_id": image_id,
        "lesion_id": lesion_id,
        "patient_id": patient_id,
        "dataset": dataset,
        "device": device,
        "y": y,
        "subtype": subtype,
        "confirmed": bool(confirmed),
        "usable_for": usable,
        "exclude_reason": reason,
        "tone_scale": tone_scale,
        "tone_value": tone_value,
        "tone_group": tone_group,
        "raw_label": raw_label,
        "mapping_rule": rule,
        "source_columns": source_columns,
    }
    # Validates the Lesion fields; raises on any inconsistency.
    Lesion(**{k: record[k] for k in LESION_FIELDS})
    return record


def _frame(records: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(records, columns=list(OUTPUT_COLUMNS), dtype=object)


def _confirmed(name: str, value: Any) -> bool:
    text = _clean(value)
    if text is None:
        return False
    if text not in CONFIRM_TYPES:
        raise UnknownLabel(name, f"diagnosis_confirm_type={value!r}")
    return CONFIRM_TYPES[text]


def _archive_rows(name: str, raw: pd.DataFrame) -> list[dict[str, Any]]:
    """ISIC 2019 and MILK10k: diagnosis_3 table, collisions, and the diagnosis_3-missing rule."""
    table = ISIC_DX3 if name == "isic2019" else MILK_DX3
    source = SOURCE_COLUMNS[name]
    records: list[dict[str, Any]] = []
    for row in raw.to_dict(orient="records"):
        image_id = _clean(row["isic_id"])
        if image_id is None:
            raise ValueError(f"{name}: a row has no isic_id")
        lesion = _clean(row["lesion_id"]) or image_id
        patient = _clean(row["patient_id"]) if "patient_id" in row else None
        d1, d2, d3 = _clean(row["diagnosis_1"]), _clean(row["diagnosis_2"]), _clean(row["diagnosis_3"])
        confirmed = _confirmed(name, row["diagnosis_confirm_type"])

        if name == "milk10k":
            device_raw = _clean(row["image_type"])
            if device_raw not in MILK_DEVICE:
                raise UnknownLabel(name, f"image_type={device_raw!r}")
            device = MILK_DEVICE[device_raw]
            tone_value = _int_or_none(row["skin_tone_class"], name, "skin_tone_class")
            if tone_value is not None and not 0 <= tone_value <= 5:
                raise UnknownLabel(name, f"skin_tone_class={tone_value}")
            tone_scale = "milk" if tone_value is not None else None
            # Provisional bins, decision 2026-12-20-06 (not yet approved by a human).
            tone_group = TONE_GROUPS_MILK[tone_value] if tone_value is not None else None
        else:
            if "image_type" in row:
                device_raw = _clean(row["image_type"])
                if device_raw not in MILK_DEVICE:
                    raise UnknownLabel(name, f"image_type={device_raw!r}")
                device = MILK_DEVICE[device_raw]
            else:
                device = "dermoscopy"  # assumption (module docstring): ISIC 2019 is all dermoscopic
            tone_scale = tone_value = tone_group = None

        if d2 is not None and d2.startswith("Collision"):
            label = d3 if d3 is not None else f"(diagnosis_3 missing) {d2}"
            records.append(_record(
                dataset=name, image_id=image_id, lesion_id=lesion, patient_id=patient,
                device=device, kind=EXCLUDE, reason=f"{REASON_COLLISION}: {d2}",
                confirmed=confirmed, tone_scale=tone_scale, tone_value=tone_value,
                tone_group=tone_group, raw_label=label,
                rule="diagnosis_2 collision -> excluded", source_columns=source,
            ))
            continue

        if d3 is not None:
            if d3 not in table:
                raise UnknownLabel(name, d3)
            kind, reason = table[d3]
            # M5: the hierarchy must agree with the mapped subtype.
            if d1 == "Malignant" and kind in (NONE, AK):
                raise HierarchyConflict(name, d1, d3, kind)
            if d1 == "Benign" and kind in (MEL, BCC, SCC):
                raise HierarchyConflict(name, d1, d3, kind)
            records.append(_record(
                dataset=name, image_id=image_id, lesion_id=lesion, patient_id=patient,
                device=device, kind=kind, reason=reason, confirmed=confirmed,
                tone_scale=tone_scale, tone_value=tone_value, tone_group=tone_group,
                raw_label=d3, rule=f"diagnosis_3 -> {kind}", source_columns=source,
            ))
            continue

        # diagnosis_3 missing. Only a whitelisted benign diagnosis_2 maps to NONE (H1: anything
        # else raises and names diagnosis_1 and diagnosis_2; nothing goes to a pending category).
        label = f"(diagnosis_3 missing) diagnosis_1={d1}; diagnosis_2={d2}"
        if d1 != "Benign" or d2 not in BENIGN_DX2_WHEN_DX3_MISSING:
            raise UnknownLabel(name, label)
        records.append(_record(
            dataset=name, image_id=image_id, lesion_id=lesion, patient_id=patient,
            device=device, kind=NONE, reason=None, confirmed=confirmed,
            tone_scale=tone_scale, tone_value=tone_value, tone_group=tone_group,
            raw_label=label, rule="diagnosis_3 missing; diagnosis_1=Benign, diagnosis_2 whitelisted -> NONE",
            source_columns=source,
        ))
    return records


def _pad_rows(raw: pd.DataFrame) -> list[dict[str, Any]]:
    name = "padufes20"
    records: list[dict[str, Any]] = []
    for row in raw.to_dict(orient="records"):
        image_id = _clean(row["img_id"])
        patient = _clean(row["patient_id"])
        lesion_raw = _clean(row["lesion_id"])
        if image_id is None or patient is None or lesion_raw is None:
            raise ValueError(f"{name}: a row is missing img_id, patient_id or lesion_id")
        label = _clean(row["diagnostic"])
        if label not in PAD_DX:
            raise UnknownLabel(name, label)
        kind, reason = PAD_DX[label]
        biopsed = _clean(row["biopsed"])
        if biopsed not in ("True", "False"):
            raise UnknownLabel(name, f"biopsed={row['biopsed']!r}")
        tone_value = _int_or_none(row["fitspatrick"], name, "fitspatrick")
        tone_scale, tone_group = _fitz_group(tone_value)
        records.append(_record(
            dataset=name, image_id=image_id, lesion_id=f"{patient}|{lesion_raw}",
            patient_id=patient, device="clinical", kind=kind, reason=reason,
            confirmed=biopsed == "True", tone_scale=tone_scale, tone_value=tone_value,
            tone_group=tone_group, raw_label=label, rule=f"diagnostic -> {kind}",
            source_columns=SOURCE_COLUMNS[name],
        ))
    return records


def _fitz_rows(raw: pd.DataFrame) -> list[dict[str, Any]]:
    name = "fitzpatrick17k"
    records: list[dict[str, Any]] = []
    for row in raw.to_dict(orient="records"):
        image_id = _clean(row["md5hash"])
        if image_id is None:
            raise ValueError(f"{name}: a row has no md5hash")
        label = _clean(row["label"])
        if label not in FITZ_DX:
            raise UnknownLabel(name, label)
        kind, reason = FITZ_DX[label]
        tone_value = _int_or_none(row["fitzpatrick_scale"], name, "fitzpatrick_scale")
        if tone_value == -1:  # the file's code for "unknown tone"
            tone_value = None
        tone_scale, tone_group = _fitz_group(tone_value)
        records.append(_record(
            dataset=name, image_id=image_id, lesion_id=image_id, patient_id=None,
            device="clinical", kind=kind, reason=reason, confirmed=False,
            tone_scale=tone_scale, tone_value=tone_value, tone_group=tone_group,
            raw_label=label, rule=f"label -> {kind}", source_columns=SOURCE_COLUMNS[name],
        ))
    return records


def harmonise(name: str, raw: pd.DataFrame) -> pd.DataFrame:
    """Map one raw frame to Lesion rows. Keeps every row; raises on any unknown label."""
    if name in NOT_YET_MAPPED:
        raise NotImplementedError("map by name on arrival; send every new name to review")
    if name not in NAMES:
        raise ValueError(f"unknown dataset name: {name!r}")
    _require(raw, name)
    if name in ("isic2019", "milk10k"):
        records = _archive_rows(name, raw)
    elif name == "padufes20":
        records = _pad_rows(raw)
    else:
        records = _fitz_rows(raw)
    return _frame(records)
