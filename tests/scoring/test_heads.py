"""Tests for the heads and the simple baseline (plan.md Task 12). Synthetic data only; real checks are in the run.

T12.1 scores in 0-1 and a rerun is identical. T12.2 non-train rows raise LeakageError. T12.3 the five
seeds differ. T12.4 shuffled labels give out-of-sample AUROC near 0.5, and scoring in-sample is caught.
T12.5 out_of_fold never scores a group with a head that saw it, including groups that span two lesion IDs.
R12 fixes: primary rule (decision 2026-12-21-16), group keying, split and target hash checks, pipeline hash.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from triage.data.splits import LeakageError
from triage.scoring import heads as heads_module
from triage.scoring.classic import CLASSIC_NAMES, classic_features
from triage.scoring.heads import SEEDS, SUBTYPES, fit_heads, join_features, out_of_fold

# T12.4 parameters: d is half of n, so an in-sample scorer overfits pure noise while an out-of-fold scorer does not.
# Probe on Plaksha, job 23497 (seed 4, the test's data): d=280 gave shuffled out-of-fold AUROC 0.441, which fails
# the 0.45-0.55 check on correct code; d=150 gave 0.488 shuffled, 0.431 out-of-fold, and an in-sample gap of 0.347.
# Chosen from that probe, not tuned on the test outcome.
T124_N_GROUPS = 300
T124_D = 150
T124_MIN_GAP = 0.10


def make_rows(n_groups: int = 300, per_group: int = 2, d: int = 8, signal: float = 1.5, seed: int = 0):
    """Lesions with `per_group` photos each. Every row is a training row from ISIC 2019."""
    rng = np.random.default_rng(seed)
    group_of = np.repeat(np.arange(n_groups), per_group)
    y_group = rng.integers(0, 2, n_groups)
    y = y_group[group_of]
    X = rng.normal(size=(len(y), d))
    X[:, 0] += signal * y
    n = len(y)
    subtype = np.where(
        y == 1,
        rng.choice(["MEL", "BCC", "SCC"], n),
        rng.choice(["NONE", "AK"], n),
    )
    labels = pd.DataFrame({
        "dataset": "isic2019",
        "image_id": [f"ISIC_{i:07d}" for i in range(n)],
        "lesion_id": [f"ISIC_L{g:06d}" for g in group_of],
        "group": [f"G{g:06d}" for g in group_of],
        "cluster_id": [f"C{i:06d}" for i in range(n)],
        "split": "train",
        "subtype": subtype,
        "y": y,
        "usable_for": np.where(subtype == "AK", "train_only", "all"),
    })
    return X, labels


def split_some_lesions(labels: pd.DataFrame, every: int = 3) -> pd.DataFrame:
    """Every `every`-th group (two photos each) has its second photo under a second lesion ID."""
    labels = labels.copy()
    group_number = labels["group"].str[1:].astype(int)
    second_photo = labels.groupby("group").cumcount() == 1
    odd = (group_number % every == 0) & second_photo
    labels.loc[odd, "lesion_id"] = labels.loc[odd, "lesion_id"] + "b"
    return labels


def test_t12_1_scores_in_unit_interval_and_rerun_identical():
    X, labels = make_rows()
    heads = fit_heads(X, labels, seeds=SEEDS)
    score = heads.score(X)
    assert score.shape == (len(X),)
    assert np.isfinite(score).all()
    assert score.min() >= 0.0 and score.max() <= 1.0
    probs = heads.class_probs(X)
    assert probs.shape == (len(X), len(SUBTYPES))
    assert np.allclose(probs.sum(axis=1), 1.0)
    again = fit_heads(X, labels, seeds=SEEDS).score(X)
    assert np.array_equal(score, again)


@pytest.mark.parametrize(
    "split, dataset",
    [("calib", "isic2019"), ("test", "isic2019"), ("pool", "milk10k"), ("test", "padufes20")],
)
def test_t12_2_fitting_on_non_train_rows_raises(split, dataset):
    X, labels = make_rows(n_groups=60)
    labels.loc[labels.index[-1], "split"] = split
    labels.loc[labels.index[-1], "dataset"] = dataset
    with pytest.raises(LeakageError):
        fit_heads(X, labels, seeds=SEEDS)


def test_t12_2_missing_split_column_raises():
    X, labels = make_rows(n_groups=60)
    with pytest.raises(LeakageError):
        fit_heads(X, labels.drop(columns=["split"]), seeds=SEEDS)


def test_excluded_rows_raise_and_are_not_filtered():
    X, labels = make_rows(n_groups=60)
    labels.loc[labels.index[0], "usable_for"] = "excluded"
    with pytest.raises(ValueError):
        fit_heads(X, labels, seeds=SEEDS)


def test_t12_3_five_seeds_give_different_scores_for_the_same_photo():
    X, labels = make_rows()
    heads = fit_heads(X, labels, seeds=SEEDS)
    per_seed = heads.per_seed(X)
    assert per_seed.shape == (len(SEEDS), len(X))
    for a in range(len(SEEDS)):
        for b in range(a + 1, len(SEEDS)):
            assert not np.allclose(per_seed[a], per_seed[b]), f"seeds {a} and {b} agree"
    assert np.allclose(heads.score(X), per_seed.mean(axis=0))


# Shuffled-label check (R12 cycle 1 redesign). The old check (300 groups, d=150, window 0.45-0.55) failed on correct
# code in 17 of 48 seed combinations (job 23558): its window was about 1.5 null SD wide. Here the window is derived
# from the null formula. For n1 positives and n0 negatives, a rank AUROC with independent scores has mean 0.5 and
# variance (n0 + n1 + 1) / (12 * n0 * n1) (Mann-Whitney). With 2,000 groups that SD is about 0.013, so the window
# 0.5 +- 4 formula SD is about +-0.052. The formula assumes scores independent of labels, which the out-of-fold
# scores only approximately satisfy: a 48-run sweep (16 data seeds x 3 shuffle seeds, job 23619, commit e26f989)
# measured an SD of 0.018, about 1.4 times the formula (largest |z| 3.76 in formula units). So the window is about
# 2.8 measured SD, not 4, and the margin is thinner than the formula suggests. The sweep had 0 of 48 runs outside
# it. The test itself is deterministic (data seed 4, shuffle seed 99 gives z = 0.85 in that sweep).
# Low d keeps the out-of-fold head from fitting noise, so the null is the only thing measured.
T124_SHUFFLE_GROUPS = 2000
T124_SHUFFLE_D = 5
T124_WINDOW_SD = 4.0


def shuffled_oof_auc(data_seed: int, shuffle_seed: int) -> tuple[float, float]:
    """Out-of-fold AUROC for one photo per lesion with shuffled labels, and the null SD for its label counts."""
    X, labels = make_rows(n_groups=T124_SHUFFLE_GROUPS, per_group=1, d=T124_SHUFFLE_D, signal=0.0, seed=data_seed)
    rng = np.random.default_rng(shuffle_seed)
    shuffled = rng.permutation(labels["y"].to_numpy())  # one shuffled label per lesion (one photo each)
    labels = labels.assign(y=shuffled, subtype=np.where(shuffled == 1, "MEL", "NONE"), usable_for="all")
    scores = out_of_fold(X, labels, folds=5, seeds=SEEDS)
    auc = roc_auc_score(shuffled, scores["score"].to_numpy())
    n1 = int(shuffled.sum())
    n0 = len(shuffled) - n1
    sd = float(np.sqrt((n0 + n1 + 1) / (12 * n0 * n1)))
    return float(auc), sd


def test_t12_4_shuffled_labels_give_out_of_sample_auroc_near_half():
    auc, sd = shuffled_oof_auc(data_seed=4, shuffle_seed=99)
    window = T124_WINDOW_SD * sd
    assert abs(auc - 0.5) <= window, f"shuffled-label out-of-fold AUROC {auc:.3f}, window 0.5 +- {window:.3f}"


def test_t12_4_scoring_in_sample_is_caught_by_a_gap_to_out_of_fold():
    """Power check. Noise features, real labels, d near n: a head that scores its own training rows looks clearly
    better than the out-of-fold score. A scorer that re-uses training rows fails this test."""
    X, labels = make_rows(n_groups=T124_N_GROUPS, per_group=1, d=T124_D, signal=0.0, seed=4)
    oof = out_of_fold(X, labels, folds=5, seeds=SEEDS)
    oof_auc = roc_auc_score(labels["y"].to_numpy(), oof["score"].to_numpy())
    in_sample_auc = roc_auc_score(labels["y"].to_numpy(), fit_heads(X, labels, seeds=SEEDS).score(X))
    assert in_sample_auc - oof_auc >= T124_MIN_GAP, f"in-sample {in_sample_auc:.3f} vs out-of-fold {oof_auc:.3f}"
    assert oof_auc < 0.65, f"out-of-fold AUROC {oof_auc:.3f} on pure noise"


def test_t12_5_out_of_fold_never_scores_a_group_with_a_head_that_saw_it(monkeypatch):
    X, labels = make_rows(n_groups=200)
    labels = split_some_lesions(labels)
    assert labels.groupby("group")["lesion_id"].nunique().max() == 2  # some groups span two lesion IDs
    seen_groups: list[set] = []
    real_fit = heads_module.fit_heads

    def recording_fit(features, lab, seeds=SEEDS):
        seen_groups.append(set(lab["group"]))
        return real_fit(features, lab, seeds=seeds)

    monkeypatch.setattr(heads_module, "fit_heads", recording_fit)
    scores = out_of_fold(X, labels, folds=5, seeds=SEEDS)
    assert len(seen_groups) == 5
    assert len(scores) == len(X)
    for k in range(5):
        held_out = set(scores.loc[scores["fold"] == k, "group"])
        assert held_out, f"fold {k} is empty"
        assert not (seen_groups[k] & held_out), f"fold {k}: a group was both trained on and scored"
    for row_group, fold in zip(labels["group"], scores["fold"], strict=True):
        assert row_group not in seen_groups[fold], "a head scored a group it was trained on"


def test_join_features_is_one_to_one_and_counts_unmatched():
    X, labels = make_rows(n_groups=20)
    feats = pd.DataFrame(X, columns=[f"f{i}" for i in range(X.shape[1])])
    feats.insert(0, "image_id", labels["image_id"].to_numpy())
    feats.insert(1, "pipeline_hash", "h")
    feats.insert(2, "archive", "train")
    extra = feats.iloc[[0]].assign(image_id="ISIC_EXTRA")
    joined, report = join_features(pd.concat([feats, extra]), labels)
    assert len(joined) == len(labels)
    assert report["features_unmatched"] == 1
    assert report["labels_without_features"] == 0
    assert report["pipeline_hashes"] == ["h"]


def test_join_features_rejects_duplicate_image_ids():
    X, labels = make_rows(n_groups=20)
    feats = pd.DataFrame(X, columns=[f"f{i}" for i in range(X.shape[1])])
    feats.insert(0, "image_id", labels["image_id"].to_numpy())
    feats.insert(1, "pipeline_hash", "h")
    feats.insert(2, "archive", "train")
    with pytest.raises(ValueError):
        join_features(pd.concat([feats, feats.iloc[[0]]]), labels)


def test_classic_features_shape_finite_and_deterministic():
    from PIL import Image

    rng = np.random.default_rng(1)
    img = Image.fromarray(rng.integers(0, 256, (120, 160, 3), dtype=np.uint8))
    first = classic_features(img)
    assert first.shape == (len(CLASSIC_NAMES),)
    assert np.isfinite(first).all()
    assert np.array_equal(first, classic_features(img))


def test_classic_lbp_histogram_sums_to_one_and_asymmetry_separates_shapes():
    from PIL import Image

    size = (128, 128)
    yy, xx = np.mgrid[0:size[1], 0:size[0]]
    disc = ((yy - 64) ** 2 + (xx - 64) ** 2 < 30 ** 2)
    symmetric = np.where(disc, 40, 220).astype(np.uint8)
    off_centre = np.where(disc & (xx > 50), 40, 220).astype(np.uint8)
    f_sym = classic_features(Image.fromarray(np.stack([symmetric] * 3, -1)))
    f_off = classic_features(Image.fromarray(np.stack([off_centre] * 3, -1)))
    lbp = [i for i, name in enumerate(CLASSIC_NAMES) if name.startswith("lbp_")]
    assert abs(f_sym[lbp].sum() - 1.0) < 1e-9
    asym = [i for i, name in enumerate(CLASSIC_NAMES) if name.startswith("asym_")]
    assert f_off[asym].mean() > f_sym[asym].mean() + 0.05


def test_one_per_group_keeps_one_image_even_when_a_group_spans_two_lesions():
    import hashlib

    from triage.scoring.heads import one_per_group

    df = pd.DataFrame({"image_id": ["ISIC_1", "ISIC_2", "ISIC_3", "ISIC_9"],
                       "lesion_id": ["L1", "L1b", "L1", "L2"],
                       "group": ["G1", "G1", "G1", "G2"]})
    out = one_per_group(df)
    assert len(out) == 2
    assert set(out["group"]) == {"G1", "G2"}
    keys = {hashlib.sha256(i.encode("utf-8")).hexdigest(): i for i in ["ISIC_1", "ISIC_2", "ISIC_3"]}
    assert out.loc[out["group"] == "G1", "image_id"].item() == keys[min(keys)]


def test_binary_metrics_intervals_bracket_the_point_and_are_reproducible():
    from triage.scoring.heads import binary_metrics

    rng = np.random.default_rng(3)
    y = rng.integers(0, 2, 400)
    s = 0.6 * y + rng.normal(size=400)
    groups = np.arange(400)
    m = binary_metrics(y, s, groups, n_boot=200, seed=0)
    assert m["auroc_ci95"][0] <= m["auroc"] <= m["auroc_ci95"][1]
    assert m["auprc_ci95"][0] <= m["auprc"] <= m["auprc_ci95"][1]
    assert m == binary_metrics(y, s, groups, n_boot=200, seed=0)


def test_binary_metrics_refuses_a_group_that_appears_twice():
    from triage.scoring.heads import binary_metrics

    with pytest.raises(ValueError):
        binary_metrics([0, 1, 0, 1], [0.1, 0.9, 0.2, 0.8], ["G1", "G1", "G2", "G3"], n_boot=10)


def _isic_test_frame() -> pd.DataFrame:
    """Four groups. G1 spans two lesions and both photos are confirmed cancers. G2 is an unconfirmed cancer,
    C is an unconfirmed harmless lesion, D is a confirmed harmless lesion."""
    return pd.DataFrame({
        "image_id": ["ISIC_A1", "ISIC_A2", "ISIC_B1", "ISIC_C1", "ISIC_D1"],
        "lesion_id": ["L1", "L2", "L3", "L4", "L5"],
        "group": ["G1", "G1", "G2", "G3", "G4"],
        "y": [1, 1, 1, 0, 0],
        "score": [0.3, 0.35, 0.7, 0.5, 0.4],
        "usable_for": "all",
        "confirmed": [True, True, False, False, True],
    })


def test_isic_test_metrics_primary_is_the_biopsy_rule_with_two_sensitivity_rules():
    from triage.scoring.heads import PRIMARY_RULE, isic_test_metrics

    out = isic_test_metrics(_isic_test_frame(), n_boot=50)
    assert out["primary"] == PRIMARY_RULE == "biopsy_rule_test"
    assert set(out["rules"]) == {"all_usable_test", "biopsy_rule_test", "strict_confirmed_test"}
    assert out["sensitivity"] == ["all_usable_test", "strict_confirmed_test"]
    assert (out["rules"]["all_usable_test"]["n"], out["rules"]["all_usable_test"]["positives"]) == (4, 2)
    assert (out["rules"]["biopsy_rule_test"]["n"], out["rules"]["biopsy_rule_test"]["positives"]) == (3, 1)
    assert (out["rules"]["strict_confirmed_test"]["n"], out["rules"]["strict_confirmed_test"]["positives"]) == (2, 1)


def test_isic_test_metrics_raises_when_any_rule_is_above_the_leak_limit():
    from triage.scoring.heads import isic_test_metrics

    frame = _isic_test_frame()
    frame["score"] = frame["y"].astype(float)  # perfect separation under every rule
    with pytest.raises(RuntimeError):
        isic_test_metrics(frame, n_boot=10)


def test_isic_test_metrics_refuses_a_confirmed_column_that_is_not_boolean():
    from triage.scoring.heads import isic_test_metrics

    frame = _isic_test_frame()
    frame["confirmed"] = ["False", "True", "False", "False", "True"]  # strings: astype(bool) would make all True
    with pytest.raises(ValueError):
        isic_test_metrics(frame, n_boot=10)


def test_check_not_leaking_raises_above_the_limit():
    from triage.scoring.heads import check_not_leaking

    check_not_leaking(0.90)
    with pytest.raises(RuntimeError):
        check_not_leaking(0.99)


def test_target_scores_carry_ids_and_scores_but_no_labels():
    from triage.scoring.heads import target_scores

    X, labels = make_rows(n_groups=40)
    heads = fit_heads(X, labels, seeds=SEEDS)
    target = pd.DataFrame(X[:30], columns=[f"f{i}" for i in range(X.shape[1])])
    target.insert(0, "dataset", "milk10k")
    target.insert(1, "image_id", [f"ML_{i}" for i in range(30)])
    target.insert(2, "group", "T1")
    target.insert(3, "cluster_id", [f"TC{i}" for i in range(30)])
    target.insert(4, "split", "pool")
    out = target_scores(heads, target, [f"f{i}" for i in range(X.shape[1])])
    assert len(out) == 30
    assert "score" in out.columns
    assert not {"y", "subtype", "usable_for", "lesion_id"} & set(out.columns)
    assert np.allclose(out["score"].to_numpy(), heads.score(X[:30]))


def test_registered_split_sha_refuses_a_changed_split_file(tmp_path):
    import hashlib

    from triage.scoring.heads import _registered_split_sha

    split = tmp_path / "isic2019_source_seed0.csv"
    split.write_text("changed\n", encoding="utf-8")
    sums = tmp_path / "SHA256SUMS.txt"
    sums.write_text(f"{'0' * 64}  isic2019_source_seed0.csv\n", encoding="utf-8")
    with pytest.raises(ValueError):
        _registered_split_sha(split, sums_path=sums)
    good = hashlib.sha256(split.read_bytes()).hexdigest()
    sums.write_text(f"{good}  isic2019_source_seed0.csv\n", encoding="utf-8")
    assert _registered_split_sha(split, sums_path=sums) == good


def test_registered_split_sha_refuses_a_file_that_is_not_listed(tmp_path):
    from triage.scoring.heads import _registered_split_sha

    split = tmp_path / "isic2019_source_seed0.csv"
    split.write_text("unlisted\n", encoding="utf-8")
    sums = tmp_path / "SHA256SUMS.txt"
    sums.write_text(f"{'0' * 64}  some_other_file.csv\n", encoding="utf-8")
    with pytest.raises(ValueError):
        _registered_split_sha(split, sums_path=sums)


def test_registered_target_sha_checks_the_csv_and_its_draw_entry(tmp_path):
    import hashlib

    from triage.scoring.heads import registered_target_sha

    csv = tmp_path / "milk10k_target_draw0.csv"
    csv.write_text("dataset,image_id\nmilk10k,ML_1\n", encoding="utf-8")
    good = hashlib.sha256(csv.read_bytes()).hexdigest()
    sums = tmp_path / "SHA256SUMS.txt"
    draws = tmp_path / "target_draws.sha256"
    sums.write_text(f"{good}  milk10k_target_draw0.csv\n", encoding="utf-8")
    draws.write_text(f"{good}  milk10k/draw_000\n", encoding="utf-8")
    assert registered_target_sha("milk10k", csv, sums_path=sums, draws_path=draws) == good
    draws.write_text(f"{'1' * 64}  milk10k/draw_000\n", encoding="utf-8")
    with pytest.raises(ValueError):
        registered_target_sha("milk10k", csv, sums_path=sums, draws_path=draws)
    draws.write_text(f"{good}  padufes20/draw_000\n", encoding="utf-8")
    with pytest.raises(ValueError):
        registered_target_sha("milk10k", csv, sums_path=sums, draws_path=draws)
    sums.write_text(f"{good}  other.csv\n", encoding="utf-8")
    draws.write_text(f"{good}  milk10k/draw_000\n", encoding="utf-8")
    with pytest.raises(ValueError):
        registered_target_sha("milk10k", csv, sums_path=sums, draws_path=draws)


def test_registry_lists_every_split_and_target_file_the_heads_read():
    from triage.config import REPO_ROOT
    from triage.scoring.heads import registered_target_sha, _registered_split_sha

    splits = REPO_ROOT / "registry" / "splits"
    sums = splits / "SHA256SUMS.txt"
    draws = splits / "target_draws.sha256"
    _registered_split_sha(splits / "isic2019_source_seed0.csv", sums_path=sums)
    for dataset in ("milk10k", "padufes20"):
        registered_target_sha(dataset, splits / f"{dataset}_target_draw0.csv", sums_path=sums, draws_path=draws)


def test_pipeline_hash_is_derived_and_changes_with_side_names_or_feature_code():
    from triage.scoring.classic import (CLASSIC_NAMES, LBP_BINS, PIPELINE_HASH, SIDE, _feature_sources,
                                        pipeline_hash)

    sources = _feature_sources()
    base = pipeline_hash(SIDE, CLASSIC_NAMES, LBP_BINS, sources)
    assert base == PIPELINE_HASH
    assert PIPELINE_HASH != "classic-v1" and len(PIPELINE_HASH) == 64
    assert pipeline_hash(SIDE + 1, CLASSIC_NAMES, LBP_BINS, sources) != base
    assert pipeline_hash(SIDE, CLASSIC_NAMES[::-1], LBP_BINS, sources) != base
    assert pipeline_hash(SIDE, CLASSIC_NAMES, LBP_BINS + 1, sources) != base
    changed = (sources[0] + "\n# edit\n",) + tuple(sources[1:])
    assert pipeline_hash(SIDE, CLASSIC_NAMES, LBP_BINS, changed) != base


def test_classic_main_refuses_an_unregistered_split_file(tmp_path):
    from triage.scoring.classic import main

    split = tmp_path / "split.csv"
    split.write_text("dataset,image_id,split\n", encoding="utf-8")
    with pytest.raises(ValueError):
        main(["--dataset", "isic2019", "--tar", str(tmp_path / "missing.tar"),
              "--split-csv", str(split), "--out-dir", str(tmp_path / "out")])


def _png_bytes(value: int) -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.fromarray(np.full((40, 60, 3), value, dtype=np.uint8)).save(buf, format="PNG")
    return buf.getvalue()


def test_classic_extract_reads_nested_zip_in_tar_and_checks_rows(tmp_path):
    import hashlib
    import io
    import tarfile
    import zipfile

    from triage.scoring.classic import CLASSIC_NAMES, extract_tar

    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as zf:
        zf.writestr("ISIC_2019_Training_Input/ISIC_0000001.png", _png_bytes(30))
        zf.writestr("ISIC_2019_Training_Input/ISIC_0000002_downsampled.png", _png_bytes(200))
    tar_path = tmp_path / "synthetic.tar"
    with tarfile.open(tar_path, "w") as tf:
        data = inner.getvalue()
        info = tarfile.TarInfo("ISIC_2019_Training_Input.zip")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    sha = hashlib.sha256(tar_path.read_bytes()).hexdigest()
    split = tmp_path / "split.csv"
    split.write_text("dataset,image_id,split\nisic2019,ISIC_0000001,train\nisic2019,ISIC_0000002,test\n",
                     encoding="utf-8")
    out_dir = tmp_path / "out"
    record = extract_tar("isic2019", tar_path, split, out_dir, expected_sha256=sha)
    assert record["rows"] == 2
    assert record["counts"]["tar_items"] == 2
    import pandas as pd

    table = pd.read_parquet(out_dir / "isic2019.parquet")
    assert list(table["image_id"]) == ["ISIC_0000001", "ISIC_0000002"]
    assert set(table["archive"]) == {"ISIC_2019_Training_Input"}
    assert list(table.columns[3:]) == list(CLASSIC_NAMES)
    bad = tmp_path / "bad.csv"
    bad.write_text("dataset,image_id,split\nisic2019,ISIC_0000001,train\nisic2019,ISIC_0000009,test\n",
                   encoding="utf-8")
    with pytest.raises(ValueError):
        extract_tar("isic2019", tar_path, bad, tmp_path / "out2", expected_sha256=sha)


def test_classic_extract_reads_a_zip_inside_a_zip_inside_the_tar(tmp_path):
    import hashlib
    import io
    import tarfile
    import zipfile

    import pandas as pd

    from triage.scoring.classic import extract_tar

    innermost = io.BytesIO()
    with zipfile.ZipFile(innermost, "w") as zf:
        zf.writestr("images/PAT_1000_31_620.png", _png_bytes(90))
    middle = io.BytesIO()
    with zipfile.ZipFile(middle, "w") as zf:
        zf.writestr("images/imgs_part_2.zip", innermost.getvalue())
    tar_path = tmp_path / "pad.tar"
    with tarfile.open(tar_path, "w") as tf:
        data = middle.getvalue()
        info = tarfile.TarInfo("padufes20/zr7vgbcyr2-1.zip")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    sha = hashlib.sha256(tar_path.read_bytes()).hexdigest()
    split = tmp_path / "pad_split.csv"
    split.write_text("dataset,image_id,split\npadufes20,PAT_1000_31_620.png,pool\n", encoding="utf-8")
    record = extract_tar("padufes20", tar_path, split, tmp_path / "pad_out", expected_sha256=sha)
    assert record["rows"] == 1
    table = pd.read_parquet(tmp_path / "pad_out" / "padufes20.parquet")
    assert list(table["image_id"]) == ["PAT_1000_31_620.png"]
    assert list(table["archive"]) == ["zr7vgbcyr2-1"]


def test_pipeline_hash_covers_the_image_decoder(monkeypatch):
    """R12 cycle 1 finding 1: the decoder (16-bit scale, modes, caps) changes the features but was not hashed."""
    import inspect

    from triage.scoring import classic, features
    from triage.scoring.classic import CLASSIC_NAMES, LBP_BINS, SIDE, _feature_sources, pipeline_hash

    base = classic.PIPELINE_HASH
    assert inspect.getsource(features.decode_image) in _feature_sources()
    assert pipeline_hash(SIDE, CLASSIC_NAMES, LBP_BINS, _feature_sources()) == base

    def other_decode(data: bytes):  # different source text, so a different decoder
        return features.decode_image(data)

    monkeypatch.setattr(features, "decode_image", other_decode)
    assert pipeline_hash(SIDE, CLASSIC_NAMES, LBP_BINS, _feature_sources()) != base
    monkeypatch.undo()
    monkeypatch.setattr(features, "DECODE_RULE", features.DECODE_RULE + " changed")
    assert pipeline_hash(SIDE, CLASSIC_NAMES, LBP_BINS, _feature_sources()) != base


def test_versions_record_pillow():
    """R12 cycle 1 finding 2: classic resize and HSV conversion depend on Pillow, so it is recorded."""
    from triage.scoring.heads import _versions

    versions = _versions()
    assert "Pillow" in versions and versions["Pillow"]


def test_isic_test_metrics_refuses_a_cancer_group_with_mixed_confirmation():
    """R12 cycle 1 finding 4: one_per_group picks before the biopsy rule, so a group mixing an unconfirmed and a
    confirmed cancer could be dropped. Such a group must raise, not be resolved silently."""
    from triage.scoring.heads import isic_test_metrics

    frame = _isic_test_frame()
    frame.loc[frame["image_id"] == "ISIC_A2", "confirmed"] = False  # G1: one confirmed, one unconfirmed cancer
    with pytest.raises(ValueError, match="G1"):
        isic_test_metrics(frame, n_boot=10)


def test_t12_6_bootstrap_and_c_folds_key_on_group_not_lesion(monkeypatch):
    """Mutant F: the C-selection folds and the bootstrap draws key on lesion_id. Every group here spans two lesion IDs,
    so a lesion key gives two codes per group and different bootstrap weights for its two photos."""
    from triage.scoring import heads as hm

    X, labels = make_rows(n_groups=120)
    labels = split_some_lesions(labels, every=1)
    assert labels.groupby("group")["lesion_id"].nunique().min() == 2
    seen_codes, seen_weights = [], []
    real_select_c, real_fit_pair = hm._select_c, hm._fit_pair

    def recording_select_c(x, y, codes):
        seen_codes.append(np.asarray(codes).copy())
        return real_select_c(x, y, codes)

    def recording_fit_pair(x, y_bin, y_sub, weights, C):
        seen_weights.append(np.asarray(weights).copy())
        return real_fit_pair(x, y_bin, y_sub, weights, C)

    monkeypatch.setattr(hm, "_select_c", recording_select_c)
    monkeypatch.setattr(hm, "_fit_pair", recording_fit_pair)
    fit_heads(X, labels, seeds=SEEDS)
    group = labels["group"].to_numpy()
    assert len(seen_codes) == 1 and len(seen_weights) == len(SEEDS)
    assert pd.Series(seen_codes[0]).groupby(group).nunique().max() == 1, "C-selection folds split a group"
    for weights in seen_weights:
        assert pd.Series(weights).groupby(group).nunique().max() == 1, "bootstrap weights differ within a group"
    scores = out_of_fold(X, labels, folds=5, seeds=SEEDS)
    assert (scores.groupby("group")["fold"].nunique() == 1).all(), "out_of_fold split a group across folds"


# R12 follow-ups 2 and 3: score parquets carry pipeline_hash, reads check it, reused artifacts check library versions.

def _score_frame(n: int = 4) -> pd.DataFrame:
    return pd.DataFrame({"image_id": [f"img{i}" for i in range(n)], "score": np.linspace(0.1, 0.9, n)})


def test_write_scores_adds_one_pipeline_hash_column_and_returns_the_file_sha(tmp_path):
    from triage.scoring.heads import _sha256_file, write_scores

    path = tmp_path / "isic2019_test.parquet"
    sha = write_scores(_score_frame(), path, "h" * 64)
    assert sha == _sha256_file(path)
    table = pd.read_parquet(path)
    assert list(table["pipeline_hash"].unique()) == ["h" * 64]
    assert list(table["image_id"]) == [f"img{i}" for i in range(4)]


def test_read_scores_refuses_a_mismatched_hash_a_missing_column_and_two_hashes(tmp_path):
    from triage.scoring.heads import read_scores, write_scores

    path = tmp_path / "scores.parquet"
    write_scores(_score_frame(), path, "a" * 64)
    assert read_scores(path, "a" * 64)["score"].tolist() == _score_frame()["score"].tolist()
    with pytest.raises(ValueError, match="pipeline_hash"):
        read_scores(path, "b" * 64)
    bare = tmp_path / "bare.parquet"
    _score_frame().to_parquet(bare, index=False)
    with pytest.raises(ValueError, match="pipeline_hash"):
        read_scores(bare, "a" * 64)
    mixed = _score_frame()
    mixed["pipeline_hash"] = ["a" * 64, "a" * 64, "b" * 64, "a" * 64]
    mixed.to_parquet(tmp_path / "mixed.parquet", index=False)
    with pytest.raises(ValueError, match="pipeline_hash"):
        read_scores(tmp_path / "mixed.parquet", "a" * 64)


def test_target_features_must_carry_the_isic_pipeline_hash():
    from triage.scoring.heads import require_same_hash

    require_same_hash("a" * 64, ["a" * 64], "milk10k")
    with pytest.raises(ValueError, match="milk10k features carry pipeline_hash"):
        require_same_hash("a" * 64, ["b" * 64], "milk10k")


def test_run_refuses_a_reused_output_dir_written_under_other_library_versions(tmp_path, monkeypatch):
    import json

    from triage.scoring import heads as h

    out = tmp_path / "scores"
    out.mkdir()
    recorded = {**h._versions(), "numpy": "0.0.0-recorded"}
    (out / "manifest.json").write_text(json.dumps({"runtime": recorded}), encoding="utf-8")
    with pytest.raises(ValueError, match="library versions"):
        h.run("classic", tmp_path / "f.parquet", tmp_path / "s.csv", tmp_path, out, [])
    (out / "manifest.json").write_text(json.dumps({"runtime": h._versions()}), encoding="utf-8")
    # same versions: the check passes and the run fails later, on the missing split file, not on versions
    with pytest.raises(Exception) as info:
        h.run("classic", tmp_path / "f.parquet", tmp_path / "s.csv", tmp_path, out, [])
    assert "library versions" not in str(info.value)


# R12 follow-up tests (review of e417482, survivors M3, M4, M6, M7, M8). Synthetic data only; run() is driven end to end
# with the registry and the ISIC API stubbed out, so the real join, head fit, write and manifest code runs.
RUN_HASH = "a" * 64


def _run_inputs(tmp_path, monkeypatch, target_hash: str = RUN_HASH):
    import triage.data.labels as labels_module
    import triage.data.splits as splits_module

    # 120 lesions, two photos each, alternating cancer (MEL) and harmless (NONE) so every split holds both classes.
    rng = np.random.default_rng(7)
    n_groups = 120
    group_number = np.repeat(np.arange(n_groups), 2)
    y = (group_number % 2).astype(int)
    X = rng.normal(size=(len(y), 8))
    X[:, 0] += y
    labels = pd.DataFrame({
        "dataset": "isic2019",
        "image_id": [f"ISIC_R{i:06d}" for i in range(len(y))],
        "lesion_id": [f"ISIC_RL{g:06d}" for g in group_number],
        "group": [f"G{g:06d}" for g in group_number],
        "cluster_id": [f"RC{i:06d}" for i in range(len(y))],
        "split": np.select([group_number < 80, group_number < 100], ["train", "calib"], "test"),
        "subtype": np.where(y == 1, "MEL", "NONE"),
        "y": y,
        "usable_for": "all",
    })
    feats = pd.DataFrame(X, columns=[f"f{i}" for i in range(X.shape[1])])
    feats.insert(0, "image_id", labels["image_id"].to_numpy())
    feats["pipeline_hash"] = RUN_HASH
    features_path = tmp_path / "isic_features.parquet"
    feats.to_parquet(features_path, index=False)
    split_path = tmp_path / "isic_split.csv"
    labels[["image_id", "dataset", "lesion_id", "group", "cluster_id", "split"]].to_csv(split_path, index=False)
    # confirmed: every cancer, and every second harmless lesion (both photos of a group share the value), so the strict
    # sensitivity rule keeps both classes too.
    confirmed = (labels["y"].to_numpy() == 1) | (group_number % 4 == 0)
    harm = labels[["image_id", "lesion_id", "subtype", "y", "usable_for"]].assign(confirmed=confirmed)
    monkeypatch.setattr(splits_module, "_load_isic_api", lambda root, version: None)
    monkeypatch.setattr(labels_module, "harmonise", lambda dataset, api: harm.copy())
    monkeypatch.setattr(heads_module, "_registered_split_sha", lambda path, sums_path=None: "split-sha")
    monkeypatch.setattr(heads_module, "registered_target_sha", lambda dataset, path, **kw: "target-sha")

    n_target = 30
    target = pd.DataFrame({
        "image_id": [f"T{i:05d}" for i in range(n_target)], "dataset": "milk10k",
        "lesion_id": [f"TL{i:05d}" for i in range(n_target)], "group": [f"TG{i:05d}" for i in range(n_target)],
        "cluster_id": [f"TC{i:05d}" for i in range(n_target)], "split": "pool",
    })
    target_split = tmp_path / "milk10k_split.csv"
    target.to_csv(target_split, index=False)
    tfeats = pd.DataFrame(rng.normal(size=(n_target, 8)), columns=[f"f{i}" for i in range(8)])
    tfeats.insert(0, "image_id", target["image_id"].to_numpy())
    tfeats["pipeline_hash"] = target_hash
    target_features = tmp_path / "milk10k_features.parquet"
    tfeats.to_parquet(target_features, index=False)
    return {
        "features": features_path, "isic_split": split_path, "raw_root": tmp_path,
        "out": tmp_path / "scores", "targets": [("milk10k", target_split, target_features)],
    }


def _run(inputs: dict) -> dict:
    return heads_module.run("classic", inputs["features"], inputs["isic_split"], inputs["raw_root"], inputs["out"],
                            inputs["targets"])


SCORE_FILES = ("isic2019_calib.parquet", "isic2019_test.parquet", "milk10k_draw0.parquet")


def test_run_writes_every_score_file_with_the_pipeline_hash_and_reads_it_back(tmp_path, monkeypatch):
    from triage.scoring.heads import read_scores

    inputs = _run_inputs(tmp_path, monkeypatch)
    _run(inputs)
    for name in SCORE_FILES:
        table = pd.read_parquet(inputs["out"] / name)
        assert "pipeline_hash" in table.columns, f"{name} has no pipeline_hash column"
        assert set(table["pipeline_hash"]) == {RUN_HASH}, name
        assert len(read_scores(inputs["out"] / name, RUN_HASH)) == len(table), name
    assert "score" in pd.read_parquet(inputs["out"] / "milk10k_draw0.parquet").columns


def test_manifest_lists_every_score_file_with_its_sha256(tmp_path, monkeypatch):
    import json

    inputs = _run_inputs(tmp_path, monkeypatch)
    _run(inputs)
    manifest = json.loads((inputs["out"] / "manifest.json").read_text(encoding="utf-8"))
    listed = manifest["score_files_sha256"]
    assert sorted(listed) == sorted(SCORE_FILES)
    for name in SCORE_FILES:
        assert listed[name] == heads_module._sha256_file(inputs["out"] / name), name


def test_run_refuses_target_features_that_carry_another_pipeline_hash(tmp_path, monkeypatch):
    inputs = _run_inputs(tmp_path, monkeypatch, target_hash="b" * 64)
    with pytest.raises(ValueError, match="milk10k features carry pipeline_hash"):
        _run(inputs)


def test_require_same_hash_refuses_mixed_hashes_even_when_one_matches():
    from triage.scoring.heads import require_same_hash

    require_same_hash("a" * 64, ["a" * 64], "milk10k")
    with pytest.raises(ValueError, match="milk10k features carry pipeline_hash"):
        require_same_hash("a" * 64, ["a" * 64, "b" * 64], "milk10k")
    with pytest.raises(ValueError, match="milk10k features carry pipeline_hash"):
        require_same_hash("a" * 64, ["b" * 64, "a" * 64], "milk10k")
