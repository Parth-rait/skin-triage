"""Eligible MILK10k counts (all draw-0 rows: pool and test, ruling 1) and the O-7 device-pair check (labels only)."""
from __future__ import annotations

import pandas as pd
import pytest

from triage.study import power_run as pr


def _labelled(rows):
    base = {"dataset": "milk10k", "usable_for": "all", "confirmed": True, "device": "dermoscopy"}
    return pd.DataFrame([{**base, **r} for r in rows])


def test_eligible_counts_use_pool_and_test_not_the_test_half_alone():
    labelled = _labelled([
        {"image_id": "A", "lesion_id": "LA", "subtype": "MEL", "y": 1},
        {"image_id": "B", "lesion_id": "LB", "subtype": "BCC", "y": 1},
        {"image_id": "C", "lesion_id": "LC", "subtype": "SCC", "y": 1},
    ])
    split = pd.DataFrame({"image_id": ["A", "B", "C"], "lesion_id": ["LA", "LB", "LC"],
                          "cluster_id": ["CA", "CB", "CC"], "split": ["pool", "test", "pool"]})
    counts = pr.eligible_milk_counts(labelled, split)
    assert counts["MEL"] == 1 and counts["BCC"] == 1 and counts["SCC"] == 1
    assert counts["total"] == 3


def test_eligible_counts_count_one_image_per_duplicate_cluster():
    labelled = _labelled([
        {"image_id": "A", "lesion_id": "LA", "subtype": "BCC", "y": 1},
        {"image_id": "B", "lesion_id": "LB", "subtype": "BCC", "y": 1},
    ])
    split = pd.DataFrame({"image_id": ["A", "B"], "lesion_id": ["LA", "LB"],
                          "cluster_id": ["SAME", "SAME"], "split": ["test", "pool"]})
    assert pr.eligible_milk_counts(labelled, split)["BCC"] == 1


def test_eligible_counts_leave_out_unconfirmed_and_non_cancers():
    labelled = _labelled([
        {"image_id": "A", "lesion_id": "LA", "subtype": "BCC", "y": 1, "confirmed": False},
        {"image_id": "B", "lesion_id": "LB", "subtype": "NONE", "y": 0},
    ])
    split = pd.DataFrame({"image_id": ["A", "B"], "lesion_id": ["LA", "LB"],
                          "cluster_id": ["CA", "CB"], "split": ["test", "pool"]})
    assert pr.eligible_milk_counts(labelled, split)["total"] == 0


def test_device_pairs_count_lesions_with_exactly_one_of_each_camera_and_list_the_exceptions():
    labelled = _labelled([
        {"image_id": "D1", "lesion_id": "L1", "device": "dermoscopy"},
        {"image_id": "C1", "lesion_id": "L1", "device": "clinical"},
        {"image_id": "D2", "lesion_id": "L2", "device": "dermoscopy"},
        {"image_id": "D2b", "lesion_id": "L2", "device": "dermoscopy"},
        {"image_id": "C2", "lesion_id": "L2", "device": "clinical"},
        {"image_id": "D3", "lesion_id": "L3", "device": "dermoscopy"},
    ])
    out = pr.device_pair_counts(labelled, lesion_col="lesion_id")
    assert out["lesions"] == 3
    assert out["exactly_one_each"] == 1
    assert out["exceptions"] == {"two_dermoscopic_or_two_clinical": 1, "missing_one_camera": 1}


def test_device_pairs_refuse_an_unknown_camera_label():
    labelled = _labelled([{"image_id": "X", "lesion_id": "LX", "device": "phone"}])
    with pytest.raises(ValueError):
        pr.device_pair_counts(labelled, lesion_col="lesion_id")
