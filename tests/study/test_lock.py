"""T15.1 and T15.2: `make study` refuses without the registration tag and refuses on any registered hash mismatch.

Every test builds its own throwaway repository under tmp_path. The real repository is never tagged. Git variables
(GIT_*) are stripped in the helpers, so a stray GIT_DIR cannot point a test at the real repository.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from triage.study import lock
from triage.study.lock import LockError

# The fixture registers exactly these (category, model) pairs. It is written out here, not imported from lock, so
# that a change to the required list in lock.py must be made in both places on purpose.
REQUIRED_PAIRS = (
    [("splits", "isic2019_source"), ("label_map", "labels"), ("targets", "milk10k_draw0"),
     ("targets", "padufes20_draw0"), ("targets", "target_draws")]
    + [(c, m) for c in ("heads", "features", "scores", "head_weights") for m in lock.MODELS]
    + [("checkpoints", f"seed{i}") for i in range(5)]
    + [("scores_finetuned", "ensemble")]
    + [("scores_finetuned", f"seed{i}") for i in range(5)]
    + [("code", p) for p in ("configs/study.yaml", "env/requirements-cluster.txt", "env/freeze.txt",
                              "src/triage/scoring/heads.py", "src/triage/scoring/features.py",
                              "src/triage/study/lock.py", "src/triage/config.py", "src/triage/data/splits.py")]
)
# Files under the two registered directories: every tracked file there must be registered, no more and no fewer.
DIR_FILES = ("src/triage/guarantee/threshold.py", "src/triage/stats/intervals.py")
N_ENTRIES = len(REQUIRED_PAIRS) + len(DIR_FILES)


def anchor_text(commit: str) -> str:
    """The anchor record (review-15 ruling 2): the tag commit, the public registration id and its date."""
    return f"{commit}\nregistration-id: test-registration\nregistration-date: 2026-12-23\n"


def _env() -> dict:
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _git(cwd: Path, *args: str) -> str:
    cmd = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test",
           "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args]
    out = subprocess.run(cmd, cwd=cwd, env=_env(), capture_output=True, text=True, check=True)
    return out.stdout.strip()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _spec(category: str, model: str) -> tuple[str, str]:
    """(base, relative path) of one registered entry in the fixture."""
    fixed = {
        ("splits", "isic2019_source"): ("repo", "registry/splits/isic2019_source_seed0.csv"),
        ("label_map", "labels"): ("repo", "src/triage/data/labels.py"),
        ("targets", "milk10k_draw0"): ("repo", "registry/splits/milk10k_target_draw0.csv"),
        ("targets", "padufes20_draw0"): ("repo", "registry/splits/padufes20_target_draw0.csv"),
        ("targets", "target_draws"): ("repo", "registry/splits/target_draws.sha256"),
    }
    if (category, model) in fixed:
        return fixed[(category, model)]
    if category == "code":
        return "repo", model
    folder = {"heads": "heads", "features": "features", "scores": "scores", "head_weights": "head_weights",
              "checkpoints": "checkpoints", "scores_finetuned": "finetune"}[category]
    ext = {"heads": "json", "features": "parquet", "scores": "parquet", "head_weights": "npz",
           "checkpoints": "pt", "scores_finetuned": "parquet"}[category]
    return "data", f"{folder}/{model}.{ext}"


def _live(name: str) -> str:
    import importlib.metadata as md

    return md.version(name)


def _content(category: str, model: str) -> str:
    if category == "code" and model.endswith(".py"):
        return "VALUE = 1\n"
    if model == "env/freeze.txt":
        return f"numpy=={_live('numpy')}\ntorch=={_live('torch')}\n"
    if model == "env/requirements-cluster.txt":
        return "# no pins in this fixture\n"
    if category == "heads":
        return json.dumps({"head": model}) + "\n"
    if category == "splits":
        return "image_id,split\nA,train\n"
    if category == "label_map":
        return "MAP = {'x': 'MEL'}\n"
    return f"{category} {model}\n"


def _entry(category: str, model: str, base: str, rel: str, root: Path) -> dict:
    return {"category": category, "model": model, "base": base, "path": rel, "sha256": _sha(root / rel)}


def make_study_repo(tmp_path: Path, *, prereg_text: str = "# Pre-registration\n\nConfirmatory text.\n",
                    tag: bool = True, anchor: bool = True, annotated: bool = True):
    """A repository with every required entry, tagged, with an anchor commit after the tag.

    Returns (repo, data_root, tagged_commit_sha).
    """
    repo = tmp_path / "repo"
    data = tmp_path / "data"
    repo.mkdir(parents=True)
    data.mkdir(parents=True)
    _git(repo, "init", "-q")
    _write(repo / "registry" / "prereg.md", prereg_text)
    entries = []
    for category, model in REQUIRED_PAIRS:
        base, rel = _spec(category, model)
        root = repo if base == "repo" else data
        _write(root / rel, _content(category, model))
        entries.append(_entry(category, model, base, rel, root))
    for rel in DIR_FILES:
        _write(repo / rel, "VALUE = 1\n")
        entries.append(_entry("code", rel, "repo", rel, repo))
    _write(repo / lock.HASH_FILE, json.dumps({"tag": lock.LOCK_TAG, "entries": entries}, indent=1))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "register")
    commit = _git(repo, "rev-parse", "HEAD")
    if tag:
        if annotated:
            _git(repo, "tag", "-a", lock.LOCK_TAG, "-m", "registration", commit)
        else:
            _git(repo, "tag", lock.LOCK_TAG, commit)
    if anchor:
        _write(repo / lock.ANCHOR_FILE, anchor_text(commit))
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "anchor")
    return repo, data, commit


def _retag_with(repo: Path, doc: dict) -> str:
    """Commit a changed hash file, tag it and commit a matching anchor. Returns the tagged commit."""
    _write(repo / lock.HASH_FILE, json.dumps(doc, indent=1))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "changed registration")
    _git(repo, "tag", "-a", lock.LOCK_TAG, "-m", "x", "HEAD")
    head = _git(repo, "rev-parse", "HEAD")
    _write(repo / lock.ANCHOR_FILE, anchor_text(head))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "anchor")
    return head


# ---------- T15.1: the tag ----------

def test_t15_1_refuses_without_tag(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, tag=False, anchor=False)
    with pytest.raises(LockError, match="is missing"):
        lock.check_lock(repo, data)


def test_t15_1_lightweight_tag_refused(tmp_path):
    repo, data, commit = make_study_repo(tmp_path, annotated=False)
    with pytest.raises(LockError, match="annotated"):
        lock.check_lock(repo, data)


def test_t15_1_missing_anchor_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False)
    with pytest.raises(LockError, match="is missing at HEAD"):
        lock.check_lock(repo, data)


def test_t15_1_anchor_must_name_tagged_commit(tmp_path):
    repo, data, commit = make_study_repo(tmp_path)
    _write(repo / lock.ANCHOR_FILE, anchor_text("0" * 40))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "wrong anchor")
    with pytest.raises(LockError, match="anchor"):
        lock.check_lock(repo, data)


def test_t15_1_head_must_descend_from_tag(tmp_path):
    repo, data, commit = make_study_repo(tmp_path)
    _git(repo, "checkout", "-q", "--orphan", "other")
    _git(repo, "rm", "-rq", "--cached", ".")
    _write(repo / lock.ANCHOR_FILE, anchor_text(commit))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "unrelated history")
    with pytest.raises(LockError, match="descend"):
        lock.check_lock(repo, data)


def test_t15_1_tagged_prereg_still_draft_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, prereg_text="# Pre-registration: DRAFT\n")
    with pytest.raises(LockError, match="DRAFT"):
        lock.check_lock(repo, data)


def test_t15_1_passes_when_everything_matches(tmp_path):
    repo, data, commit = make_study_repo(tmp_path)
    report = lock.check_lock(repo, data)
    assert report.tag_commit == commit
    assert report.n_entries == N_ENTRIES


def test_report_carries_the_head_commit(tmp_path):
    """Results record the commit they ran from (plan Task 15: study code after the tag is not registered)."""
    repo, data, commit = make_study_repo(tmp_path)
    report = lock.check_lock(repo, data)
    assert report.head_commit == _git(repo, "rev-parse", "HEAD")
    assert report.head_commit != report.tag_commit


def test_t15_1_works_in_a_git_worktree(tmp_path):
    repo, data, commit = make_study_repo(tmp_path)
    wt = tmp_path / "wt"
    _git(repo, "worktree", "add", "-q", "--detach", str(wt), "HEAD")
    report = lock.check_lock(wt, data)
    assert report.tag_commit == commit


def test_t15_1_ignores_git_environment(tmp_path, monkeypatch):
    repo, data, _ = make_study_repo(tmp_path, tag=False, anchor=False)
    other, other_data, _ = make_study_repo(tmp_path / "other")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    with pytest.raises(LockError, match="tag"):
        lock.check_lock(repo, data)


def test_t15_1_replace_refs_are_not_followed(tmp_path):
    """A replace ref that swaps the tagged commit for one with a different hash file must not be followed."""
    repo, data, commit = make_study_repo(tmp_path)
    doc = json.loads(_git(repo, "show", f"{commit}:{lock.HASH_FILE}"))
    doc["entries"][0]["sha256"] = "0" * 64
    bogus_file = tmp_path / "bogus-hashes.json"
    bogus_file.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    blob = _git(repo, "hash-object", "-w", str(bogus_file))
    index = tmp_path / "bogus.index"
    env = {**_env(), "GIT_INDEX_FILE": str(index)}
    subprocess.run(["git", "read-tree", commit], cwd=repo, env=env, check=True)
    subprocess.run(["git", "update-index", "--add", "--cacheinfo", f"100644,{blob},{lock.HASH_FILE}"],
                   cwd=repo, env=env, check=True)
    tree = subprocess.run(["git", "write-tree"], cwd=repo, env=env, capture_output=True, text=True,
                          check=True).stdout.strip()
    bogus = _git(repo, "commit-tree", tree, "-p", commit, "-m", "bogus replacement")
    _git(repo, "replace", commit, bogus)
    report = lock.check_lock(repo, data)
    assert report.tag_commit == commit


# ---------- T15.2: hashes ----------

def test_t15_2_changed_data_file_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    (data / "features" / "dinov2_vitb14.parquet").write_text("changed\n", encoding="utf-8")
    with pytest.raises(LockError, match="sha256"):
        lock.check_lock(repo, data)


def test_t15_2_changed_split_file_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    (repo / "registry" / "splits" / "isic2019_source_seed0.csv").write_text("changed\n", encoding="utf-8")
    with pytest.raises(LockError, match="sha256"):
        lock.check_lock(repo, data)


def test_t15_2_edited_file_and_checksum_together_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    target = data / "scores" / "effnet_b3.parquet"
    target.write_text("edited\n", encoding="utf-8")
    hash_path = repo / lock.HASH_FILE
    doc = json.loads(hash_path.read_text(encoding="utf-8"))
    for e in doc["entries"]:
        if e["category"] == "scores" and e["model"] == "effnet_b3":
            e["sha256"] = _sha(target)
    hash_path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    with pytest.raises(LockError, match="sha256"):
        lock.check_lock(repo, data)


def test_t15_2_missing_data_file_refused_not_skipped(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    (data / "scores" / "panderm_base.parquet").unlink()
    with pytest.raises(LockError, match="missing"):
        lock.check_lock(repo, data)


def test_t15_2_missing_data_root_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    with pytest.raises(LockError, match="data root"):
        lock.check_lock(repo, None)


@pytest.mark.parametrize("category,model", [("label_map", "labels"), ("features", "panderm_base"),
                                            ("heads", "classic"), ("checkpoints", "seed3"),
                                            ("head_weights", "effnet_b3"),
                                            ("code", "src/triage/study/lock.py"),
                                            ("code", "src/triage/scoring/features.py"),
                                            ("code", "env/requirements-cluster.txt"),
                                            ("code", "env/freeze.txt"),
                                            ("code", "src/triage/config.py"),
                                            ("code", "src/triage/data/splits.py"),
                                            ("code", "configs/study.yaml")])
def test_t15_2_partial_hash_file_refused(tmp_path, category, model):
    repo, data, commit = make_study_repo(tmp_path, anchor=False, tag=False)
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    doc["entries"] = [e for e in doc["entries"] if not (e["category"] == category and e["model"] == model)]
    head = _retag_with(repo, doc)
    assert head
    with pytest.raises(LockError, match=category):
        lock.check_lock(repo, data)


def test_t15_2_unregistered_analysis_file_refused(tmp_path):
    """A file under a registered directory that has no entry is refused (the directory must match the tag)."""
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    _write(repo / "src/triage/stats/extra.py", "EXTRA = 1\n")
    _retag_with(repo, json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8")))
    with pytest.raises(LockError, match="stats"):
        lock.check_lock(repo, data)


def test_t15_2_deleted_registered_directory_file_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    doc["entries"] = [e for e in doc["entries"] if e["path"] != "src/triage/guarantee/threshold.py"]
    _retag_with(repo, doc)
    with pytest.raises(LockError, match="guarantee"):
        lock.check_lock(repo, data)


def test_t15_2_path_escape_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    outside = tmp_path / "outside.csv"
    outside.write_text("a real file outside the repository\n", encoding="utf-8")
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    doc["entries"][0]["path"] = "../outside.csv"
    doc["entries"][0]["sha256"] = _sha(outside)
    _retag_with(repo, doc)
    with pytest.raises(LockError, match="resolves outside"):
        lock.check_lock(repo, data)


# ---------- make study fails closed ----------

def test_study_entry_point_fails_closed_without_the_studies(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    code = lock.main(["--repo", str(repo), "--data-root", str(data)])
    assert code != 0


def test_study_entry_point_refuses_without_tag_exit_code(tmp_path):
    repo, data, _ = make_study_repo(tmp_path, tag=False, anchor=False)
    assert lock.main(["--repo", str(repo), "--data-root", str(data)]) != 0


def test_t15_2_per_file_entries_under_a_model_satisfy_the_required_pair(tmp_path):
    """Scores and features are registered file by file: a required model is satisfied by 'model/file' entries."""
    repo, data, commit = make_study_repo(tmp_path, anchor=False, tag=False)
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    for e in doc["entries"]:
        if e["category"] == "scores" and e["model"] == "effnet_b3":
            e["model"] = "effnet_b3/scores.parquet"
    head = _retag_with(repo, doc)
    assert lock.check_lock(repo, data).tag_commit == head


@pytest.mark.parametrize("rel", ["registry/splits/milk10k_target_draw0.csv",
                                 "registry/splits/padufes20_target_draw0.csv",
                                 "registry/splits/target_draws.sha256"])
def test_t15_2_changed_target_split_file_refused(tmp_path, rel):
    repo, data, _ = make_study_repo(tmp_path)
    (repo / rel).write_text("changed target split\n", encoding="utf-8")
    with pytest.raises(LockError, match="sha256"):
        lock.check_lock(repo, data)


@pytest.mark.parametrize("model", ["milk10k_draw0", "padufes20_draw0", "target_draws"])
def test_t15_2_partial_hash_file_without_a_target_split_refused(tmp_path, model):
    repo, data, _ = make_study_repo(tmp_path, anchor=False, tag=False)
    doc = json.loads((repo / lock.HASH_FILE).read_text(encoding="utf-8"))
    doc["entries"] = [e for e in doc["entries"] if not (e["category"] == "targets" and e["model"] == model)]
    _retag_with(repo, doc)
    with pytest.raises(LockError, match="targets"):
        lock.check_lock(repo, data)


def test_passed_lock_then_studies_not_written_stops_with_study_not_ready(tmp_path):
    """The lock can pass while H1 to H3 are absent: `make study` must still refuse to report results."""
    repo, data, _ = make_study_repo(tmp_path)
    report = lock.check_lock(repo, data)
    with pytest.raises(lock.StudyNotReady):
        lock.run_studies(report, repo, data)


def test_t15_2_file_added_after_the_anchor_is_refused(tmp_path):
    """A package that shadows a registered module, committed after the tag, is caught at HEAD (not the tagged commit)."""
    repo, data, _ = make_study_repo(tmp_path)
    _write(repo / "src" / "triage" / "stats" / "intervals" / "__init__.py", "SHADOW = 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "after the anchor")
    with pytest.raises(LockError, match="stats"):
        lock.check_lock(repo, data)


def test_t15_2_file_deleted_after_the_anchor_is_refused(tmp_path):
    repo, data, _ = make_study_repo(tmp_path)
    _git(repo, "rm", "-q", "src/triage/stats/intervals.py")
    _git(repo, "commit", "-q", "-m", "delete a registered file")
    with pytest.raises(LockError, match="stats"):
        lock.check_lock(repo, data)
