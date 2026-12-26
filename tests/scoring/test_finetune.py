"""Tests for the fine-tuned EfficientNet-B3 (plan.md Task 13: T13.1 to T13.3, plus the leakage and group rules).

STUB tests (run in `make test`): a tiny two-layer network on 16-pixel synthetic images. They cover T13.1 (the loop
can memorise 32 images), T13.2 (a resumed run matches an unbroken one, including optimiser, scheduler and RNG
state), T13.3 (the live network's scores match the saved checkpoint's scores), the leakage guard on the unfiltered
split, the label rules, the group-wise validation split, the resume key list, the ensemble score, its pipeline hash
and member checks, and the test-set metrics (imported from Task 12's heads.py, not copied).
REAL-WEIGHTS test (`@pytest.mark.real`): the timm EfficientNet-B3 weights, checked by sha256, on CPU.
No project image is read by any test.
"""

from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd
import pytest
import torch
from PIL import Image
from torch import nn

from triage.data.splits import LeakageError
from triage.scoring import finetune as ft
from triage.scoring import heads
from triage.scoring.features import load_models


def _spec():
    base = load_models()["effnet_b3"]
    return base.model_copy(update={"input_size": 16, "resize": 16, "crop": 16})


def _tiny_net(seed: int = 0) -> ft.FineTuneNet:
    torch.manual_seed(seed)
    backbone = nn.Sequential(nn.Conv2d(3, 16, 3, stride=2), nn.ReLU(), nn.Conv2d(16, 32, 3, stride=2), nn.ReLU(),
                             nn.Flatten())  # 16-pixel input -> 32 x 3 x 3 = 288 features (no pooling bottleneck)
    return ft.FineTuneNet(backbone, nn.Linear(288, 1))


def _tiny_factory(spec):
    return _tiny_net(0)


def _images(n, seed=0):
    rng = np.random.default_rng(seed)
    return {f"ISIC_{i:07d}": Image.fromarray(rng.integers(0, 255, (24, 24, 3), dtype=np.uint8)) for i in range(n)}


def _frame(n, groups=None, split="train", dataset="isic2019"):
    ids = [f"ISIC_{i:07d}" for i in range(n)]
    y = [i % 2 for i in range(n)]
    return pd.DataFrame({
        "dataset": dataset,
        "image_id": ids,
        "lesion_id": ids,
        "group": groups if groups is not None else ids,
        "split": split,
        "y": y,
        "subtype": ["MEL" if v else "NONE" for v in y],
        "usable_for": "all",
        "confirmed": True,
    })


META = {"commit": "test-commit", "split_sha256": "0" * 64}


# ---------- T13.1: the loop can memorise 32 images ----------

def test_t13_1_memorises_32_images(tmp_path):
    frame = _frame(32)
    images = _images(32)
    result = ft.run_seed(frame, images.__getitem__, _spec(), seed=0, out_dir=tmp_path, meta=META,
                         factory=_tiny_factory, epochs=150, patience=10_000, lr_head=1e-2, lr_backbone=1e-2,
                         warmup_epochs=0, augment=False, num_workers=0, device="cpu")
    assert result["history"]["train_loss"].iloc[-1] < 0.05, result["history"].tail()


# ---------- T13.2: a resumed run matches an unbroken run ----------

def _assert_same_optimiser(a: dict, b: dict) -> None:
    sa, sb = a["opt"]["state"], b["opt"]["state"]
    assert sa.keys() == sb.keys()
    for k in sa:
        for name in ("step", "exp_avg", "exp_avg_sq"):
            assert torch.allclose(sa[k][name].float(), sb[k][name].float(), atol=1e-6, rtol=0), (k, name)
    assert [g["lr"] for g in a["opt"]["param_groups"]] == [g["lr"] for g in b["opt"]["param_groups"]]
    assert a["sched"]["last_epoch"] == b["sched"]["last_epoch"]
    assert a["sched"]["_last_lr"] == b["sched"]["_last_lr"]


def _assert_same_rng(a: dict, b: dict) -> None:
    ra, rb = a["rng"], b["rng"]
    assert torch.equal(ra["torch"], rb["torch"])
    assert np.array_equal(ra["numpy"][1], rb["numpy"][1])
    assert ra["numpy"][2:] == rb["numpy"][2:]
    assert ra["python"] == rb["python"]


def test_t13_2_resume_matches_unbroken(tmp_path):
    torch.use_deterministic_algorithms(True)
    try:
        frame = _frame(32)
        images = _images(32)
        common = dict(spec=_spec(), seed=1, meta=META, factory=_tiny_factory, epochs=4, patience=10_000,
                      warmup_epochs=1, augment=True, num_workers=0, device="cpu")
        unbroken = tmp_path / "unbroken"
        ft.run_seed(frame, images.__getitem__, out_dir=unbroken, **common)
        broken = tmp_path / "broken"
        ft.run_seed(frame, images.__getitem__, out_dir=broken, stop_after=2, **common)
        ft.run_seed(frame, images.__getitem__, out_dir=broken, **common)
        a = torch.load(unbroken / "last.pt", map_location="cpu", weights_only=False)
        b = torch.load(broken / "last.pt", map_location="cpu", weights_only=False)
        ma, mb = a["model"], b["model"]
        assert ma.keys() == mb.keys()
        worst = max((ma[k].float() - mb[k].float()).abs().max().item() for k in ma)
        assert worst <= 1e-4, worst
        _assert_same_optimiser(a, b)
        _assert_same_rng(a, b)
    finally:
        torch.use_deterministic_algorithms(False)


def test_resume_refuses_a_different_seed(tmp_path):
    frame = _frame(32)
    images = _images(32)
    common = dict(spec=_spec(), meta=META, factory=_tiny_factory, epochs=4, patience=10_000,
                  augment=False, num_workers=0, device="cpu")
    ft.run_seed(frame, images.__getitem__, seed=1, out_dir=tmp_path, stop_after=1, **common)
    with pytest.raises(ft.ResumeMismatch):
        ft.run_seed(frame, images.__getitem__, seed=2, out_dir=tmp_path, **common)


@pytest.mark.parametrize("key,changed", [("patience", 11), ("crop_frac", 0.7),
                                         ("checkpoint_sha256", "f" * 64),
                                         ("rotation_deg", 20), ("rotation_fill", 1)])
def test_resume_refuses_a_changed_setting(tmp_path, monkeypatch, key, changed):
    assert key in ft.RESUME_KEYS
    frame = _frame(32)
    images = _images(32)
    common = dict(spec=_spec(), seed=1, meta=META, factory=_tiny_factory, epochs=4, patience=10,
                  augment=False, num_workers=0, device="cpu")
    ft.run_seed(frame, images.__getitem__, out_dir=tmp_path, stop_after=1, **common)
    if key == "patience":
        common["patience"] = changed
    elif key == "checkpoint_sha256":
        common["spec"] = _spec().model_copy(update={"checkpoint_sha256": changed})
    else:
        # run_meta reads the module constant (CROP_FRAC, ROTATION_DEG, ROTATION_FILL) when the run starts
        monkeypatch.setattr(ft, key.upper(), changed)
    with pytest.raises(ft.ResumeMismatch):
        ft.run_seed(frame, images.__getitem__, out_dir=tmp_path, **common)


# ---------- T13.3: the live network and the saved checkpoint score the same ----------

def test_t13_3_saved_checkpoint_scores_like_the_live_model(tmp_path):
    frame = _frame(32)
    images = _images(32)
    spec = _spec()
    result = ft.run_seed(frame, images.__getitem__, spec, seed=3, out_dir=tmp_path, meta=META,
                         factory=_tiny_factory, epochs=2, patience=10_000, augment=False, num_workers=0,
                         device="cpu")
    best = torch.load(result["best_path"], map_location="cpu", weights_only=False)
    for key in ("commit", "split_sha256", "seed", "best_epoch", "best_val_auroc", "val_ids_sha256"):
        assert key in best["meta"], key
    assert best["meta"]["seed"] == 3
    assert best["meta"]["commit"] == "test-commit"

    # The live probabilities were computed by run_seed before best.pt was written; reload and compare.
    val_images = [images[i] for i in result["val_image_ids"]]
    loaded = ft.FineTuned.from_checkpoint(result["best_path"], spec, factory=_tiny_factory, device="cpu")
    scores = loaded.score(val_images)
    assert scores.shape == (len(val_images),)
    assert ((scores >= 0) & (scores <= 1)).all()
    assert np.allclose(scores, result["best_val_probs"], atol=1e-7, rtol=0), np.abs(
        scores - result["best_val_probs"]).max()


def test_t13_3_live_network_scores_match_reloaded_network(tmp_path):
    """Scores from a network before saving, and from the same weights after save and reload, agree to 1e-7."""
    spec = _spec()
    images = _images(10)
    probe = [images[k] for k in images]
    net = _tiny_net(5)
    live = ft.FineTuned(net, spec, torch.device("cpu")).score(probe)
    path = tmp_path / "best.pt"
    ft._save(path, {"meta": {**META, "seed": 5}, "model": net.state_dict()})
    loaded = ft.FineTuned.from_checkpoint(path, spec, factory=lambda s: _tiny_net(9), device="cpu").score(probe)
    assert np.allclose(live, loaded, atol=1e-7, rtol=0), np.abs(live - loaded).max()


# ---------- ensemble: the final fine-tuned score is the mean probability of the seed models ----------

def test_ensemble_score_is_the_mean_probability_of_the_members():
    spec = _spec()
    images = _images(8)
    probe = [images[k] for k in images]
    members = [ft.FineTuned(_tiny_net(k), spec, torch.device("cpu")) for k in range(3)]
    got = ft.FineTunedEnsemble(members).score(probe)
    expect = np.mean([m.score(probe) for m in members], axis=0)
    assert got.shape == (8,)
    assert np.allclose(got, expect, atol=1e-12, rtol=0)
    # the mean of probabilities, not the sigmoid of the mean logit
    logit_mean = 1.0 / (1.0 + np.exp(-np.mean([m.logits(probe) for m in members], axis=0)))
    assert not np.allclose(got, logit_mean, atol=1e-6)


def test_ensemble_refuses_no_members():
    with pytest.raises(ValueError):
        ft.FineTunedEnsemble([])


def test_ensemble_refuses_a_duplicate_member():
    spec = _spec()
    m = ft.FineTuned(_tiny_net(0), spec, torch.device("cpu"))
    with pytest.raises(ValueError):
        ft.FineTunedEnsemble([m, m])


def test_ensemble_refuses_two_loads_of_the_same_seed_but_accepts_distinct_seeds():
    spec = _spec()
    dev = torch.device("cpu")
    same = [ft.FineTuned(_tiny_net(k), spec, dev, meta={"seed": 1}) for k in range(2)]
    with pytest.raises(ValueError):
        ft.FineTunedEnsemble(same)
    distinct = [ft.FineTuned(_tiny_net(k), spec, dev, meta={"seed": k}) for k in range(2)]
    assert len(ft.FineTunedEnsemble(distinct).members) == 2


def _score_frame(ids, f0, pipeline_hash="h"):
    return pd.DataFrame({"image_id": ids, "f0": f0, "pipeline_hash": pipeline_hash})


SHAS2 = ["c" * 64, "d" * 64]


def test_ensemble_scores_average_the_seed_parquets():
    a = _score_frame(["B", "A"], [0.2, 0.9])
    b = _score_frame(["A", "B"], [0.5, 0.1])
    out = ft.ensemble_scores([a, b], SHAS2)
    assert list(out["image_id"]) == ["A", "B"]
    assert np.allclose(out["f0"], [0.7, 0.15], atol=1e-12, rtol=0)


def test_ensemble_pipeline_hash_is_the_documented_recipe():
    """sha256 of: sorted member pipeline hashes, a newline, then sorted checkpoint sha256 values. Worked by hand."""
    a = _score_frame(["A"], [0.2], pipeline_hash="hx")
    b = _score_frame(["A"], [0.4], pipeline_hash="hy")
    out = ft.ensemble_scores([a, b], ["d" * 64, "c" * 64])
    payload = "hx\nhy" + "\n" + "c" * 64 + "\n" + "d" * 64
    assert set(out["pipeline_hash"]) == {hashlib.sha256(payload.encode("utf-8")).hexdigest()}


def test_ensemble_pipeline_hash_changes_with_a_checkpoint():
    a = _score_frame(["A"], [0.2])
    b = _score_frame(["A"], [0.4])
    first = ft.ensemble_scores([a, b], SHAS2)["pipeline_hash"].iloc[0]
    second = ft.ensemble_scores([a, b], ["e" * 64, "d" * 64])["pipeline_hash"].iloc[0]
    assert first != second


@pytest.mark.parametrize("kind", ["two_values", "missing_column", "nan", "empty"])
def test_ensemble_refuses_a_member_without_exactly_one_pipeline_hash(kind):
    a = _score_frame(["A", "B"], [0.1, 0.2])
    b = _score_frame(["A", "B"], [0.1, 0.2])
    if kind == "two_values":
        a["pipeline_hash"] = ["h1", "h2"]
    elif kind == "missing_column":
        a = a.drop(columns="pipeline_hash")
    elif kind == "nan":
        a["pipeline_hash"] = [np.nan, "h"]
    else:
        a["pipeline_hash"] = ["", "h"]
    with pytest.raises(ValueError):
        ft.ensemble_scores([a, b], SHAS2)


@pytest.mark.parametrize("a,b", [
    (_score_frame(["A", "B"], [0.1, 0.2]), _score_frame(["A", "C"], [0.1, 0.2])),   # different id sets
    (_score_frame(["A", "A"], [0.1, 0.2]), _score_frame(["A", "B"], [0.1, 0.2])),   # duplicate id
    (_score_frame(["A", "B"], [0.1, 1.2]), _score_frame(["A", "B"], [0.1, 0.2])),   # outside [0, 1]
])
def test_ensemble_scores_refuse_bad_inputs(a, b):
    with pytest.raises(ValueError):
        ft.ensemble_scores([a, b], SHAS2)


def test_ensemble_refuses_a_checkpoint_list_that_does_not_fit_the_tables():
    a = _score_frame(["A"], [0.2])
    b = _score_frame(["A"], [0.4])
    with pytest.raises(ValueError):
        ft.ensemble_scores([a, b], ["c" * 64])            # one sha for two tables
    with pytest.raises(ValueError):
        ft.ensemble_scores([a, b], ["zz", "c" * 64])      # not a sha256 hex digest


def _member_files(tmp_path, k, ckpt_bytes, manifest_sha=None):
    d = tmp_path / f"seed{k}"
    d.mkdir()
    ckpt = d / "best.pt"
    ckpt.write_bytes(ckpt_bytes)
    sha = hashlib.sha256(ckpt_bytes).hexdigest()
    pd.DataFrame({"image_id": ["A", "B"], "f0": [0.2 + 0.1 * k, 0.5], "pipeline_hash": "h"}).to_parquet(
        d / "isic2019.parquet", index=False)
    manifest = {"archives": {}, "spec": {"checkpoint_sha256": manifest_sha or sha}}  # nested, as the real manifest is
    (d / "isic2019.manifest.json").write_text(json.dumps(manifest))
    return d / "isic2019.parquet", ckpt, sha


def test_ensemble_cli_checks_each_manifest_and_writes_the_pipeline_hash(tmp_path):
    members = [_member_files(tmp_path, k, f"ckpt{k}".encode()) for k in range(2)]
    out = tmp_path / "ens.parquet"
    rc = ft.main(["ensemble", "--inputs", *[str(p) for p, _, _ in members],
                  "--ckpts", *[str(c) for _, c, _ in members], "--out", str(out)])
    assert rc == 0
    got = pd.read_parquet(out)
    shas = [sha for _, _, sha in members]
    payload = "h\nh" + "\n" + "\n".join(sorted(shas))
    assert set(got["pipeline_hash"]) == {hashlib.sha256(payload.encode("utf-8")).hexdigest()}


def test_ensemble_cli_refuses_a_checkpoint_that_differs_from_its_manifest(tmp_path):
    members = [_member_files(tmp_path, 0, b"ckpt0"), _member_files(tmp_path, 1, b"ckpt1", manifest_sha="0" * 64)]
    with pytest.raises(ValueError):
        ft.main(["ensemble", "--inputs", *[str(p) for p, _, _ in members],
                 "--ckpts", *[str(c) for _, c, _ in members], "--out", str(tmp_path / "ens.parquet")])


# ---------- leakage and label rules ----------

@pytest.mark.parametrize("split,dataset", [("calib", "isic2019"), ("test", "isic2019"),
                                           ("train", "milk10k"), ("train", "padufes20")])
def test_leakage_guard_refuses_non_training_rows(split, dataset):
    frame = _frame(4, split=split, dataset=dataset)
    with pytest.raises(LeakageError):
        ft.select_train_rows(frame)


def _split_frame():
    """Six ISIC rows: four train, two test. Groups are distinct unless a test tags them otherwise."""
    frame = _frame(6)
    frame["patient_id"] = ""  # ISIC patients are exempt from the patient check (decision 09)
    frame["cluster_id"] = frame["group"]
    frame.loc[4:, "split"] = "test"
    return frame


def test_guard_on_the_unfiltered_split_returns_the_train_rows():
    rows = ft.train_rows_from_split(_split_frame())
    assert len(rows) == 4
    assert set(rows["split"]) == {"train"}


def test_guard_refuses_a_group_shared_between_train_and_test():
    frame = _split_frame()
    frame.loc[5, "group"] = frame.loc[0, "group"]  # a test image in a training duplicate cluster
    with pytest.raises(LeakageError):
        ft.train_rows_from_split(frame)
    # the check must see the whole split: the filtered train rows alone cannot show the leak
    train_only = frame[frame["split"] == "train"]
    ft.assert_no_leakage(train_only)


def test_excluded_rows_and_unknown_labels_raise():
    bad_usable = _frame(4)
    bad_usable.loc[0, "usable_for"] = "excluded"
    with pytest.raises(ValueError):
        ft.select_train_rows(bad_usable)
    bad_y = _frame(4)
    bad_y.loc[1, "y"] = 2
    with pytest.raises(ValueError):
        ft.select_train_rows(bad_y)
    bad_subtype = _frame(4)
    bad_subtype.loc[2, "subtype"] = "XYZ"
    with pytest.raises(ValueError):
        ft.select_train_rows(bad_subtype)


def test_join_labels_refuses_a_split_row_without_a_label():
    split = pd.DataFrame({"dataset": "isic2019", "image_id": ["A", "B"], "lesion_id": ["A", "B"],
                          "group": ["G1", "G2"], "split": "train"})
    harm = pd.DataFrame({"image_id": ["A"], "lesion_id": ["A"], "subtype": ["NONE"], "y": [0],
                         "usable_for": ["all"], "confirmed": [True]})
    with pytest.raises(ValueError):
        ft.join_labels(split, harm)


# ---------- group-wise validation ----------

def test_validation_is_grouped_and_never_shares_a_group():
    groups = [f"G{i // 3}" for i in range(60)]  # 20 clusters of 3 images
    frame = _frame(60, groups=groups)
    train_idx, val_idx = ft.group_val_split(frame, seed=0, frac=0.10)
    assert len(set(train_idx) & set(val_idx)) == 0
    assert len(train_idx) + len(val_idx) == 60
    train_groups = set(frame["group"].iloc[train_idx])
    val_groups = set(frame["group"].iloc[val_idx])
    assert train_groups.isdisjoint(val_groups)
    assert len(val_idx) >= 0.10 * 60
    again = ft.group_val_split(frame, seed=0, frac=0.10)
    assert np.array_equal(again[1], val_idx)


# ---------- test-set metrics: imported from Task 12's heads.py (R13 cycle 1 ruling 1) ----------

def test_test_metrics_are_the_task12_helpers_not_copies():
    for name in ("one_per_group", "binary_metrics", "check_not_leaking", "isic_test_metrics"):
        assert getattr(ft, name) is getattr(heads, name), name
    for name in ("LEAK_LIMIT", "N_BOOT", "BOOT_SEED", "PRIMARY_RULE", "SENSITIVITY_RULES", "DECISION"):
        assert getattr(ft, name) == getattr(heads, name), name


def test_one_per_group_keeps_the_smallest_hash():
    frame = pd.DataFrame({"image_id": ["ISIC_1", "ISIC_2", "ISIC_3"], "group": ["G", "G", "H"]})
    chosen = ft.one_per_group(frame)
    assert len(chosen) == 2
    keys = {i: hashlib.sha256(i.encode()).hexdigest() for i in ["ISIC_1", "ISIC_2"]}
    expected = min(keys, key=keys.get)
    assert expected in set(chosen.loc[chosen["group"] == "G", "image_id"])


def _test_rows():
    """Duplicate groups, a train-only row, an unconfirmed cancer and an unconfirmed non-cancer.

    One image per group after the usable filter: G1 (confirmed cancer), G2 (unconfirmed cancer), G3 (unconfirmed
    benign), G5 (confirmed benign), G6 (confirmed cancer). G4 is train_only and must not count.
    """
    rows = [
        ("A1", "G1", 1, True, "all", 0.90),
        ("A2", "G1", 1, True, "all", 0.80),
        ("B1", "G2", 1, False, "all", 0.70),
        ("C1", "G3", 0, False, "all", 0.10),
        ("C2", "G3", 0, False, "all", 0.20),
        ("E1", "G5", 0, True, "all", 0.99),
        ("F1", "G6", 1, True, "all", 0.95),
        ("D1", "G4", 0, False, "train_only", 0.30),
    ]
    return pd.DataFrame(rows, columns=["image_id", "group", "y", "confirmed", "usable_for", "score"])


def test_isic_test_metrics_counts_for_each_rule_with_duplicate_groups():
    out = ft.isic_test_metrics(_test_rows(), n_boot=50)
    assert out["primary"] == "biopsy_rule_test"
    assert set(out["rules"]) == {"all_usable_test", "biopsy_rule_test", "strict_confirmed_test"}
    counts = {k: (v["n"], v["positives"]) for k, v in out["rules"].items()}
    assert counts["all_usable_test"] == (5, 3)       # G1, G2, G3, G5, G6
    assert counts["biopsy_rule_test"] == (4, 2)      # confirmed cancers G1, G6 and benign G3, G5
    assert counts["strict_confirmed_test"] == (3, 2)  # confirmed only: G1, G5, G6


def test_binary_metrics_refuses_a_repeated_group():
    with pytest.raises(ValueError):
        ft.binary_metrics([1, 0, 1, 0], [0.9, 0.1, 0.8, 0.2], ["G", "G", "H", "I"], n_boot=20)


def test_isic_test_metrics_refuses_a_cancer_group_that_mixes_confirmation():
    rows = _test_rows()
    rows.loc[rows["image_id"] == "A2", "confirmed"] = False  # G1 now has a confirmed and an unconfirmed cancer
    with pytest.raises(ValueError):
        ft.isic_test_metrics(rows, n_boot=20)


def test_check_not_leaking_raises_above_0_98():
    ft.check_not_leaking(0.98)  # at the limit: no raise
    with pytest.raises(RuntimeError):
        ft.check_not_leaking(0.981)


def test_isic_test_metrics_raises_on_a_perfect_separation():
    rows = pd.DataFrame({"image_id": ["P1", "P2", "N1", "N2"], "group": ["a", "b", "c", "d"],
                         "y": [1, 1, 0, 0], "confirmed": [True] * 4, "usable_for": ["all"] * 4,
                         "score": [0.9, 0.8, 0.1, 0.2]})
    with pytest.raises(RuntimeError):
        ft.isic_test_metrics(rows, n_boot=20)


# ---------- command line: --device, and the results table ----------

def test_device_option_defaults_to_cuda_and_accepts_cpu():
    parser = ft.build_parser()
    train = ["train", "--seed", "0", "--raw-root", "r", "--zip", "z", "--weights-root", "w", "--out-dir", "o"]
    score = ["score", "--ckpt", "c", "--dataset", "d", "--tar", "t", "--out", "o", "--weights-root", "w"]
    assert parser.parse_args(train).device == "cuda"
    assert parser.parse_args(train + ["--device", "cpu"]).device == "cpu"
    assert parser.parse_args(score).device == "cuda"
    assert parser.parse_args(score + ["--device", "cpu"]).device == "cpu"


def _metrics_block(auroc, lo, hi):
    return {"n": 10, "positives": 4, "auroc": auroc, "auroc_ci95": [lo, hi],
            "auprc": 0.31, "auprc_ci95": [0.2, 0.4], "bootstrap_draws": 2000}


def test_results_table_has_each_row_and_the_frozen_reference():
    metrics = _metrics_block(0.9, 0.8, 0.95)
    frozen = _metrics_block(0.7123, 0.6001, 0.8002)  # deliberately not the Task 12 numbers
    text = ft.results_table([("seed 0", metrics), ("ensemble", metrics)], frozen)
    assert "| seed 0 |" in text and "| ensemble |" in text
    assert "0.7123 [0.6001, 0.8002]" in text
    assert "rotation 30" in text.lower() and "fill 0" in text.lower()


def _write_table_inputs(tmp_path, frozen_auroc, frozen_lo, frozen_hi):
    report = tmp_path / "run.json"
    report.write_text(json.dumps({"primary": "biopsy_rule_test",
                                  "rules": {"biopsy_rule_test": _metrics_block(0.6123, 0.5, 0.7)}}))
    frozen = tmp_path / "results.json"
    frozen.write_text(json.dumps({"metrics": {"primary": "biopsy_rule_test", "rules": {
        "biopsy_rule_test": _metrics_block(frozen_auroc, frozen_lo, frozen_hi)}}}))
    return report, frozen


def test_table_reads_the_frozen_reference_from_the_task12_file(tmp_path):
    report, frozen = _write_table_inputs(tmp_path, 0.5555, 0.4444, 0.6666)
    out = tmp_path / "table.md"
    rc = ft.main(["table", "--metrics", f"run={report}", "--frozen-results", str(frozen), "--out", str(out)])
    assert rc == 0
    text = out.read_text()
    assert "0.5555 [0.4444, 0.6666]" in text
    assert "0.8784" not in text


def test_table_refuses_a_missing_frozen_file(tmp_path):
    report, _ = _write_table_inputs(tmp_path, 0.5555, 0.4444, 0.6666)
    with pytest.raises(SystemExit):
        ft.main(["table", "--metrics", f"run={report}", "--frozen-results", str(tmp_path / "missing.json"),
                 "--out", str(tmp_path / "table.md")])


# ---------- real weights ----------

@pytest.mark.real
def test_real_effnet_b3_builds_and_has_one_logit(tmp_path):
    import os

    root = os.environ.get("TRIAGE_WEIGHTS_ROOT")
    if not root:
        pytest.skip("TRIAGE_WEIGHTS_ROOT not set")
    net = ft.build_model(load_models()["effnet_b3"], root).eval()
    out = net(torch.zeros(2, 3, 288, 288))
    assert tuple(out.shape) == (2, 1)
    backbone_out = net.backbone(torch.zeros(1, 3, 288, 288))
    assert backbone_out.shape[1] == 1536


# ---------- curves ----------

def test_curves_figure_is_written(tmp_path):
    for seed in (0, 1):
        pd.DataFrame({"epoch": [1, 2, 3], "train_loss": [0.7, 0.5, 0.4], "val_auroc": [0.6, 0.7, 0.72]}).to_csv(
            tmp_path / f"history_seed{seed}.csv", index=False)
    out = ft.plot_curves(sorted(tmp_path.glob("history_seed*.csv")), tmp_path / "curves.png")
    assert out.stat().st_size > 0
    assert out.with_suffix(".pdf").stat().st_size > 0


# ---------- zip member ids (real ISIC zip holds *_downsampled.jpg copies) ----------

def test_zip_members_map_downsampled_copies_to_the_base_id(tmp_path):
    import zipfile

    zip_path = tmp_path / "input.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("ISIC_2019_Training_Input/ISIC_0000001.jpg", b"x")
        zf.writestr("ISIC_2019_Training_Input/ISIC_0000002_downsampled.jpg", b"x")
        zf.writestr("ISIC_2019_Training_Input/README.txt", b"x")
    members = ft._zip_members(zip_path)
    assert members == {"ISIC_0000001": "ISIC_2019_Training_Input/ISIC_0000001.jpg",
                       "ISIC_0000002": "ISIC_2019_Training_Input/ISIC_0000002_downsampled.jpg"}
