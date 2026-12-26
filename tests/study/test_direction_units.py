"""PAD-UFES-20 target units (review-15 F5): duplicate clusters, lesion keys, patients and images, by type, with shares and
the mix term. Labels and split membership only. Synthetic frames here; the real counts come from the CLI job.
"""
from __future__ import annotations

import pandas as pd
import pytest

from triage.study import direction as d
from triage.study import direction_units as du


def _meta(rows):
    return pd.DataFrame(rows, columns=["img_id", "diagnostic", "biopsed", "patient_id", "lesion_id"])


def _split(rows):
    # the registered split holds the composite PAD lesion key patient|lesion in lesion_id
    frame = pd.DataFrame(rows, columns=["image_id", "split", "cluster_id", "patient_id", "lesion_id"])
    frame["lesion_id"] = frame["patient_id"] + "|" + frame["lesion_id"]
    return frame


def _fixture():
    meta = _meta([
        ("i1", "MEL", "True", "p1", "l1"),
        ("i2", "MEL", "True", "p1", "l1"),   # same cluster, same lesion: one cluster, one lesion key, two images
        ("i3", "BCC", "True", "p2", "l2"),
        ("i4", "SCC", "True", "p3", "l3"),   # cluster c2 holds a BCC and an SCC image: counted under both types
        ("i5", "BCC", "False", "p4", "l4"),  # not biopsy-confirmed: excluded and counted as excluded
        ("i6", "NEV", "True", "p5", "l5"),   # not a cancer type: not an eligible unit
    ])
    split = _split([
        ("i1", "pool", "c1", "p1", "l1"),
        ("i2", "test", "c1", "p1", "l1"),
        ("i3", "pool", "c2", "p2", "l2"),
        ("i4", "pool", "c2", "p3", "l3"),
        ("i5", "pool", "c3", "p4", "l4"),
        ("i6", "test", "c4", "p5", "l5"),
    ])
    return meta, split


def test_clusters_are_counted_once_in_distinct_and_once_per_type_they_hold():
    meta, split = _fixture()
    t = du.unit_table(meta, split)
    clusters = t["clusters"]
    assert clusters["by_type"] == {"MEL": 1, "BCC": 1, "SCC": 1}
    assert clusters["sum_by_type"] == 3
    assert clusters["distinct"] == 2
    assert clusters["multi_type_clusters"] == 1


def test_lesion_keys_patients_and_images_are_counted_by_type():
    meta, split = _fixture()
    t = du.unit_table(meta, split)
    assert t["lesion_keys"]["by_type"] == {"MEL": 1, "BCC": 1, "SCC": 1}
    assert t["patients"]["by_type"] == {"MEL": 1, "BCC": 1, "SCC": 1}
    assert t["patients"]["distinct"] == 3
    assert t["images"]["by_type"] == {"MEL": 2, "BCC": 1, "SCC": 1}


def test_excluded_and_non_cancer_rows_are_reported_not_silently_dropped():
    meta, split = _fixture()
    t = du.unit_table(meta, split)
    assert t["excluded"]["not_biopsy_confirmed"] == 1
    assert t["excluded"]["not_a_target_type"] == 1


def test_shares_sum_to_one_over_the_per_type_sum_and_the_mix_term_matches_direction():
    meta, split = _fixture()
    t = du.unit_table(meta, split)
    shares = t["clusters"]["share"]
    assert sum(shares.values()) == pytest.approx(1.0, abs=1e-12)
    s = {"MEL": 0.6, "BCC": 0.3, "SCC": 0.1}
    mr = {"MEL": 0.07, "BCC": 0.004, "SCC": 0.02}
    assert du.mix_term(shares, s, mr) == pytest.approx(d.mix_term(s, shares, mr), abs=1e-12)


def test_an_unknown_diagnosis_raises():
    meta = _meta([("i1", "XYZ", "True", "p1", "l1")])
    split = _split([("i1", "pool", "c1", "p1", "l1")])
    with pytest.raises(ValueError):
        du.unit_table(meta, split)


def test_a_bare_lesion_id_in_the_split_is_refused():
    meta = _meta([("i1", "MEL", "True", "p1", "l1")])
    split = pd.DataFrame([("i1", "pool", "c1", "p1", "l1")],
                         columns=["image_id", "split", "cluster_id", "patient_id", "lesion_id"])
    with pytest.raises(ValueError):
        du.unit_table(meta, split)


def test_a_split_row_with_no_metadata_raises():
    meta = _meta([("i1", "MEL", "True", "p1", "l1")])
    split = _split([("i9", "pool", "c9", "p9", "l9")])
    with pytest.raises(ValueError):
        du.unit_table(meta, split)


def test_the_draft_unit_mix_term_reproduces_the_hand_value():
    # 36 MEL, 646 BCC, 140 SCC units against the DINOv2 full-train source shares and miss rates (direction JSON)
    shares = {"MEL": 36 / 822, "BCC": 646 / 822, "SCC": 140 / 822}
    s = {"MEL": 0.5698296836982968, "BCC": 0.34647201946472017, "SCC": 0.08369829683698297}
    mr = {"MEL": 0.07002561912894961, "BCC": 0.004213483146067416, "SCC": 0.023255813953488372}
    assert du.mix_term(shares, s, mr) == pytest.approx(-0.032970016600376996, abs=1e-9)


def test_patient_composition_counts_each_patient_once_per_type_it_holds():
    # p1 has one MEL cluster; p2 has a BCC cluster; p3 has an SCC cluster that is also held by p2 (one cluster, two
    # patients is not possible in this fixture, so p3's SCC is its own cluster)
    meta, split = _fixture()
    comp = du.patient_composition(meta, split)
    by_patient = {p["patient_id"]: p["counts"] for p in comp}
    assert by_patient["p1"] == {"MEL": 1, "BCC": 0, "SCC": 0}
    assert by_patient["p2"] == {"MEL": 0, "BCC": 1, "SCC": 0}
    assert by_patient["p3"] == {"MEL": 0, "BCC": 0, "SCC": 1}
    assert sum(sum(p["counts"].values()) for p in comp) == 3


def test_a_patient_with_two_types_contributes_to_both():
    meta = _meta([("i1", "BCC", "True", "pA", "l1"), ("i2", "SCC", "True", "pA", "l2")])
    split = _split([("i1", "pool", "c1", "pA", "l1"), ("i2", "test", "c2", "pA", "l2")])
    comp = du.patient_composition(meta, split)
    assert comp == [{"patient_id": "pA", "counts": {"MEL": 0, "BCC": 1, "SCC": 1}}]
