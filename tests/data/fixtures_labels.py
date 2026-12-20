"""Small synthetic raw frames for Task 8. No real rows are copied here.

Column names match the raw columns listed at the top of src/triage/data/labels.py.
"""

from __future__ import annotations

import pandas as pd

ISIC_DEFAULT: dict = {
    "isic_id": "ISIC_9000001",
    "lesion_id": None,
    "patient_id": None,
    "diagnosis_1": "Benign",
    "diagnosis_2": "Benign melanocytic proliferations",
    "diagnosis_3": "Nevus",
    "diagnosis_confirm_type": "histopathology",
}

MILK_DEFAULT: dict = {
    "isic_id": "ISIC_9100001",
    "lesion_id": "IL_9000001",
    "image_type": "dermoscopic",
    "skin_tone_class": 2,
    "diagnosis_1": "Benign",
    "diagnosis_2": "Benign melanocytic proliferations",
    "diagnosis_3": "Nevus",
    "diagnosis_confirm_type": "histopathology",
}

PAD_DEFAULT: dict = {
    "img_id": "PAT_1_1_1.png",
    "patient_id": "PAT_1",
    "lesion_id": "1",
    "diagnostic": "NEV",
    "biopsed": "False",
    "fitspatrick": "2.0",
}

FITZ_DEFAULT: dict = {
    "md5hash": "0123456789abcdef0123456789abcdef",
    "label": "psoriasis",
    "fitzpatrick_scale": "2",
}


def isic_frame(*rows: dict) -> pd.DataFrame:
    return pd.DataFrame([{**ISIC_DEFAULT, **r} for r in rows])


def milk_frame(*rows: dict) -> pd.DataFrame:
    return pd.DataFrame([{**MILK_DEFAULT, **r} for r in rows])


def pad_frame(*rows: dict) -> pd.DataFrame:
    return pd.DataFrame([{**PAD_DEFAULT, **r} for r in rows])


def fitz_frame(*rows: dict) -> pd.DataFrame:
    return pd.DataFrame([{**FITZ_DEFAULT, **r} for r in rows])
