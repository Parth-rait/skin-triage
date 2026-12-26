"""Fine-tuned EfficientNet-B3 (plan.md Task 13).

What it does. Fine-tunes the timm `efficientnet_b3.ra2_in1k` weights (the same checkpoint and input rule as the
frozen run, configs/models.yaml) on ISIC 2019 `train` rows only, with a one-logit head and class-weighted BCE.
Validation is 10% of the training rows, grouped by the split's `group` column (the duplicate cluster), so no
cluster is in both parts. Early stopping uses validation AUROC.

Leakage. `select_train_rows` accepts only ISIC 2019 rows with split `train`. Any other row raises `LeakageError`.
Excluded rows, unknown subtypes and y values outside {0, 1} raise `ValueError`. Nothing is dropped silently.

Labels. The split file (registry/splits/isic2019_source_seed0.csv) holds ids, groups and splits only. Labels
(`y`, `subtype`, `usable_for`, `confirmed`) are taken from the harmonised ISIC rows (Task 8, `harmonise`) and joined
on image_id, as Task 12 does (`join_labels`). Every split row must have a label.

Determinism and resume. The epoch shuffle and every augmentation are derived from (seed, epoch, row) by
`np.random.SeedSequence`, so a resumed run reproduces an unbroken one whatever the worker count. The checkpoint
keeps model, AdamW, scheduler and RNG state. `last.pt` is for resume and `best.pt` for scoring; both are written
atomically (temporary file, then os.replace).

Scoring. A checkpoint loads into `FineTuned`, whose `score(images) -> np.ndarray` returns the cancer probability
of each image, shape (n,), in [0, 1]. Target and ISIC scores over whole tars go through `features.extract`, so
the registered checksums, id rules and failure accounting of Task 10 apply. The fine-tuned spec gets its own
checkpoint sha256 in the pipeline hash, so its scores never share a hash with the frozen features.

Test-set metrics (`one_per_group`, `binary_metrics`, `check_not_leaking`, `isic_test_metrics`) are imported from Task
12's `heads.py` (R13 cycle 1 ruling 1); nothing is copied. The final fine-tuned score is the mean probability of the
five seed models (`FineTunedEnsemble`, `ensemble_scores`), the same rule as the frozen heads (Task 12).

Ensemble pipeline hash (`ensemble_pipeline_hash`): sha256 of the UTF-8 text `"\n".join(sorted(member pipeline hashes))`,
then a newline, then `"\n".join(sorted(checkpoint sha256 values))`. Each member table must hold exactly one
pipeline_hash value; a missing column, a missing value or two values raises.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import sys
import zipfile
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image
from sklearn.metrics import roc_auc_score
from torch import nn
from torch.optim.lr_scheduler import LambdaLR
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T

from triage.config import REPO_ROOT, load_study
from triage.data.splits import LeakageError, assert_no_leakage
from triage.scoring.crop import centre_crop
from triage.scoring.features import (
    Extractor,
    ModelSpec,
    build_preprocess,
    decode_image,
    extract,
    load_models,
    verify_sha256,
)
from triage.scoring.heads import (  # Task 12's test-set metrics, imported, not copied (R13 cycle 1 ruling 1)
    BOOT_SEED,
    DECISION,
    LEAK_LIMIT,
    N_BOOT,
    PRIMARY_RULE,
    SENSITIVITY_RULES,
    binary_metrics,
    check_not_leaking,
    isic_test_metrics,
    one_per_group,
)

__all__ = ["one_per_group", "binary_metrics", "check_not_leaking", "isic_test_metrics", "LEAK_LIMIT", "N_BOOT",
           "BOOT_SEED", "PRIMARY_RULE", "SENSITIVITY_RULES", "DECISION"]  # re-exported from heads.py

TRAIN_DATASET = "isic2019"
TRAIN_SPLIT = "train"
ALLOWED_USABLE = ("all", "train_only")
SUBTYPES = ("MEL", "BCC", "SCC", "AK", "NONE")
CANCER_SUBTYPES = ("MEL", "BCC", "SCC")
LR_HEAD = 1e-3
LR_BACKBONE = 1e-4
WEIGHT_DECAY = 0.05
WARMUP_EPOCHS = 2
MAX_EPOCHS = 30
PATIENCE = 5
VAL_FRAC = 0.10
CROP_FRAC = 0.8  # the frozen run's centre crop (features.py default, slurm/features.sh CROP_FRAC)
CROP_SCALE = (0.8, 1.0)  # augmentation: random resized crop
ROTATION_DEG = 30  # augmentation: rotation, a [my call] value (not set in the plan)
ROTATION_FILL = 0  # pixels outside the rotated image are black (torchvision's default, now written down)
BRIGHTNESS = CONTRAST = 0.1  # augmentation: mild brightness and contrast; no hue or saturation change
BATCH_SIZE = 32
SPLIT_FILE = REPO_ROOT / "registry" / "splits" / "isic2019_source_seed0.csv"
SPLIT_SUMS = REPO_ROOT / "registry" / "splits" / "SHA256SUMS.txt"
SEEDS = tuple(load_study().seeds)
RESUME_KEYS = ("seed", "split_sha256", "commit", "val_ids_sha256", "epochs_max", "augment", "lr_head",
               "lr_backbone", "warmup_epochs", "patience", "crop_frac", "checkpoint_sha256",
               "rotation_deg", "rotation_fill")


class ResumeMismatch(Exception):
    """A checkpoint in the output directory belongs to a different seed, split, commit or setting."""


class FineTuneNet(nn.Module):
    """A backbone that returns pooled features, and a head that returns one logit per image."""

    def __init__(self, backbone: nn.Module, head: nn.Module):
        super().__init__()
        self.backbone = backbone
        self.head = head

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.head(self.backbone(x))


class ScoreNet(nn.Module):
    """Wraps a FineTuneNet so `features.extract` (which expects a feature matrix) gets one probability per image."""

    def __init__(self, net: nn.Module):
        super().__init__()
        self.net = net

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.sigmoid(self.net(x)).reshape(-1, 1)


# ---------- labels, leakage, splits ----------

def select_train_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Return `frame` as training rows, or raise. Only ISIC 2019 `train` rows may be trained on (LeakageError)."""
    required = ("dataset", "image_id", "group", "split", "y", "subtype", "usable_for")
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise ValueError(f"training frame lacks columns {missing}")
    not_train = (frame["dataset"] != TRAIN_DATASET) | (frame["split"] != TRAIN_SPLIT)
    if not_train.any():
        counts = frame.loc[not_train].groupby(["dataset", "split"], dropna=False).size().to_dict()
        raise LeakageError(f"{int(not_train.sum())} rows are not ISIC 2019 train rows: {counts}")
    if frame["image_id"].duplicated().any():
        raise ValueError("duplicate image_id in the training frame")
    if (frame["usable_for"] == "excluded").any():
        raise ValueError("excluded rows reached training; filter them upstream, never here")
    if (~frame["usable_for"].isin(ALLOWED_USABLE)).any():
        raise ValueError(f"usable_for values outside {ALLOWED_USABLE}")
    unknown = sorted(set(frame["subtype"]) - set(SUBTYPES))
    if unknown:
        raise ValueError(f"unknown subtypes {unknown}")
    if frame["y"].isna().any() or not frame["y"].isin([0, 1]).all():
        raise ValueError("y must be 0 or 1 on every training row")
    expected = frame["subtype"].isin(CANCER_SUBTYPES).astype(int).to_numpy()
    if (expected != frame["y"].to_numpy(dtype=int)).any():
        raise ValueError("y disagrees with subtype on some rows")
    return frame.reset_index(drop=True)


def train_rows_from_split(split: pd.DataFrame) -> pd.DataFrame:
    """The production path (plan 6.1): the leakage check runs on the whole split file, then the train rows are taken.

    Checking only the filtered train rows could not see a test image that shares a duplicate cluster with a
    training image, so the check comes first.
    """
    assert_no_leakage(split)
    return split[split["split"] == TRAIN_SPLIT].reset_index(drop=True)


def join_labels(split: pd.DataFrame, harmonised: pd.DataFrame) -> pd.DataFrame:
    """Join the split file to harmonised ISIC rows on image_id (one-to-one). Every split row must have a label."""
    need = ["image_id", "lesion_id", "subtype", "y", "usable_for", "confirmed"]
    missing = [c for c in need if c not in harmonised.columns]
    if missing:
        raise ValueError(f"harmonised labels lack columns {missing}")
    merged = split.merge(harmonised[need], on="image_id", how="left", suffixes=("", "_api"),
                         validate="one_to_one", indicator=True)
    no_label = merged["_merge"] != "both"
    if no_label.any():
        raise ValueError(f"{int(no_label.sum())} split rows have no harmonised label")
    if (merged["lesion_id"] != merged["lesion_id_api"]).any():
        raise ValueError("split lesion_id disagrees with the harmonised lesion_id")
    merged = merged.drop(columns=["_merge", "lesion_id_api"])
    merged["y"] = merged["y"].astype(int)
    if merged["confirmed"].map(lambda v: isinstance(v, (bool, np.bool_))).sum() != len(merged):
        raise ValueError("confirmed must hold real booleans")
    return merged


def group_val_split(frame: pd.DataFrame, seed: int, frac: float = VAL_FRAC):
    """Positions of training and validation rows. Whole groups go to validation until about `frac` of rows.

    The group order is a permutation drawn from `seed`, so each run seed gets its own validation set. No group is in
    both parts.
    """
    groups = frame["group"].astype(str).to_numpy()
    uniq = np.array(sorted(set(groups)))
    order = np.random.default_rng(seed).permutation(len(uniq))
    target = frac * len(frame)
    chosen: list[str] = []
    count = 0
    for k in order:
        if count >= target:
            break
        chosen.append(uniq[k])
        count += int((groups == uniq[k]).sum())
    val_mask = np.isin(groups, chosen)
    train_idx = np.flatnonzero(~val_mask)
    val_idx = np.flatnonzero(val_mask)
    if len(train_idx) == 0 or len(val_idx) == 0:
        raise ValueError("the group split left one part empty")
    return train_idx, val_idx


def load_frame(split_csv: str | Path, raw_root: str | Path) -> pd.DataFrame:
    """The split file joined to its harmonised ISIC labels. Every ISIC split row has a label, or this raises."""
    from triage.data.labels import harmonise
    from triage.data.splits import _load_isic_api

    split = pd.read_csv(split_csv, dtype=str, keep_default_na=False)
    harm = harmonise("isic2019", _load_isic_api(Path(raw_root), "65"))
    return join_labels(split, harm)


def split_sha256(path: str | Path = SPLIT_FILE) -> str:
    """sha256 of the split file, which must be the line registered in registry/splits/SHA256SUMS.txt."""
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    registered = [line.split()[0] for line in SPLIT_SUMS.read_text().splitlines()
                  if line.split() and line.split()[-1].endswith(Path(path).name)]
    if digest not in registered:
        raise ValueError(f"{path} does not match its registered sha256 in {SPLIT_SUMS.name}")
    return digest


# ---------- model ----------

def build_model(spec: ModelSpec, weights_root: str | Path | None = None, factory=None) -> FineTuneNet:
    """EfficientNet-B3 from the registered checkpoint (sha256 checked), with a one-logit head.

    `factory(spec)` replaces the whole build; the tests use it for a tiny network.
    """
    if factory is not None:
        return factory(spec)
    import timm
    from safetensors.torch import load_file

    if weights_root is None:
        raise ValueError("weights_root is required to build the real model")
    path = Path(weights_root) / str(spec.checkpoint)
    verify_sha256(path, str(spec.checkpoint_sha256))
    model = timm.create_model("efficientnet_b3.ra2_in1k", pretrained=False, num_classes=1000)
    model.load_state_dict(load_file(path), strict=True)
    model.reset_classifier(0)  # pooled features, 1536 numbers
    return FineTuneNet(model, nn.Linear(model.num_features, 1))


def _factor(k: int, warmup: int, total: int) -> float:
    """Learning-rate multiplier for epoch k (0-based): linear warm-up, then cosine decay over `total` epochs."""
    if warmup > 0 and k < warmup:
        return (k + 1) / warmup
    progress = (k - warmup) / max(1, total - warmup)
    return 0.5 * (1.0 + math.cos(math.pi * min(1.0, progress)))


def _train_transform(spec: ModelSpec, augment: bool):
    steps = [partial(centre_crop, frac=CROP_FRAC)]
    if augment:
        steps += [
            T.RandomResizedCrop(spec.crop, scale=CROP_SCALE, ratio=(0.9, 1.1),
                                interpolation=T.InterpolationMode.BICUBIC),
            T.RandomHorizontalFlip(),
            T.RandomVerticalFlip(),
            T.RandomRotation(ROTATION_DEG, fill=ROTATION_FILL),
            T.ColorJitter(brightness=BRIGHTNESS, contrast=CONTRAST, saturation=0.0, hue=0.0),
        ]
    else:
        steps += [T.Resize(spec.resize, interpolation=T.InterpolationMode.BICUBIC), T.CenterCrop(spec.crop)]
    steps += [T.ToTensor(), T.Normalize(mean=list(spec.mean), std=list(spec.std))]
    return T.Compose(steps)


class _Frames(Dataset):
    """Rows `order` of a frame. With `seed` set, each sample's augmentation is derived from (seed, epoch, row)."""

    def __init__(self, fetch, ids, labels, order, transform, seed=None, epoch=0):
        self.fetch, self.ids, self.labels = fetch, ids, labels
        self.order, self.transform, self.seed, self.epoch = order, transform, seed, epoch

    def __len__(self) -> int:
        return len(self.order)

    def __getitem__(self, k: int):
        i = int(self.order[k])
        if self.seed is not None:
            state = np.random.SeedSequence([self.seed, self.epoch, i]).generate_state(1)[0]
            torch.manual_seed(int(state))
        x = self.transform(self.fetch(self.ids[i]))
        return x, float(self.labels[i])


def _auroc(y: np.ndarray, score: np.ndarray) -> float:
    if len(np.unique(y)) < 2:
        return float("nan")
    return float(roc_auc_score(y, score))


def _rng_state() -> dict:
    state = {"torch": torch.get_rng_state(), "numpy": np.random.get_state(), "python": random.getstate()}
    if torch.cuda.is_available():
        state["cuda"] = torch.cuda.get_rng_state_all()
    return state


def _restore_rng(state: dict) -> None:
    torch.set_rng_state(state["torch"])
    np.random.set_state(state["numpy"])
    random.setstate(state["python"])
    if "cuda" in state and torch.cuda.is_available():
        torch.cuda.set_rng_state_all(state["cuda"])


def _save(path: Path, payload: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    torch.save(payload, tmp)
    os.replace(tmp, path)


def _check_resume(saved: dict, now: dict) -> None:
    for key in RESUME_KEYS:
        if saved.get(key) != now.get(key):
            raise ResumeMismatch(f"checkpoint {key}={saved.get(key)!r} but this run has {now.get(key)!r}")


# ---------- training ----------

def run_seed(frame, fetch, spec: ModelSpec, *, seed: int, out_dir, meta: dict, factory=None,
             weights_root=None, epochs: int = MAX_EPOCHS, patience: int = PATIENCE, lr_head: float = LR_HEAD,
             lr_backbone: float = LR_BACKBONE, warmup_epochs: int = WARMUP_EPOCHS, augment: bool = True,
             num_workers: int = 0, device=None, stop_after: int | None = None,
             val_frac: float = VAL_FRAC) -> dict:
    """Train one seed. Resumes from out_dir/last.pt if present. Returns the best checkpoint and the curves.

    `stop_after` ends the run after that many epochs (tests, and a clean stop before a walltime limit). The
    schedule still plans `epochs` epochs, so the resumed run is the same run.
    """
    rows = select_train_rows(frame)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dev = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
    train_idx, val_idx = group_val_split(rows, seed, val_frac)
    ids = rows["image_id"].tolist()
    labels = rows["y"].to_numpy(dtype=np.float32)
    val_ids_sha = hashlib.sha256("\n".join(sorted(ids[i] for i in val_idx)).encode()).hexdigest()
    run_meta = {**meta, "seed": seed, "val_ids_sha256": val_ids_sha, "epochs_max": epochs, "patience": patience,
                "augment": augment, "lr_head": lr_head, "lr_backbone": lr_backbone,
                "warmup_epochs": warmup_epochs, "crop_frac": CROP_FRAC, "checkpoint_sha256": spec.checkpoint_sha256,
                "rotation_deg": ROTATION_DEG, "rotation_fill": ROTATION_FILL,
                "n_train": int(len(train_idx)), "n_val": int(len(val_idx))}

    torch.manual_seed(seed)
    net = build_model(spec, weights_root, factory=factory).to(dev)
    head_params = list(net.head.parameters())
    head_ids = {id(p) for p in head_params}
    backbone_params = [p for p in net.parameters() if id(p) not in head_ids]
    opt = torch.optim.AdamW([{"params": head_params, "lr": lr_head},
                             {"params": backbone_params, "lr": lr_backbone}], weight_decay=WEIGHT_DECAY)
    sched = LambdaLR(opt, lr_lambda=lambda k: _factor(k, warmup_epochs, epochs))

    state = {"epoch": 0, "best": float("nan"), "best_epoch": 0, "bad": 0, "history": [], "best_probs": None}
    last = out / "last.pt"
    if last.exists():
        ck = torch.load(last, map_location="cpu", weights_only=False)
        _check_resume(ck["meta"], run_meta)
        net.load_state_dict(ck["model"])
        opt.load_state_dict(ck["opt"])
        sched.load_state_dict(ck["sched"])
        _restore_rng(ck["rng"])
        state = ck["state"]

    n_pos = float((labels[train_idx] == 1).sum())
    n_neg = float((labels[train_idx] == 0).sum())
    if n_pos == 0 or n_neg == 0:
        raise ValueError("the training part holds one class only")
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([n_neg / n_pos], device=dev))
    stop_at = epochs if stop_after is None else min(epochs, stop_after)

    while state["epoch"] < stop_at and state["bad"] < patience:
        k = state["epoch"]
        order = np.random.default_rng([seed, k]).permutation(train_idx)
        loader = DataLoader(_Frames(fetch, ids, labels, order, _train_transform(spec, augment), seed=seed, epoch=k),
                            batch_size=BATCH_SIZE, shuffle=False, num_workers=num_workers)
        lr_now = (opt.param_groups[0]["lr"], opt.param_groups[1]["lr"])
        net.train()
        total, count = 0.0, 0
        for x, t in loader:
            logits = net(x.to(dev))
            loss = loss_fn(logits, t.to(dev, dtype=torch.float32).unsqueeze(1))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += float(loss.item()) * len(x)
            count += len(x)
        train_loss = total / count

        net.eval()
        val_loader = DataLoader(_Frames(fetch, ids, labels, val_idx, build_preprocess(spec, CROP_FRAC)),
                                batch_size=BATCH_SIZE, shuffle=False, num_workers=num_workers)
        probs = []
        with torch.inference_mode():
            for x, _ in val_loader:
                probs.append(torch.sigmoid(net(x.to(dev))).reshape(-1).float().cpu().numpy())
        val_score = np.concatenate(probs).astype(np.float64)
        val_auc = _auroc(labels[val_idx], val_score)

        first = state["best_epoch"] == 0
        better = np.isfinite(val_auc) and (not np.isfinite(state["best"]) or val_auc > state["best"])
        if first or better:
            state["best"] = val_auc
            state["best_epoch"] = k + 1
            state["best_probs"] = val_score.tolist()  # the live network's validation probabilities, before the save
            state["bad"] = 0
            _save(out / "best.pt", {"meta": {**run_meta, "best_epoch": k + 1, "best_val_auroc": val_auc,
                                             "epoch_saved": k + 1},
                                    "model": net.state_dict()})
        else:
            state["bad"] += 1

        state["history"].append({"epoch": k + 1, "lr_head": lr_now[0], "lr_backbone": lr_now[1],
                                 "train_loss": train_loss, "val_auroc": val_auc,
                                 "best_epoch": state["best_epoch"], "bad_epochs": state["bad"]})
        sched.step()
        state["epoch"] = k + 1
        _save(last, {"meta": run_meta, "model": net.state_dict(), "opt": opt.state_dict(),
                     "sched": sched.state_dict(), "rng": _rng_state(), "state": state})

    history = pd.DataFrame(state["history"])
    history.to_csv(out / f"history_seed{seed}.csv", index=False)
    complete = state["bad"] >= patience or state["epoch"] >= epochs
    best_probs = None if state["best_probs"] is None else np.asarray(state["best_probs"], dtype=np.float64)
    return {"best_path": out / "best.pt", "last_path": last, "history": history,
            "best_epoch": state["best_epoch"], "best_val_auroc": state["best"], "epochs_run": state["epoch"],
            "complete": bool(complete), "n_train": int(len(train_idx)), "n_val": int(len(val_idx)),
            "best_val_probs": best_probs, "val_image_ids": [ids[i] for i in val_idx]}


# ---------- scoring ----------

class FineTuned:
    """A fitted model with the score() contract: one cancer probability in [0, 1] per image."""

    def __init__(self, net: nn.Module, spec: ModelSpec, device: torch.device, meta: dict | None = None):
        self.net = net.eval().to(device)
        self.device = device
        self.preprocess = build_preprocess(spec, CROP_FRAC)
        self.meta = meta

    @classmethod
    def from_checkpoint(cls, path, spec: ModelSpec, *, weights_root=None, factory=None, device=None):
        dev = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        ck = torch.load(path, map_location="cpu", weights_only=False)
        net = build_model(spec, weights_root, factory=factory)
        net.load_state_dict(ck["model"], strict=True)
        return cls(net, spec, dev, meta=ck["meta"])

    def logits(self, images) -> np.ndarray:
        batch = torch.stack([self.preprocess(im) for im in images]).to(self.device)
        with torch.inference_mode():
            return self.net(batch).float().reshape(-1).cpu().numpy()

    def score(self, images) -> np.ndarray:
        """Cancer probability per image, shape (n,), in [0, 1]. Same contract as the frozen Heads.score."""
        if len(images) == 0:
            return np.zeros(0, dtype=np.float64)
        return 1.0 / (1.0 + np.exp(-self.logits(images).astype(np.float64)))


class FineTunedEnsemble:
    """The seed models. `score` is the mean probability of the members (ruling 4, the plan's Task 12 rule)."""

    def __init__(self, members: list[FineTuned]):
        if not members:
            raise ValueError("an ensemble needs at least one member")
        keys = [("seed", m.meta["seed"]) if m.meta and "seed" in m.meta else ("object", id(m)) for m in members]
        if len(set(keys)) != len(keys):
            raise ValueError("an ensemble holds the same member twice (the same object, or two loads of one seed)")
        self.members = list(members)

    def score(self, images) -> np.ndarray:
        """Mean of the members' cancer probabilities, shape (n,). Probabilities are averaged, not logits."""
        return np.mean([m.score(images) for m in self.members], axis=0)


def ensemble_pipeline_hash(member_hashes: list[str], checkpoint_sha256s: list[str]) -> str:
    """sha256 of "\\n".join(sorted member hashes), a newline, then "\\n".join(sorted checkpoint sha256 values)."""
    payload = "\n".join(sorted(member_hashes)) + "\n" + "\n".join(sorted(checkpoint_sha256s))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def ensemble_scores(frames: list[pd.DataFrame], checkpoint_sha256s: list[str]) -> pd.DataFrame:
    """Mean probability over per-seed score tables (features.extract output: image_id, f0 in [0, 1], pipeline_hash).

    Every table holds one row per image, the same image_id set, and exactly one pipeline_hash value. One checkpoint
    sha256 is given per table. Output: image_id, f0 (the mean), sorted by id, and pipeline_hash (see
    `ensemble_pipeline_hash`).
    """
    if not frames:
        raise ValueError("no score tables to average")
    if len(checkpoint_sha256s) != len(frames):
        raise ValueError("one checkpoint sha256 per score table")
    for sha in checkpoint_sha256s:
        if not re.fullmatch(r"[0-9a-f]{64}", str(sha)):
            raise ValueError(f"not a sha256 hex digest: {sha!r}")
    index = None
    columns = []
    member_hashes = []
    for k, frame in enumerate(frames):
        for col in ("image_id", "f0", "pipeline_hash"):
            if col not in frame.columns:
                raise ValueError(f"score table {k} lacks {col!r}")
        hashes = frame["pipeline_hash"]
        if hashes.isna().any() or (hashes.astype(str) == "").any():
            raise ValueError(f"score table {k} has a missing pipeline_hash")
        if hashes.nunique() != 1:
            raise ValueError(f"score table {k} has {hashes.nunique()} pipeline_hash values; exactly one is required")
        member_hashes.append(str(hashes.iloc[0]))
        if frame["image_id"].duplicated().any():
            raise ValueError(f"score table {k} has duplicate image_id rows")
        table = frame.set_index("image_id")["f0"].astype(np.float64).sort_index()
        values = table.to_numpy()
        if not np.isfinite(values).all() or ((values < 0) | (values > 1)).any():
            raise ValueError(f"score table {k} has values outside [0, 1]")
        if index is None:
            index = table.index
        elif not table.index.equals(index):
            raise ValueError(f"score table {k} covers a different image_id set")
        columns.append(values)
    out_hash = ensemble_pipeline_hash(member_hashes, list(checkpoint_sha256s))
    return pd.DataFrame({"image_id": index, "f0": np.mean(columns, axis=0),
                         "pipeline_hash": out_hash}).reset_index(drop=True)


def finetuned_spec(spec: ModelSpec, ckpt: Path) -> ModelSpec:
    """The spec a fine-tuned checkpoint is scored under: its own checkpoint sha256 and a one-number feature."""
    sha = hashlib.sha256(Path(ckpt).read_bytes()).hexdigest()
    return spec.model_copy(update={
        "entrypoint": "fine-tuned timm efficientnet_b3.ra2_in1k, one logit, sigmoid (Task 13)",
        "checkpoint": str(ckpt),
        "checkpoint_sha256": sha,
        "feature": "fine-tuned cancer probability, 1 number (sigmoid of the head logit)",
        "feature_dim": 1,
    })


def score_tar(ckpt: str | Path, dataset: str, tar: str | Path, out: str | Path, *, weights_root,
              local_tmp=None, device=None) -> Path:
    """Score every image in a registered dataset tar with a fine-tuned checkpoint. Writes features.extract output.

    No summary is computed here. The output holds image_id and f0, the probability.
    """
    spec = load_models()["effnet_b3"]
    fitted = FineTuned.from_checkpoint(ckpt, spec, weights_root=weights_root, device=device)
    ft_spec = finetuned_spec(spec, Path(ckpt))
    ext = Extractor(spec=ft_spec, crop_frac=CROP_FRAC, preprocess=build_preprocess(spec, CROP_FRAC),
                    net=ScoreNet(fitted.net).eval().to(fitted.device), device=fitted.device)
    return extract(ext, tar, out, dataset=dataset, batch_size=64, chunk_images=512, local_tmp=local_tmp)


# ---------- command line ----------

def _zip_members(zip_path: Path) -> dict[str, str]:
    """Image id -> zip member name. A `_downsampled` copy maps to its base id (download.image_id_from_member), the
    same rule the feature extraction uses. Two members for one id raise."""
    from triage.data.download import image_id_from_member

    members: dict[str, str] = {}
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            base = os.path.basename(name)
            if not base.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            image_id = image_id_from_member(base)
            if image_id in members:
                raise ValueError(f"two zip members map to {image_id}: {members[image_id]} and {name}")
            members[image_id] = name
    return members


class ZipFetch:
    """Reads one image by id from a zip on node-local disk. Each process opens its own zip handle."""

    def __init__(self, zip_path, members: dict[str, str]):
        self.zip_path, self.members = str(zip_path), members
        self._zf, self._pid = None, None

    def __call__(self, image_id: str) -> Image.Image:
        if self._zf is None or self._pid != os.getpid():
            self._zf = zipfile.ZipFile(self.zip_path)
            self._pid = os.getpid()
        return decode_image(self._zf.read(self.members[image_id]))


def _cmd_train(args) -> int:
    commit = os.environ.get("TRIAGE_GIT_COMMIT")
    if not commit:
        raise SystemExit("TRIAGE_GIT_COMMIT is not set; the checkpoint must record the commit")
    frame = train_rows_from_split(load_frame(args.split_csv, args.raw_root))
    members = _zip_members(Path(args.zip))
    absent = sorted(set(frame["image_id"]) - set(members))
    if absent:
        raise SystemExit(f"{len(absent)} training ids are not in the zip, e.g. {absent[:5]}; "
                         "nothing is dropped silently")
    fetch = ZipFetch(args.zip, members)
    spec = load_models()["effnet_b3"]
    meta = {"commit": commit, "split_sha256": split_sha256(args.split_csv)}
    result = run_seed(frame, fetch, spec, seed=args.seed, out_dir=args.out_dir, meta=meta,
                      weights_root=args.weights_root, num_workers=args.workers, device=args.device)
    print(json.dumps({k: v for k, v in result.items() if k not in ("history", "best_val_probs", "val_image_ids")},
                     default=str))
    return 0 if result["complete"] else 3


def _cmd_score(args) -> int:
    path = score_tar(args.ckpt, args.dataset, args.tar, args.out, weights_root=args.weights_root,
                     local_tmp=args.local_tmp, device=args.device)
    print(json.dumps({"out": str(path)}))
    return 0


def _cmd_report(args) -> int:
    frame = load_frame(args.split_csv, args.raw_root)
    test = frame[frame["split"] == "test"].copy()
    scores = pd.read_parquet(args.scores)[["image_id", "f0"]].rename(columns={"f0": "score"})
    joined = test.merge(scores, on="image_id", how="left", validate="one_to_one")
    if joined["score"].isna().any():
        raise SystemExit(f"{int(joined['score'].isna().sum())} ISIC test rows have no score")
    metrics = isic_test_metrics(joined)
    Path(args.out).write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics["rules"][metrics["primary"]], indent=2))
    return 0


def results_table(rows: list[tuple[str, dict]], frozen: dict) -> str:
    """Markdown: one line per (label, biopsy-rule metrics), the frozen reference (`frozen`, read from Task 12's
    results file by `_cmd_table`), then the run notes."""
    lines = ["| Model | n | positives | AUROC [95% CI] | AUPRC [95% CI] |", "|---|---|---|---|---|"]
    for label, m in rows:
        a_lo, a_hi = m["auroc_ci95"]
        p_lo, p_hi = m["auprc_ci95"]
        lines.append(f"| {label} | {m['n']} | {m['positives']} | {m['auroc']:.4f} [{a_lo:.4f}, {a_hi:.4f}] | "
                     f"{m['auprc']:.4f} [{p_lo:.4f}, {p_hi:.4f}] |")
    f_lo, f_hi = frozen["auroc_ci95"]
    lines.append(f"| EfficientNet-B3 frozen (Task 12, job 23510) | - | - | {frozen['auroc']:.4f} "
                 f"[{f_lo:.4f}, {f_hi:.4f}] | - |")
    notes = [
        "",
        "Primary rule: biopsy_rule_test (confirmed cancers plus all non-cancers), one image per duplicate group, "
        "ISIC 2019 test. Intervals: bootstrap over the one-per-group rows, 2000 draws, seed 0.",
        "Ensemble: mean probability of the five seed models (the plan's Task 12 rule, 'the score is the mean of the "
        "five'). Per-seed rows are single models.",
        "Run record: augmentation rotation 30 degrees, fill 0. Early-stopping validation includes unconfirmed cancers "
        "and AK rows (noted, not changed).",
        "A GPU resume is not bit-verified (cuDNN determinism is not set). The resume test (T13.2) runs on CPU.",
    ]
    return "\n".join(lines + notes) + "\n"


def _manifest_checkpoint_sha(score_parquet: Path) -> str:
    """The checkpoint_sha256 in the sibling manifest (`<stem>.manifest.json`). It must occur once, at any depth."""
    manifest = score_parquet.with_name(score_parquet.stem + ".manifest.json")
    if not manifest.exists():
        raise ValueError(f"no manifest beside {score_parquet}")
    found: list[str] = []

    def walk(node) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "checkpoint_sha256":
                    found.append(value)
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads(manifest.read_text()))
    if len(set(found)) != 1:
        raise ValueError(f"{manifest} must hold one checkpoint_sha256, found {len(found)}")
    return found[0]


def _cmd_ensemble(args) -> int:
    if len(args.ckpts) != len(args.inputs):
        raise SystemExit("--ckpts needs one best.pt per --inputs, in the same order")
    frames = [pd.read_parquet(p) for p in args.inputs]
    shas = []
    for path, ckpt in zip(args.inputs, args.ckpts):
        sha = hashlib.sha256(Path(ckpt).read_bytes()).hexdigest()
        if sha != _manifest_checkpoint_sha(Path(path)):
            raise ValueError(f"{ckpt} does not match the checkpoint_sha256 in the manifest of {path}")
        shas.append(sha)
    out = ensemble_scores(frames, shas)
    out.to_parquet(args.out, index=False)
    print(json.dumps({"out": str(args.out), "rows": int(len(out)), "members": len(frames)}))
    return 0


def _cmd_table(args) -> int:
    frozen_path = Path(args.frozen_results)
    if not frozen_path.exists():
        raise SystemExit(f"frozen Task 12 results not found: {frozen_path}; the table needs it")
    frozen = json.loads(frozen_path.read_text())["metrics"]["rules"][PRIMARY_RULE]
    rows = []
    for item in args.metrics:
        label, sep, path = item.partition("=")
        if not sep:
            raise SystemExit(f"--metrics needs LABEL=PATH, got {item!r}")
        block = json.loads(Path(path).read_text())
        rows.append((label, block["rules"][block["primary"]]))
    Path(args.out).write_text(results_table(rows, frozen))
    print(json.dumps({"table": str(args.out), "rows": len(rows)}))
    return 0


def plot_curves(history_csvs: list[Path], out: str | Path) -> Path:
    """Training loss and validation AUROC per seed, in two panels (one measure per axis, plan 7.1)."""
    from triage.figures.style import apply_style  # sets Agg and the house style

    apply_style()
    import matplotlib.pyplot as plt

    colour = "#00b894"  # EfficientNet-B3 (plan 7.1)
    fig, (ax_loss, ax_auc) = plt.subplots(1, 2, figsize=(7.2, 3.0), constrained_layout=True)
    for k, path in enumerate(sorted(history_csvs)):
        h = pd.read_csv(path)
        alpha = 0.5 + 0.5 * (k + 1) / max(1, len(history_csvs))
        ax_loss.plot(h["epoch"], h["train_loss"], color=colour, alpha=alpha, label=Path(path).stem)
        ax_auc.plot(h["epoch"], h["val_auroc"], color=colour, alpha=alpha, label=Path(path).stem)
    ax_loss.set_title("Training loss (weighted BCE)")
    ax_loss.set_xlabel("epoch")
    ax_auc.set_title("Validation AUROC (grouped 10%)")
    ax_auc.set_xlabel("epoch")
    ax_loss.legend(fontsize=7)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=200)
    fig.savefig(out.with_suffix(".pdf"))
    plt.close(fig)
    return out


def _cmd_curves(args) -> int:
    paths = sorted(Path(args.curve_dir).glob("history_seed*.csv"))
    if not paths:
        raise SystemExit("no history_seed*.csv files found")
    print(json.dumps({"figure": str(plot_curves(paths, args.out))}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="triage.scoring.finetune")
    sub = parser.add_subparsers(dest="cmd", required=True)
    tr = sub.add_parser("train")
    tr.add_argument("--seed", type=int, required=True)
    tr.add_argument("--split-csv", default=str(SPLIT_FILE))
    tr.add_argument("--raw-root", required=True)
    tr.add_argument("--zip", required=True, help="ISIC 2019 input zip on node-local disk")
    tr.add_argument("--weights-root", required=True)
    tr.add_argument("--out-dir", required=True)
    tr.add_argument("--workers", type=int, default=6)
    tr.add_argument("--device", default="cuda", help="cuda (the default) or cpu")
    tr.set_defaults(func=_cmd_train)
    sc = sub.add_parser("score")
    sc.add_argument("--ckpt", required=True)
    sc.add_argument("--dataset", required=True)
    sc.add_argument("--tar", required=True)
    sc.add_argument("--out", required=True)
    sc.add_argument("--weights-root", required=True)
    sc.add_argument("--local-tmp", default=None)
    sc.add_argument("--device", default="cuda", help="cuda (the default) or cpu")
    sc.set_defaults(func=_cmd_score)
    rp = sub.add_parser("report")
    rp.add_argument("--scores", required=True)
    rp.add_argument("--split-csv", default=str(SPLIT_FILE))
    rp.add_argument("--raw-root", required=True)
    rp.add_argument("--out", required=True)
    rp.set_defaults(func=_cmd_report)
    cv = sub.add_parser("curves")
    cv.add_argument("--curve-dir", required=True)
    cv.add_argument("--out", required=True)
    cv.set_defaults(func=_cmd_curves)
    en = sub.add_parser("ensemble", help="mean probability over per-seed score parquets (same image ids)")
    en.add_argument("--inputs", nargs="+", required=True, help="per-seed score parquets")
    en.add_argument("--ckpts", nargs="+", required=True,
                    help="best.pt per input, same order; checked against manifests")
    en.add_argument("--out", required=True)
    en.set_defaults(func=_cmd_ensemble)
    tb = sub.add_parser("table", help="markdown table of biopsy-rule metrics from report JSON files")
    tb.add_argument("--metrics", nargs="+", required=True, metavar="LABEL=PATH")
    tb.add_argument("--frozen-results", required=True, help="Task 12 results.json (metrics.rules.biopsy_rule_test)")
    tb.add_argument("--out", required=True)
    tb.set_defaults(func=_cmd_table)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
