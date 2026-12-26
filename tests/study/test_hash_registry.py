"""The registered hash list (ruling 5): target-score checksums are COPIED from the SUMS lists and never opened.

Also the head weights (Task 15 item 4): saved read-only with checksums, reloaded without pickle, and written only when
every fingerprint matches the one in the scores manifest.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from triage.study import hash_registry as hr
from triage.study import lock

REPO = Path(__file__).resolve().parents[2]
SUMS_TEXT = "{h1}  ./ensemble/milk10k.parquet\n{h2}  ./seed0/padufes20.parquet\n{h3}  ./ensemble/isic2019_test.parquet\n"


def _sums(tmp_path: Path) -> Path:
    p = tmp_path / "SHA256SUMS.txt"
    p.write_text(SUMS_TEXT.format(h1="a" * 64, h2="b" * 64, h3=hashlib.sha256(b"isic").hexdigest()), encoding="utf-8")
    return p


def test_target_score_checksums_are_copied_without_opening_the_files(tmp_path):
    sums = tmp_path / "target-only-SHA256SUMS.txt"
    sums.write_text("{}  ./ensemble/milk10k.parquet\n{}  ./seed0/padufes20.parquet\n".format("a" * 64, "b" * 64),
                    encoding="utf-8")
    data_root = tmp_path / "data"  # the target score files are deliberately NOT created here
    (data_root / "scores").mkdir(parents=True)
    out = hr.entries_from_sums(sums, category="scores_finetuned", base="data", prefix="scores-v3-finetuned",
                               data_root=data_root, repo_root=tmp_path, model_prefix="fine")
    target = {e["path"]: e["sha256"] for e in out if "milk10k" in e["path"] or "padufes20" in e["path"]}
    assert target["scores-v3-finetuned/ensemble/milk10k.parquet"] == "a" * 64
    assert target["scores-v3-finetuned/seed0/padufes20.parquet"] == "b" * 64


def test_non_target_files_are_hashed_from_disk_and_missing_ones_refuse(tmp_path):
    sums = _sums(tmp_path)
    data_root = tmp_path / "data"
    f = data_root / "scores-v3-finetuned" / "ensemble" / "isic2019_test.parquet"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"isic")
    out = hr.entries_from_sums(sums, category="scores_finetuned", base="data", prefix="scores-v3-finetuned",
                               data_root=data_root, repo_root=tmp_path, model_prefix="fine")
    isic = [e for e in out if e["path"].endswith("isic2019_test.parquet")][0]
    assert isic["sha256"] == hashlib.sha256(b"isic").hexdigest()
    (data_root / "scores-v3-finetuned" / "ensemble" / "isic2019_test.parquet").unlink()
    with pytest.raises(hr.HashRegistryError):
        hr.entries_from_sums(sums, category="scores_finetuned", base="data", prefix="scores-v3-finetuned",
                             data_root=data_root, repo_root=tmp_path, model_prefix="fine")


def test_a_target_path_is_recognised_by_dataset_name_only():
    assert hr.is_target_score_path("scores-v3/dinov2_vitb14/milk10k_draw0.parquet")
    assert hr.is_target_score_path("scores-v3-finetuned/seed1/padufes20.parquet")
    assert not hr.is_target_score_path("scores-v3/dinov2_vitb14/isic2019_test.parquet")
    assert not hr.is_target_score_path("scores-v3-finetuned/ensemble/isic2019.parquet")
    with pytest.raises(hr.HashRegistryError):
        hr.is_target_score_path("scores-v3-finetuned/ensemble/mystery.parquet")


def test_a_non_target_checksum_that_disagrees_with_its_list_is_refused(tmp_path):
    sums = tmp_path / "wrong-SHA256SUMS.txt"
    sums.write_text("{}  ./ensemble/isic2019_test.parquet\n".format("0" * 64), encoding="utf-8")
    data_root = tmp_path / "data"
    f = data_root / "scores-v3-finetuned" / "ensemble" / "isic2019_test.parquet"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"isic")
    with pytest.raises(hr.HashRegistryError):
        hr.entries_from_sums(sums, category="scores_finetuned", base="data", prefix="scores-v3-finetuned",
                             data_root=data_root, repo_root=tmp_path)


# ---------- code entries (the analysis files, registered by path) ----------

def _tracked(*dirs: str) -> list[str]:
    out = subprocess.run(["git", "-C", str(REPO), "ls-files", "--", *dirs], capture_output=True, text=True,
                         check=True).stdout
    return sorted(line for line in out.splitlines() if line)


def test_code_paths_are_the_required_files_and_every_tracked_file_in_the_registered_directories():
    expected = set(lock.REQUIRED_CODE) | set(_tracked(*lock.REQUIRED_CODE_DIRS))
    starts = [REPO / rel for rel in expected if rel.startswith("src/triage/") and rel.endswith(".py")]
    closure = {p.relative_to(REPO).as_posix() for p in lock.import_closure(REPO / "src", starts)}
    assert set(hr.code_paths(REPO)) == expected | closure


def test_code_entries_hash_the_files_on_disk(tmp_path):
    for rel in hr.code_paths(REPO):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(rel.encode("utf-8"))
    entries = hr.code_entries(tmp_path, paths=hr.code_paths(REPO))
    assert {e["path"] for e in entries} == set(hr.code_paths(REPO))
    for e in entries:
        assert e["category"] == "code" and e["base"] == "repo" and e["model"] == e["path"]
        assert e["sha256"] == hashlib.sha256(e["path"].encode("utf-8")).hexdigest()


def test_every_repo_based_entry_of_the_committed_list_matches_the_tree():
    doc = json.loads((REPO / lock.HASH_FILE).read_text(encoding="utf-8"))
    repo_entries = [e for e in doc["entries"] if e["base"] == "repo"]
    assert repo_entries
    for e in repo_entries:
        target = REPO / e["path"]
        assert target.is_file(), e["path"]
        assert hashlib.sha256(target.read_bytes()).hexdigest() == e["sha256"], e["path"]


def test_head_weight_entries_come_from_the_weights_list(tmp_path):
    sums = tmp_path / "SHA256SUMS.txt"
    data = tmp_path / "data"
    (data / "heads-v3").mkdir(parents=True)
    (data / "heads-v3" / "classic.npz").write_bytes(b"weights")
    sums.write_text(f"{hashlib.sha256(b'weights').hexdigest()}  ./classic.npz\n", encoding="utf-8")
    out = hr.weight_entries(sums, data_root=data, repo_root=tmp_path)
    assert out == [{"category": "head_weights", "model": "classic", "base": "data",
                    "path": "heads-v3/classic.npz", "sha256": hashlib.sha256(b"weights").hexdigest()}]


# ---------- head weights: save read-only, reload without pickle, match the manifest fingerprint ----------

def _synthetic_heads(seeds=(0, 1)):
    from triage.scoring import heads as H

    rng = np.random.default_rng(0)
    n = 120
    sub = rng.choice(list(H.SUBTYPES), n)
    y = np.isin(sub, list(H.CANCER_SUBTYPES)).astype(int)
    x = rng.normal(size=(n, 4)) + 0.5 * y[:, None]
    labels = pd.DataFrame({"image_id": [f"ISIC_{i}" for i in range(n)], "dataset": "isic2019", "split": "train",
                           "group": [f"g{i}" for i in range(n)], "cluster_id": [f"c{i}" for i in range(n)],
                           "subtype": sub, "y": y, "usable_for": "all"})
    return H.fit_heads(x, labels, seeds=seeds), x


def test_saved_heads_reload_with_the_same_fingerprint_and_the_same_outputs(tmp_path):
    heads, x = _synthetic_heads()
    out = tmp_path / "heads-v3"
    hr.write_heads({"classic": heads}, {"classic": heads.fingerprint()}, out)
    loaded = hr.load_heads(out / "classic.npz")
    assert loaded.fingerprint() == heads.fingerprint()
    assert np.array_equal(loaded.score(x), heads.score(x))
    assert np.array_equal(loaded.class_probs(x), heads.class_probs(x))


def test_a_fingerprint_mismatch_stops_the_write_and_writes_nothing(tmp_path):
    heads, _ = _synthetic_heads()
    out = tmp_path / "heads-v3"
    with pytest.raises(hr.HeadMismatch, match=heads.fingerprint()):
        hr.write_heads({"classic": heads}, {"classic": "0" * 64}, out)
    assert not out.exists()


def test_an_existing_weights_directory_is_never_overwritten(tmp_path):
    heads, _ = _synthetic_heads()
    out = tmp_path / "heads-v3"
    out.mkdir()
    with pytest.raises(hr.HeadsError):
        hr.write_heads({"classic": heads}, {"classic": heads.fingerprint()}, out)
    assert list(out.iterdir()) == []


def test_saved_files_are_read_only_and_listed_with_their_checksums(tmp_path):
    heads, _ = _synthetic_heads()
    out = tmp_path / "heads-v3"
    hr.write_heads({"classic": heads}, {"classic": heads.fingerprint()}, out)
    npz = out / "classic.npz"
    assert npz.stat().st_mode & 0o222 == 0
    sums = (out / "SHA256SUMS.txt").read_text(encoding="utf-8").split()
    assert sums == [hashlib.sha256(npz.read_bytes()).hexdigest(), "classic.npz"]


def test_loading_refuses_pickled_arrays(tmp_path):
    path = tmp_path / "classic.npz"
    np.savez(path, bad=np.array([{"a": 1}], dtype=object))
    with pytest.raises(ValueError):
        hr.load_heads(path)


def test_refit_command_reaches_the_refit_parser(capsys):
    """`hash_registry.main(["refit", ...])` must reach the refit parser (its own error message), not the list builder."""
    with pytest.raises(SystemExit) as stop:
        hr.main(["refit", "--manifests-root", "x", "--stage-dir", "y"])
    assert stop.value.code == 2
    assert "refit needs --model" in capsys.readouterr().err
