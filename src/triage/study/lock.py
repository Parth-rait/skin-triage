"""Registration lock for `make study` (plan T15.1 and T15.2; registry/prereg.md must not say DRAFT in any letter case).

Every failure raises LockError, and the entry point returns non-zero. What is checked, in order:

1. The repository given is the top of its own git repository, and it is not a shallow clone (a clear message says so).
   GIT_* environment variables are stripped, and replace refs are not followed.
2. Uncommitted changes (`make study` and the loader, see `dirty_paths`): tracked changes under src/, registry/,
   configs/, env/ or the Makefile, and untracked files under src/, all refuse the run.
3. The tag `prereg-v1` exists and is an annotated tag that peels to a commit. HEAD descends from it.
4. The anchor record `registry/decisions/prereg-anchor.txt` exists at HEAD. Its first line names the tagged commit.
   Its `registration-id:` and `registration-date:` lines name the public registration, and every run prints them.
   A commit cannot contain its own SHA, and someone who rewrites the tag and the anchor together is caught only by the
   public registration (decision 2026-12-20-02; accepted limit, review-15 ruling 3).
5. The tagged prereg exists and does not contain the word DRAFT in any letter case.
6. The registered hashes are read from the TAGGED commit's blob of `registry/study_hashes.json`, never from the working
   tree. Field types are checked, every required (category, model) pair must be present, no pair may repeat.
   The analysis files (`REQUIRED_CODE`) and every tracked file in `REQUIRED_CODE_DIRS` must be registered, and no
   registered directory may hold an unregistered or missing file.
7. Every registered file exists under its root (repository or data root), stays inside it, and has its registered
   sha256. A missing file or missing root is a refusal, never a skip.
8. The running package versions equal the pins in `env/requirements-cluster.txt` (the registered bytes). numpy and
   torch come from the shared base environment and are not pinned there: their running versions are recorded in the
   report and printed, and nothing is checked against them.

Self-registration. `src/triage/study/lock.py` is one of the registered files. Its hash sits in the registered list, which
is committed with the tag, so an accidental edit to the lock changes its bytes and the run refuses. It does not stop a
deliberate edit made together with a new tag and anchor; only the public registration does that (see item 4).

Loader. `load_registered` is the only way study code reads a registered file. It requires a passed lock (cached once per
process, see `_passed_lock`) and a clean tree, reads the bytes once, hashes those same bytes and parses them. No path is
handed out. `read_isic2019_only` is the one stated pre-registration exception: ISIC 2019 files only, checked by path and
by the dataset column before any score is read, and never a target file.

`tag_is_registered` runs steps 1, 3, 4 and 5 without hashing any file. The figure guard uses it (review-15 ruling 9).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib
import importlib.metadata as md
import importlib.util
import io
import json
import os
import platform
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

LOCK_TAG = "prereg-v1"
HASH_FILE = "registry/study_hashes.json"
ANCHOR_FILE = "registry/decisions/prereg-anchor.txt"
PREREG_FILE = "registry/prereg.md"
REQUIREMENTS_FILE = "env/requirements-cluster.txt"
FREEZE_FILE = "env/freeze.txt"
MODELS = ("classic", "dinov2_vitb14", "effnet_b3", "panderm_base")
FINETUNE_MODELS = ("ensemble", "seed0", "seed1", "seed2", "seed3", "seed4")
CHECKPOINT_MODELS = ("seed0", "seed1", "seed2", "seed3", "seed4")
# The analysis files, registered by path (category "code"). labels.py is registered as label_map; the two directories
# are registered file by file (every tracked file in them).
REQUIRED_CODE = ("configs/study.yaml", REQUIREMENTS_FILE, FREEZE_FILE, "src/triage/scoring/heads.py",
                 "src/triage/scoring/features.py", "src/triage/study/lock.py", "src/triage/config.py",
                 "src/triage/data/splits.py")
# Every project module imported, directly or through another, by a registered module is registered too: the hash
# builder adds the import closure (import_closure) and tests/study/test_registered_closure.py checks it.
REQUIRED_CODE_DIRS = ("src/triage/guarantee", "src/triage/stats")
REQUIRED_PAIRS = (
    (("splits", "isic2019_source"), ("label_map", "labels"),
     ("targets", "milk10k_draw0"), ("targets", "padufes20_draw0"), ("targets", "target_draws"))
    + tuple(("heads", m) for m in MODELS)
    + tuple(("head_weights", m) for m in MODELS)
    + tuple(("features", m) for m in MODELS)
    + tuple(("scores", m) for m in MODELS)
    + tuple(("checkpoints", m) for m in CHECKPOINT_MODELS)
    + tuple(("scores_finetuned", m) for m in FINETUNE_MODELS)
    + tuple(("code", p) for p in REQUIRED_CODE)
)
BASES = ("repo", "data")
GUARDED_PREFIXES = ("src/", "registry/", "configs/", "env/", "Makefile")
UNTRACKED_GUARDED_PREFIXES = ("src/",)
_SHA = re.compile(r"^[0-9a-f]{64}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
# Same-line values only (review round 3, ruling 2): an empty field never takes the next line.
_REG_ID_LINE = re.compile(r"^registration-id:[ \t]*(.*?)[ \t]*$", re.MULTILINE)
_REG_DATE_LINE = re.compile(r"^registration-date:[ \t]*(.*?)[ \t]*$", re.MULTILINE)
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9.+_!-]+)\s*(#.*)?$")
DEFAULT_REPO = Path(__file__).resolve().parents[3]
STUDY_MODULES = ("h1", "h2", "h3")


class LockError(RuntimeError):
    """Any refusal of the study lock. The lock fails closed: every error is this error."""


class StudyNotReady(RuntimeError):
    """The lock passed, but H1 to H3 are not written. `make study` must still fail."""


@dataclass(frozen=True)
class LockReport:
    tag_commit: str
    head_commit: str
    n_entries: int
    registration_id: str | None = None
    registration_date: str | None = None
    running: dict = field(default_factory=dict, compare=False)


def _git(repo: Path, *args: str, allow_fail: bool = False) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    cmd = ["git", "--no-replace-objects", "-C", str(repo), *args]
    try:
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise LockError(f"git could not run: {exc}") from exc
    if proc.returncode != 0 and not allow_fail:
        raise LockError(f"git {args[0]} failed: {proc.stderr.strip()}")
    return proc.returncode, proc.stdout


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _entries_from_json(raw: str) -> list[dict]:
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise LockError(f"{HASH_FILE} in the tagged commit is not valid JSON") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("entries"), list):
        raise LockError(f"{HASH_FILE} in the tagged commit has no entries list")
    entries = doc["entries"]
    seen: set[tuple[str, str]] = set()
    for e in entries:
        if not isinstance(e, dict) or not all(k in e for k in ("category", "model", "base", "path", "sha256")):
            raise LockError("a registered entry lacks category, model, base, path or sha256")
        for key in ("category", "model", "base", "path", "sha256"):
            if not isinstance(e[key], str) or not e[key]:
                raise LockError(f"registered entry field {key!r} must be a non-empty string")
        if e["base"] not in BASES:
            raise LockError(f"entry {e['category']}/{e['model']} has unknown base {e['base']!r}")
        if not _SHA.match(e["sha256"]):
            raise LockError(f"entry {e['category']}/{e['model']} has a malformed sha256")
        key = (e["category"], e["model"])
        if key in seen:
            raise LockError(f"registered entry {key[0]}/{key[1]} appears twice")
        seen.add(key)
    missing = [f"{c}/{m}" for c, m in REQUIRED_PAIRS
               if not any(cat == c and (mod == m or mod.startswith(m + "/")) for cat, mod in seen)]
    if missing:
        raise LockError(f"missing registered entries (refused, not skipped): {missing}")
    return entries


# Kept as the name the tests and hash builder use; the parser itself never reads a file.
_load_entries = _entries_from_json


def _registration_record(repo: Path) -> tuple[str, str, str]:
    """Steps 1, 3, 4 and 5: returns (tag commit, registration id, registration date). Raises LockError."""
    repo = repo.resolve()
    if not repo.is_dir():
        raise LockError(f"repository not found: {repo}")
    _, top = _git(repo, "rev-parse", "--show-toplevel")
    if Path(top.strip()).resolve() != repo:
        raise LockError("the path given is not the top of its git repository")
    _, git_dir = _git(repo, "rev-parse", "--absolute-git-dir")
    if (Path(git_dir.strip()) / "shallow").exists():
        raise LockError("shallow clone: fetch the full history (git fetch --unshallow) before the study can be locked")

    ref = f"refs/tags/{LOCK_TAG}"
    rc, _ = _git(repo, "show-ref", "--verify", "--quiet", ref, allow_fail=True)
    if rc != 0:
        raise LockError(f"tag {LOCK_TAG} is missing: the study is not registered")
    _, kind = _git(repo, "cat-file", "-t", ref)
    if kind.strip() != "tag":
        raise LockError(f"tag {LOCK_TAG} must be annotated (object type tag), found {kind.strip()!r}")
    _, peeled = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
    commit = peeled.strip()
    if not _HEX40.match(commit):
        raise LockError("tag does not peel to a commit")
    rc, _ = _git(repo, "merge-base", "--is-ancestor", commit, "HEAD", allow_fail=True)
    if rc != 0:
        raise LockError("HEAD does not descend from the tagged commit")

    rc, anchor = _git(repo, "show", f"HEAD:{ANCHOR_FILE}", allow_fail=True)
    if rc != 0:
        raise LockError(f"anchor record {ANCHOR_FILE} is missing at HEAD")
    lines = anchor.strip().splitlines()
    first = lines[0].strip() if lines else ""
    if first != commit:
        raise LockError("anchor record does not name the tagged commit")
    ids = _REG_ID_LINE.findall(anchor)
    dates = _REG_DATE_LINE.findall(anchor)
    if len(ids) > 1 or len(dates) > 1:
        raise LockError(f"anchor record has a repeated field (refused): {len(ids)} registration-id, "
                        f"{len(dates)} registration-date lines")
    if not ids or not ids[0]:
        raise LockError("anchor record lacks registration-id (the public registration identifier)")
    if not dates or not dates[0]:
        raise LockError("anchor record lacks registration-date (the public registration date)")
    if not _ISO_DATE.match(dates[0]):
        raise LockError(f"registration-date must be a real YYYY-MM-DD date (refused): {dates[0]!r}")
    try:
        datetime.date.fromisoformat(dates[0])
    except ValueError as exc:
        raise LockError(f"registration-date is not a real calendar date (refused): {dates[0]!r}") from exc

    rc, prereg = _git(repo, "show", f"{commit}:{PREREG_FILE}", allow_fail=True)
    if rc != 0:
        raise LockError(f"tagged commit has no {PREREG_FILE}")
    if "draft" in prereg.lower():
        raise LockError("the tagged prereg still says DRAFT")
    return commit, ids[0], dates[0]


def dirty_paths(repo_root) -> list[str]:
    """Uncommitted changes that would make a run unreproducible (review-15 ruling 4).

    Tracked changes under src/, registry/, configs/, env/ or the Makefile, and untracked files under src/. Everything
    else (for example tests/ scratch files) is not listed."""
    repo = Path(repo_root).resolve()
    _, out = _git(repo, "status", "--porcelain", "--untracked-files=all")
    found = []
    for line in out.splitlines():
        if len(line) < 4:
            continue
        status, path = line[:2], line[3:].strip().strip('"')
        if status == "??":
            if path.startswith(UNTRACKED_GUARDED_PREFIXES):
                found.append(path)
        elif path.startswith(GUARDED_PREFIXES) or path == "Makefile":
            found.append(path)
    return found


def tag_is_registered(repo_root) -> bool:
    """True when the registration record is in order, without hashing any file. Any error gives False."""
    try:
        _registration_record(Path(repo_root))
    except (LockError, OSError, ValueError):
        return False
    return True


def _check_registered_directories(repo: Path, commit: str, entries: list[dict]) -> None:
    """Every tracked file of a registered directory is registered, and nothing else is: at the tagged commit AND at HEAD.

    The HEAD half matters: a file added (or a package directory created that shadows a registered module) after the
    tag would otherwise pass, since the tagged commit cannot see it (review-15 ruling 4, lock review of 2597890)."""
    registered = {e["path"] for e in entries if e["base"] == "repo"}
    for directory in REQUIRED_CODE_DIRS:
        listed = {p for p in registered if p.startswith(directory + "/")}
        for ref, label in ((commit, "the tagged commit"), ("HEAD", "HEAD")):
            _, out = _git(repo, "ls-tree", "-r", "--name-only", ref, "--", directory)
            tracked = {line for line in out.splitlines() if line}
            unregistered = sorted(tracked - listed)
            absent = sorted(listed - tracked)
            if unregistered or absent:
                raise LockError(f"{directory} does not match {label} (refused): "
                                f"unregistered {unregistered}, registered but absent {absent}")


_NAME_NORMAL = re.compile(r"[-_.]+")


def _normalise(name: str) -> str:
    return _NAME_NORMAL.sub("-", name).lower()


def parse_pins(text: str) -> dict[str, str]:
    """name -> pinned version from `name==version` lines. Comments and blank lines are skipped; any other line raises."""
    pins: dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _PIN.match(line)
        if not match:
            raise LockError(f"unreadable requirement line {number} (refused, not dropped): {raw!r}")
        name = _normalise(match.group(1))
        if name in pins:
            raise LockError(f"requirement {name} is pinned twice (refused)")
        pins[name] = match.group(2)
    return pins


def merged_pins(requirements_text: str, freeze_text: str) -> dict[str, str]:
    """Every pinned package, from both registered pin files. Ruling 1: the whole freeze file is enforced, not only numpy
    and torch, because every package in it can change a fit or a bootstrap draw (scipy, scikit-learn, pandas, pyarrow).
    The requirements file is the subset of the freeze that the project pins. A package in both files must agree."""
    req = parse_pins(requirements_text)
    freeze = parse_pins(freeze_text)
    conflicts = [f"{n}: {REQUIREMENTS_FILE} {req[n]} vs {FREEZE_FILE} {freeze[n]}"
                 for n in sorted(set(req) & set(freeze)) if req[n] != freeze[n]]
    if conflicts:
        raise LockError(f"conflict between {REQUIREMENTS_FILE} and {FREEZE_FILE} (refused): {conflicts}")
    missing = [name for name in ("numpy", "torch") if name not in freeze]
    if missing:
        raise LockError(f"{FREEZE_FILE} must pin numpy and torch (refused): {missing} are not pinned")
    return {**req, **freeze}


_IMPORT_ROOT = "triage"


_DYNAMIC_IMPORTS = ("__import__", "importlib.import_module", "import_module")


def _call_name(func) -> str:
    import ast

    parts = []
    cur = func
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return ""


def dynamic_import_sites(path: Path) -> list[tuple[str, str]]:
    """(enclosing function, call) for every dynamic import in a source file: __import__ and importlib.import_module.
    Registered code may not contain one (review round 3, ruling 5), except run_studies in this file."""
    import ast

    sites: list[tuple[str, str]] = []

    class _Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.stack = ["<module>"]

        def visit_FunctionDef(self, node):
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Call(self, node):
            name = _call_name(node.func)
            if name in _DYNAMIC_IMPORTS:
                sites.append((self.stack[-1], name))
            self.generic_visit(node)

    _Visitor().visit(ast.parse(Path(path).read_text(encoding="utf-8")))
    return sites


def _imported_names(path: Path, src_root: Path) -> set[str]:
    """Dotted names a source file imports, directly, through a relative import (resolved against its package), or
    through a dynamic import with a literal name. `import a.b` gives a.b; `from a import b` gives a and a.b."""
    import ast

    rel = Path(path).relative_to(src_root).with_suffix("")
    package = list(rel.parts[:-1])
    found: set[str] = set()
    for node in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                if node.level - 1 > len(package):
                    continue
                base = package[: len(package) - (node.level - 1)]
                module = ".".join([*base, *([node.module] if node.module else [])])
            else:
                module = node.module or ""
            if module:
                found.add(module)
                found.update(f"{module}.{alias.name}" for alias in node.names)
            else:
                found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Call) and _call_name(node.func) in _DYNAMIC_IMPORTS and node.args:
            if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                found.add(node.args[0].value)
    return found


def _project_files_for(src_root: Path, dotted: str) -> list[Path]:
    """The file that defines a project module, and the __init__.py of every package above it (importing a submodule
    runs those). Empty for anything outside the project package."""
    parts = dotted.split(".")
    if parts[0] != _IMPORT_ROOT:
        return []
    found = []
    module = src_root.joinpath(*parts).with_suffix(".py")
    package = src_root.joinpath(*parts, "__init__.py")
    if module.is_file():
        found.append(module)
    elif package.is_file():
        found.append(package)
    else:
        return []
    for i in range(1, len(parts)):
        init = src_root.joinpath(*parts[:i], "__init__.py")
        if init.is_file():
            found.append(init)
    return found


def import_closure(src_root: Path, starts) -> set[Path]:
    """Every project file (under src_root) that the start files import, directly or through another, and themselves."""
    src = Path(src_root)
    seen: set[Path] = set()
    todo = [Path(p) for p in starts]
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        for name in _imported_names(path, src):
            todo.extend(_project_files_for(src, name))
        for init in _project_files_for(src, _package_of(src, path)):
            todo.append(init)
    return seen


def _package_of(src: Path, path: Path) -> str:
    """The dotted package of a file: its own module name, so its ancestors' __init__.py files are included."""
    rel = path.relative_to(src).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _installed_version(name: str) -> str | None:
    try:
        return md.version(name)
    except md.PackageNotFoundError:
        return None


def package_mismatches(pins: dict[str, str], installed=None) -> list[str]:
    """Each pin that the running environment does not match. `installed(name)` returns the running version or None."""
    lookup = installed or _installed_version
    out = []
    for name, pinned in sorted(pins.items()):
        actual = lookup(name)
        if actual != pinned:
            out.append(f"{name}: pinned {pinned}, running {actual or 'missing'}")
    return out


def _running_versions(pins: dict[str, str], installed) -> dict:
    names = sorted(set(pins) | {"numpy", "torch"})
    versions = {name: installed(name) for name in names}
    versions["python"] = platform.python_version()
    return versions


def _lock_state(repo: Path, data_root, installed=None) -> tuple[LockReport, list[dict]]:
    """Every check of the lock. Returns the report and the tagged registered entries."""
    commit, reg_id, reg_date = _registration_record(repo)
    _, raw = _git(repo, "show", f"{commit}:{HASH_FILE}", allow_fail=True)
    if not raw:
        raise LockError(f"tagged commit has no {HASH_FILE}")
    entries = _entries_from_json(raw)
    _check_registered_directories(repo, commit, entries)
    verify_files(entries, repo, data_root)
    for entry in entries:
        if entry["base"] == "repo" and entry["path"].startswith("src/triage/") and entry["path"].endswith(".py"):
            try:
                sites = dynamic_import_sites(repo / entry["path"])
            except SyntaxError as exc:
                raise LockError(f"registered source does not parse (refused): {entry['path']}: {exc.msg}") from exc
            for func, call in sites:
                if entry["path"] == "src/triage/study/lock.py" and func == "run_studies":
                    continue
                raise LockError(f"dynamic import in registered code (refused): {entry['path']} {func} {call}")
    try:
        pins = merged_pins((repo / REQUIREMENTS_FILE).read_text(encoding="utf-8"),
                           (repo / FREEZE_FILE).read_text(encoding="utf-8"))
    except UnicodeDecodeError as exc:
        raise LockError(f"a pin file is not text (refused): {exc}") from exc
    lookup = installed or _installed_version
    mismatches = package_mismatches(pins, lookup)
    if mismatches:
        raise LockError(f"running packages differ from {REQUIREMENTS_FILE} (refused): {mismatches}")
    _, head = _git(repo, "rev-parse", "HEAD")
    report = LockReport(tag_commit=commit, head_commit=head.strip(), n_entries=len(entries),
                        registration_id=reg_id, registration_date=reg_date,
                        running=_running_versions(pins, lookup))
    return report, entries


def check_lock(repo_root, data_root, installed=None) -> LockReport:
    """Run every check. Returns a LockReport, or raises LockError. `installed` replaces the running-version lookup."""
    report, _ = _lock_state(Path(repo_root).resolve(), data_root, installed)
    return report


_MEMO: dict[tuple[str, str | None], tuple[tuple[str, str], tuple[LockReport, list[dict]]]] = {}


def _state_key(repo: Path) -> tuple[str, str]:
    """The tag commit and HEAD the registration was checked against (review round 3, ruling 3)."""
    _, tag = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{LOCK_TAG}^{{commit}}", allow_fail=True)
    _, head = _git(repo, "rev-parse", "HEAD")
    return (tag.strip(), head.strip())


def _passed_lock(repo: Path, data_root) -> tuple[LockReport, list[dict]]:
    """A passed lock for this process. Checked on every call: the clean tree, and that the tag and HEAD are the ones the
    registration was checked against. A moved tag or a new HEAD runs the whole lock again (ruling 3)."""
    key = (str(repo), None if data_root is None else str(Path(data_root).resolve()))
    dirty = dirty_paths(repo)
    if dirty:
        raise LockError(f"uncommitted changes under src/, registry/, configs/, env/ or the Makefile (refused): {dirty}")
    state = _state_key(repo)
    cached = _MEMO.get(key)
    if cached is None or cached[0] != state:
        _MEMO.pop(key, None)
        _MEMO[key] = (state, _lock_state(repo, data_root))
    return _MEMO[key][1]


def verify_files(entries: list[dict], repo_root, data_root) -> None:
    """Every registered file exists under its root, stays inside it, and has its registered sha256. Raises LockError.

    Public so that the registered hash file can be checked against the real data without creating the tag.
    """
    if data_root is None and any(e["base"] == "data" for e in entries):
        raise LockError("no data root given, and the registered files live under one (refused)")
    repo = Path(repo_root).resolve()
    data = Path(data_root).resolve() if data_root is not None else None
    for e in entries:
        base = repo if e["base"] == "repo" else data
        if base is None:
            raise LockError("no data root given (refused)")
        target = (base / e["path"]).resolve()
        if not target.is_relative_to(base.resolve()):
            raise LockError(f"{e['path']} resolves outside its root (refused)")
        if not target.is_file():
            raise LockError(f"missing registered file {e['category']}/{e['model']}: {e['path']}")
        try:
            actual = _sha256(target)
        except PermissionError as exc:
            raise LockError(_closed_message(e["path"])) from exc
        if actual != e["sha256"]:
            raise LockError(f"sha256 mismatch for {e['category']}/{e['model']}: {e['path']}")


def _closed_message(path: str) -> str:
    """What a person does when a registered file cannot be read (decision 2026-12-24-21)."""
    return (f"registered file is closed (read permission removed): {path}. Target score files are closed until the "
            "tag prereg-v1 exists and the lock passes (decision 2026-12-24-21); do not reopen them. Only the person who "
            "registers the study reopens them, from ~/skin-triage-run/main/target-scores-closed-2026-12-24.txt, "
            "after the tag is made.")


def _parse_parquet(data: bytes):
    import pandas as pd

    return pd.read_parquet(io.BytesIO(data))


def _parse_csv(data: bytes):
    import pandas as pd

    return pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)


def _parse_json(data: bytes):
    return json.loads(data.decode("utf-8"))


def _parse_npz(data: bytes) -> dict:
    import numpy as np

    with np.load(io.BytesIO(data), allow_pickle=False) as arrays:
        return {name: arrays[name] for name in arrays.files}


def _parser_for(suffix: str):
    table = {".parquet": _parse_parquet, ".csv": _parse_csv, ".json": _parse_json, ".npz": _parse_npz}
    if suffix.lower() not in table:
        raise LockError(f"unknown format {suffix!r} (refused)")
    return table[suffix.lower()]


def load_registered(category: str, model: str, *, repo_root, data_root=None):
    """The only way study code reads a registered file. Needs a passed lock and a clean tree. Returns parsed data."""
    repo = Path(repo_root).resolve()
    _, entries = _passed_lock(repo, data_root)
    matches = [e for e in entries if e["category"] == category and e["model"] == model]
    if len(matches) != 1:
        raise LockError(f"{category}/{model} is not a registered entry (refused)")
    entry = matches[0]
    base = (repo if entry["base"] == "repo" else Path(data_root).resolve())
    target = (base / entry["path"]).resolve()
    if not target.is_relative_to(base.resolve()):
        raise LockError(f"{entry['path']} resolves outside its root (refused)")
    parse = _parser_for(Path(entry["path"]).suffix)
    try:
        with target.open("rb") as handle:
            data = handle.read()
    except PermissionError as exc:
        raise LockError(_closed_message(entry["path"])) from exc
    except OSError as exc:
        raise LockError(f"registered file missing or unreadable: {entry['path']}") from exc
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise LockError(f"sha256 mismatch for {category}/{model}: {entry['path']} (refused)")
    return parse(data)


# ---------- the stated pre-registration exception (ISIC 2019 only) ----------

ISIC_ONLY_NAME = re.compile(r"^isic2019(_[a-z0-9]+)*\.parquet$")
RESTRICTED_PARTS = ("milk10k", "padufes", "ddi", "midas")
SCORE_LIKE_PREFIXES = ("score", "prob", "p_", "logit", "pred")


def _normalised(text: str) -> str:
    """Lower case, letters and digits only: pad-ufes20, PAD_UFES-20 and padufes20 all become padufes20 (ruling 4)."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _refuse_non_isic(path: Path) -> None:
    """ISIC 2019 by name (isic2019*.parquet) or by its folder (features-v3/isic2019/<model>.parquet). Any restricted
    dataset name in any part, after normalisation, refuses the file, whichever rule matched."""
    in_isic_folder = path.parent.name == "isic2019" and path.suffix == ".parquet"
    if not (ISIC_ONLY_NAME.match(path.name) or in_isic_folder):
        raise LockError(f"not an ISIC 2019 file (refused before opening): {path.name}")
    for part in path.parts:
        if any(token in _normalised(part) for token in RESTRICTED_PARTS):
            raise LockError(f"not an ISIC 2019 file (refused before opening): {path} names a restricted dataset")


def _registered_isic_feature_entries() -> list[dict]:
    """The registered ISIC feature entries of the committed hash list (empty if the list is absent)."""
    hash_file = Path(__file__).resolve().parents[3] / HASH_FILE
    if not hash_file.is_file():
        return []
    doc = json.loads(hash_file.read_text(encoding="utf-8"))
    return [e for e in doc.get("entries", []) if e.get("category") == "features" and "isic2019" in e.get("path", "")]


def read_isic2019_only(path, *, registered_features=None):
    """Pre-registration exception (Task 15 item 2): an ISIC 2019 parquet file, and nothing else.

    Before any value is read: the given path and its symlink-resolved path must be ISIC 2019 names with no restricted
    dataset in any part (after normalisation). Then, on one open handle:
    - a file with a `dataset` column must hold only `isic2019`, with no nulls (ISIC scores and out-of-fold tables);
    - a file without one must sit in a features folder, carry no score-like column (score, prob, p_*, logit, pred*), and
      its bytes must match a registered ISIC feature entry with the same last two path parts (ruling 4). The entries are
      `registered_features` (dicts with path and sha256) or, by default, the committed hash list.
    A refused path is never opened.
    """
    import hashlib
    import io

    import pandas as pd
    import pyarrow.parquet as pq

    given = Path(path)
    _refuse_non_isic(given)
    resolved = given.resolve()
    _refuse_non_isic(resolved)
    with resolved.open("rb") as handle:
        table = pq.ParquetFile(handle)
        names = table.schema_arrow.names
        if table.metadata.num_rows == 0:
            raise LockError(f"empty file (refused): {given.name}")
        if "dataset" in names:
            values = table.read(columns=["dataset"]).column("dataset").to_pylist()
            bad = sorted({str(v) for v in values if v != "isic2019"})
            if bad or any(v is None for v in values):
                raise LockError(f"dataset column names other than isic2019 (refused): {bad}")
            handle.seek(0)
            return pd.read_parquet(handle)
        if not any(part.lower().startswith("features") for part in resolved.parts):
            raise LockError(f"no dataset column and not in a features folder (refused): {given.name}")
        scores = [n for n in names if n.lower().startswith(SCORE_LIKE_PREFIXES)]
        if scores:
            raise LockError(f"feature file carries score-like columns (refused): {scores}")
        handle.seek(0)
        data = handle.read()
    sha = hashlib.sha256(data).hexdigest()
    entries = _registered_isic_feature_entries() if registered_features is None else list(registered_features)
    tail = tuple(resolved.parts[-2:])
    if not any(e["sha256"] == sha and tuple(Path(e["path"]).parts[-2:]) == tail for e in entries):
        raise LockError(f"feature file is not registered (its bytes match no registered ISIC 2019 feature entry): "
                        f"{given.name}")
    return pd.read_parquet(io.BytesIO(data))


# ---------- the entry point ----------

def run_studies(report: LockReport, repo_root, data_root) -> None:
    """Runs H1 to H3 once they are written (Tasks 16 to 18). Until then the study cannot run, even after the lock passes.

    Each module exposes run(report, repo_root, data_root). They are imported here, not at import time, so that this
    file can be registered before they exist.
    """
    missing = [m for m in STUDY_MODULES if importlib.util.find_spec(f"triage.study.{m}") is None]
    if missing:
        raise StudyNotReady(f"{missing} not written yet; nothing was run (lock passed at {report.tag_commit})")
    for name in STUDY_MODULES:
        importlib.import_module(f"triage.study.{name}").run(report, repo_root, data_root)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Refuse to run the study unless the registration lock passes.")
    parser.add_argument("--repo", default=str(DEFAULT_REPO))
    parser.add_argument("--data-root", default=os.environ.get("TRIAGE_DATA_ROOT"))
    args = parser.parse_args(argv)
    try:
        dirty = dirty_paths(args.repo)
        if dirty:
            print(f"LOCK REFUSED: uncommitted changes under src/, registry/, configs/, env/ or the Makefile: {dirty}",
                  file=sys.stderr)
            return 2
        report = check_lock(args.repo, args.data_root)
        print(f"lock OK: tag {LOCK_TAG} at {report.tag_commit}; head {report.head_commit}; "
              f"{report.n_entries} registered entries match; registration {report.registration_id} "
              f"dated {report.registration_date}; running {report.running}")
        run_studies(report, args.repo, args.data_root)
    except LockError as exc:
        print(f"LOCK REFUSED: {exc}", file=sys.stderr)
        return 2
    except StudyNotReady as exc:
        print(f"STUDY NOT RUN: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # fail closed on anything unexpected
        print(f"LOCK REFUSED (unexpected error): {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
