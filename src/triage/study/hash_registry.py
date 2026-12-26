"""Builds the registered hash entries, and refits and saves the frozen heads (Task 15, review-15 rulings 5 and item 4).

Target SCORE files (MILK10k and PAD-UFES-20 scores, and the target result summaries) are never opened: their sha256 is
copied from the existing SHA256SUMS.txt list, as recorded there. Every other file is hashed from disk, and a missing
file raises. A checksum that disagrees with its list also raises.

This module is a builder, not study code. Its readers are named in tests/study/test_study_reads.py: `refit_head` reads
the registered ISIC split by path and the ISIC features through lock.read_isic2019_only; `load_heads` reads saved
weights with pickle disabled; nothing here parses a target score.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np

from triage.study import lock

TARGET_DATASETS = ("milk10k", "padufes20")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
MODELS = lock.MODELS
# Where each model's ISIC 2019 features live under features-v3 (the paths recorded in scores-v3/<model>/results.json).
ISIC_FEATURE_PATHS = {"classic": "classic/isic2019.parquet", **{m: f"isic2019/{m}.parquet" for m in MODELS[1:]}}
HEADS_DIR = "heads-v3"


class HashRegistryError(RuntimeError):
    """A registered file is missing, or a checksum disagrees with its list. Nothing is skipped silently."""


class HeadsError(HashRegistryError):
    """The head weights cannot be written: the directory exists, or the models and fingerprints do not pair up."""


class HeadMismatch(HeadsError):
    """A refit head does not reproduce the fingerprint recorded in its scores manifest. Nothing is written."""


def is_target_score_path(path: str) -> bool:
    """True for a MILK10k or PAD-UFES-20 score file or result summary (never opened here).

    Rules (review-15 ruling 7): a file inside a scores folder (first path component starts with "scores") is a target
    when its path names a known target dataset (milk10k, padufes20), or when it is a result summary (results.json
    under scores-v3). Manifests are recorded, not scores. A file inside a scores folder that names a known ISIC source
    (isic2019_ prefix) is ISIC. Any other file inside a scores folder raises HashRegistryError. Nothing else is a
    score: features and splits are hashed from disk.
    """
    p = str(path).replace("\\", "/")
    parts = [c.lower() for c in p.split("/") if c]
    name = parts[-1] if parts else ""
    if not parts or not parts[0].startswith("scores"):
        return False
    if name == "manifest.json":
        return False
    if name == "results.json" and parts[0].startswith("scores-v3"):
        return True
    if any(t in part for part in parts for t in TARGET_DATASETS):
        return True
    if name.startswith("isic2019_") or name == "isic2019.parquet" or "isic2019" in parts:
        return False
    raise HashRegistryError(f"unknown scores file (refused, not treated as safe): {path}")


def _read_sums(sums) -> list[tuple[str, str]]:
    """Every non-empty line must be `<sha256>  <path>`. An unreadable line raises (review-15 ruling 6)."""
    out = []
    for number, line in enumerate(Path(sums).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2 or not _HEX64.match(parts[0]):
            raise HashRegistryError(f"unreadable checksum line {number} in {sums} (refused, not dropped)")
        out.append((parts[0], parts[1].removeprefix("./")))
    return out


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _default_model(rel: str) -> str:
    for m in MODELS:
        if rel.split("/")[0] == m or Path(rel).name.startswith(m):
            return m
    return rel.split("/")[0] if "/" in rel else "manifest"


def entries_from_sums(sums, category, base, prefix, data_root, repo_root, model_prefix=None, model_from=None):
    """One entry per line of a SHA256SUMS.txt list. `prefix` is the folder the list sits in, relative to the root.
    `model_from` names the model of a line (default: a known model name in the path, else the first folder)."""
    root = Path(data_root if base == "data" else repo_root)
    entries = []
    for sha, rel in _read_sums(sums):
        first = (model_from or _default_model)(rel)
        model = f"{first}/{rel}" if model_prefix is None else f"{model_prefix}/{first}/{rel}"
        path = f"{prefix}/{rel}"
        if is_target_score_path(path):
            if not (isinstance(sha, str) and _HEX64.match(sha)):
                raise HashRegistryError(f"malformed checksum in the list for {path}")
            entries.append({"category": category, "model": model, "base": base, "path": path, "sha256": sha})
            continue
        target = root / path
        if not target.is_file():
            raise HashRegistryError(f"missing registered file (refused, not skipped): {path}")
        actual = _sha256_file(target)
        if actual != sha:
            raise HashRegistryError(f"checksum disagrees with its list for {path}")
        entries.append({"category": category, "model": model, "base": base, "path": path, "sha256": actual})
    return entries


def weight_entries(sums, data_root, repo_root) -> list[dict]:
    """The saved head weights, keyed by model name exactly (`classic`, not `classic/classic.npz`), so that
    `lock.load_registered` can find them."""
    entries = entries_from_sums(sums, "head_weights", "data", HEADS_DIR, data_root, repo_root,
                                model_from=lambda rel: Path(rel).stem)
    return [{**e, "model": Path(e["path"]).stem} for e in entries]


def code_paths(repo_root) -> list[str]:
    """The analysis files: the required files and every tracked file in the registered directories (sorted)."""
    root = Path(repo_root)
    out = subprocess.run(["git", "-C", str(root), "ls-files", "--", *lock.REQUIRED_CODE_DIRS],
                         capture_output=True, text=True, check=True).stdout
    tracked = [line for line in out.splitlines() if line]
    starts = [root / rel for rel in (*lock.REQUIRED_CODE, *tracked) if rel.startswith("src/triage/") and rel.endswith(".py")]
    closure = {p.relative_to(root).as_posix() for p in lock.import_closure(root / "src", starts)}
    return sorted(set(lock.REQUIRED_CODE) | set(tracked) | closure)


def code_entries(repo_root, paths=None) -> list[dict]:
    """One `code` entry per analysis file, hashed from disk (the files are repository files, never target data)."""
    root = Path(repo_root)
    out = []
    for rel in (code_paths(root) if paths is None else paths):
        target = root / rel
        if not target.is_file():
            raise HashRegistryError(f"missing registered code file (refused, not skipped): {rel}")
        out.append({"category": "code", "model": rel, "base": "repo", "path": rel,
                    "sha256": _sha256_file(target)})
    return out


TARGET_SPLIT_NAMES = {"milk10k_target_draw0.csv": "milk10k_draw0", "padufes20_target_draw0.csv": "padufes20_draw0",
                      "target_draws.sha256": "target_draws"}


def build_registry(repo_root, data_root) -> dict:
    """The full registered list (repo splits and labels, code, features, scores, heads, weights, fine-tuned scores,
    checkpoints)."""
    repo = Path(repo_root)
    data = Path(data_root)
    entries = []
    for e in entries_from_sums(repo / "registry/splits/SHA256SUMS.txt", "splits", "repo", "registry/splits",
                               data, repo, model_from=lambda rel: rel.replace(".csv", "").replace(".json", "")):
        name = e["path"].split("/")[-1]
        if name in TARGET_SPLIT_NAMES:
            e = {**e, "category": "targets", "model": TARGET_SPLIT_NAMES[name]}
        elif name == "isic2019_source_seed0.csv":
            e = {**e, "model": "isic2019_source"}
        entries.append(e)
    label = repo / "src/triage/data/labels.py"
    entries.append({"category": "label_map", "model": "labels", "base": "repo",
                    "path": "src/triage/data/labels.py", "sha256": _sha256_file(label)})
    entries += code_entries(repo)
    entries += entries_from_sums(data / "features-v3/SHA256SUMS.txt", "features", "data", "features-v3", data, repo)
    scores = entries_from_sums(data / "scores-v3/SHA256SUMS.txt", "scores", "data", "scores-v3", data, repo)
    for e in scores:
        if e["path"].endswith("manifest.json"):
            e["category"] = "heads"
    entries += scores
    entries += weight_entries(data / f"{HEADS_DIR}/SHA256SUMS.txt", data, repo)
    entries += entries_from_sums(data / "scores-v3-finetuned/SHA256SUMS.txt", "scores_finetuned", "data",
                                 "scores-v3-finetuned", data, repo)
    entries += entries_from_sums(data / "task-13-finetune/ckpt-best/SHA256SUMS.txt", "checkpoints", "data",
                                 "task-13-finetune/ckpt-best", data, repo,
                                 model_from=lambda rel: rel.split("-")[0])
    return {"tag": "prereg-v1", "entries": sorted(entries, key=lambda e: (e["category"], e["model"]))}


# ---------- heads: refit on the registered ISIC split, save read-only, reload without pickle ----------

def _arrays(heads) -> dict:
    arrays = {"C": np.array(float(heads.C)), "seeds": np.array(list(heads.seeds), dtype=np.int64),
              "mean": np.asarray(heads.mean, dtype=np.float64), "scale": np.asarray(heads.scale, dtype=np.float64)}
    for prefix, models in (("b", heads.binary), ("s", heads.subtype)):
        for i, model in enumerate(models):
            arrays[f"{prefix}{i}_coef"] = np.asarray(model.coef_, dtype=np.float64)
            arrays[f"{prefix}{i}_intercept"] = np.asarray(model.intercept_, dtype=np.float64)
            arrays[f"{prefix}{i}_classes"] = np.asarray(model.classes_)
    return arrays


def write_heads(heads_by_model: dict, expected: dict, out_dir) -> None:
    """Save each head as `<model>.npz` (plain arrays, read-only) and `SHA256SUMS.txt`, after every fingerprint has been
    checked against the manifest value. Nothing is written if any check fails, and an existing directory is refused."""
    out = Path(out_dir)
    if set(heads_by_model) != set(expected):
        raise HeadsError("the models and the expected fingerprints do not pair up")
    for name, heads in sorted(heads_by_model.items()):
        found = heads.fingerprint()
        if found != expected[name]:
            raise HeadMismatch(f"{name}: refit fingerprint {found} differs from the manifest {expected[name]}; "
                               "nothing was written")
    if out.exists():
        raise HeadsError(f"{out} already exists; it is never overwritten")
    out.mkdir(parents=True)
    lines = []
    for name in sorted(heads_by_model):
        path = out / f"{name}.npz"
        with open(path, "xb") as handle:
            np.savez(handle, **_arrays(heads_by_model[name]))
        os.chmod(path, 0o444)
        lines.append(f"{_sha256_file(path)}  {path.name}")
    sums = out / "SHA256SUMS.txt"
    with open(sums, "x", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    os.chmod(sums, 0o444)


def load_heads(path):
    """A Heads object from a saved `<model>.npz`. Pickle is disabled, so an object array is refused."""
    from sklearn.linear_model import LogisticRegression

    from triage.scoring.heads import MAX_ITER, Heads

    with np.load(path, allow_pickle=False) as archive:
        arrays = {name: archive[name] for name in archive.files}
    seeds = tuple(int(s) for s in arrays["seeds"])
    C = float(arrays["C"])

    def model(prefix: str):
        fitted = LogisticRegression(alpha=1.0 / C, max_iter=MAX_ITER)
        fitted.coef_ = arrays[f"{prefix}_coef"]
        fitted.intercept_ = arrays[f"{prefix}_intercept"]
        fitted.classes_ = arrays[f"{prefix}_classes"]
        fitted.n_features_in_ = fitted.coef_.shape[1]
        return fitted

    binary = [model(f"b{i}") for i in range(len(seeds))]
    subtype = [model(f"s{i}") for i in range(len(seeds))]
    return Heads(C=C, seeds=seeds, mean=arrays["mean"], scale=arrays["scale"], binary=binary, subtype=subtype)


def refit_head(model: str, *, features_root, split_csv, raw_root):
    """Refit one frozen-model head with the merged recipe of triage.scoring.heads.run, on ISIC 2019 train rows only.

    The same merge, join, column order and train mask as heads.run, and no target is scored. The split is checked
    against registry/splits/SHA256SUMS.txt; the features are read through lock.read_isic2019_only.
    """
    from pathlib import Path as _Path

    import pandas as pd

    from triage.data.labels import harmonise
    from triage.data.splits import _load_isic_api
    from triage.scoring import heads as H
    from triage.study.lock import read_isic2019_only

    H._registered_split_sha(_Path(split_csv))
    split = pd.read_csv(split_csv, dtype=str, keep_default_na=False)
    harm = harmonise("isic2019", _load_isic_api(_Path(raw_root), "65"))
    keep = ["image_id", "lesion_id", "subtype", "y", "usable_for", "confirmed"]
    labels = split.merge(harm[keep], on="image_id", how="left", suffixes=("", "_api"),
                         validate="one_to_one", indicator=True)
    if (labels["_merge"] != "both").any():
        raise HashRegistryError(f"{int((labels['_merge'] != 'both').sum())} ISIC split rows have no harmonised label")
    if (labels["lesion_id"] != labels["lesion_id_api"]).any():
        raise HashRegistryError("split lesion_id disagrees with the API lesion_id")
    labels = labels.drop(columns=["_merge", "lesion_id_api"])
    labels["y"] = labels["y"].astype(int)
    feats = read_isic2019_only(_Path(features_root) / ISIC_FEATURE_PATHS[model])
    names = [c for c in feats.columns if c not in H.FEATURE_META]
    joined, report = H.join_features(feats, labels)
    if report["labels_without_features"]:
        raise HashRegistryError(f"{report['labels_without_features']} ISIC split rows have no features")
    x = joined[names].to_numpy(dtype=np.float64)
    is_train = (joined["split"] == H.TRAIN_SPLIT).to_numpy()
    return H.fit_heads(x[is_train], joined.loc[is_train].reset_index(drop=True), seeds=H.SEEDS)


def _manifest_fingerprint(manifests_root, model: str) -> str:
    manifest = Path(manifests_root) / model / "manifest.json"
    return json.loads(manifest.read_text(encoding="utf-8"))["head_fingerprint"]


def refit_main(argv) -> int:
    """`refit --model M`: refit one head and stage it as `<stage-dir>/M.npz` only if its fingerprint equals the one in
    its scores manifest. A differing fingerprint writes nothing and returns 2.

    `assemble`: load the four staged heads, check each fingerprint again, then write `heads-v3` (refused if it exists),
    reload every saved file and check it reproduces the manifest fingerprint.
    """
    import argparse

    parser = argparse.ArgumentParser(description="Refit the frozen-model heads and save them read-only.")
    parser.add_argument("command", choices=["refit", "assemble"])
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--features-root", type=Path)
    parser.add_argument("--manifests-root", required=True, type=Path)
    parser.add_argument("--split-csv", type=Path)
    parser.add_argument("--raw-root", type=Path)
    parser.add_argument("--stage-dir", required=True, type=Path)
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args(argv)
    if args.command == "refit":
        if not args.model or not args.features_root or not args.split_csv or not args.raw_root:
            parser.error("refit needs --model, --features-root, --split-csv and --raw-root")
        fitted = refit_head(args.model, features_root=args.features_root, split_csv=args.split_csv,
                            raw_root=args.raw_root)
        found, expected = fitted.fingerprint(), _manifest_fingerprint(args.manifests_root, args.model)
        verdict = "MATCH" if found == expected else "DIFFERS"
        print(f"FINGERPRINT {args.model} refit={found} manifest={expected} {verdict}", flush=True)
        if found != expected:
            return 2
        target = args.stage_dir / f"{args.model}.npz"
        args.stage_dir.mkdir(parents=True, exist_ok=True)
        with open(target, "xb") as handle:
            np.savez(handle, **_arrays(fitted))
        os.chmod(target, 0o444)
        print(f"STAGED {target}", flush=True)
        return 0
    if not args.out_dir:
        parser.error("assemble needs --out-dir")
    heads_by_model, expected = {}, {}
    for model in MODELS:
        heads_by_model[model] = load_heads(args.stage_dir / f"{model}.npz")
        expected[model] = _manifest_fingerprint(args.manifests_root, model)
    write_heads(heads_by_model, expected, args.out_dir)
    for model in MODELS:
        again = load_heads(args.out_dir / f"{model}.npz").fingerprint()
        print(f"RELOAD {model} fingerprint={again} {'MATCH' if again == expected[model] else 'DIFFERS'}", flush=True)
        if again != expected[model]:
            return 2
    print(f"HEADS_SAVED {args.out_dir}", flush=True)
    return 0


def main(argv=None) -> int:
    import argparse

    if argv and argv[0] in ("refit", "assemble"):
        return refit_main(list(argv))
    p = argparse.ArgumentParser(description="Write registry/study_hashes.json without opening target score files.")
    p.add_argument("--repo", required=True)
    p.add_argument("--data-root", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    doc = build_registry(args.repo, args.data_root)
    lock._entries_from_json(json.dumps(doc))  # required coverage and duplicates, or it raises
    Path(args.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    checked = [e for e in doc["entries"] if not is_target_score_path(e["path"])]
    lock.verify_files(checked, args.repo, args.data_root)
    print(f"entries {len(doc['entries'])}; verified from disk {len(checked)}; "
          f"copied from lists without opening {len(doc['entries']) - len(checked)}")
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
