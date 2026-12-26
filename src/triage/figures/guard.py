"""The one guard for the Task 14B routes: loaders, compute functions, figures, make and result tables.

Review-14 final review of 6c79b7f: each function had guarded itself, and that left gaps. Every route now calls these
checks instead, so a rule lives in one place.

Rules:
- DDI and MIDAS are refused everywhere: in dataset names, in image ids and in file names.
- The computation takes ISIC 2019 rows only. MILK10k and PAD-UFES-20 are refused by the computation until the tag
  prereg-v1 exists; the loader may read them only when the tag exists (Task 15 decides what happens after that).
- An image row that comes from a file must be in registry/splits/isic2019_source_seed0.csv with the same split. The
  registered file is checked against registry/splits/SHA256SUMS.txt before it is used.
- Before the tag, a real (unstamped) figure may come only from ISIC 2019 or from the F1 and F2 count files. The real
  F5 to F10 and F13 wait for the tag outright.
- The tag is read from this repository only, with git's environment cleared; the repository git finds must be this one.
- results written to registry/results take a fixed list of names and no per-image column.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
TAG = "prereg-v1"
ISIC = "isic2019"
DDI_MIDAS = ("ddi", "midas")
TARGETS = ("milk10k", "padufes20")
REGISTERED_SPLIT = "registry/splits/isic2019_source_seed0.csv"
SPLITS_SUMS = "registry/splits/SHA256SUMS.txt"
# Display round (review-14 part B, ruling 4): the three models' tables carry the model name in the file name.
# The plain names are what compute.write_results writes into one model's folder; the suffixed names are the copies in
# registry/results/. Both lists are fixed; a new name is added here explicitly.
RESULT_MODELS = ("dinov2_vitb14", "effnet_b3", "panderm_base")
RESULT_STEMS = ("f3_tradeoff", "f4_repeats", "f4_summary", "f11_reliability")
RESULT_NAMES = ("f3_tradeoff.csv", "f4_repeats.csv", "f4_summary.csv", "f11_reliability.csv") + tuple(
    f"{stem}_{model}.csv" for model in RESULT_MODELS for stem in RESULT_STEMS)
PER_IMAGE_COLUMNS = ("image_id", "lesion_id", "patient_id")
COUNT_FIGURES = ("f1", "f2")
REAL_FIGURES_NEED_TAG = ("f5", "f6", "f7", "f8", "f9", "f10", "f13")
REAL_FIGURES_ISIC_ONLY = ("f3", "f4", "f11", "f12")
_DDI_NAME = re.compile(r"(^|[^a-z])(ddi|midas)([^a-z]|$)")
_DDI_ID = re.compile(r"^(ddi|midas)[_\-]", re.IGNORECASE)


class GuardError(ValueError):
    """A route was refused by the shared guard. Every loader, compute function and figure raises this."""


def _names(values) -> set[str]:
    return {str(v).strip().lower() for v in values if str(v).strip()}


def refuse_ddi_name(name: str, where: str) -> None:
    """DDI and MIDAS by name: a file name or a dataset label."""
    if _DDI_NAME.search(str(name).lower()):
        raise GuardError(f"{where}: DDI and MIDAS never enter these figures or computations (refused: {name!r})")


def refuse_ddi_ids(ids, where: str) -> None:
    """DDI and MIDAS by row: an image id that carries the DDI or MIDAS prefix."""
    bad = [str(i) for i in ids if _DDI_ID.match(str(i))]
    if bad:
        raise GuardError(f"{where}: DDI and MIDAS rows never enter this route (e.g. {bad[:3]})")


def dataset_refusals(names, where: str, *, allow_targets: bool = False) -> None:
    """Refuse DDI and MIDAS always; refuse every dataset but ISIC 2019, and the targets unless allowed."""
    names = _names(names)
    ddi = sorted(names & set(DDI_MIDAS))
    if ddi:
        raise GuardError(f"{where}: DDI and MIDAS rows never enter this route (refused: {ddi})")
    targets = sorted(names & set(TARGETS))
    if targets and not allow_targets:
        raise GuardError(f"{where}: target dataset {targets} is refused until the tag {TAG} exists (registration)")
    other = sorted(names - {ISIC} - set(TARGETS))
    if other:
        raise GuardError(f"{where}: refuses datasets {other}; nothing is dropped silently")


def require_isic_rows(df: pd.DataFrame, where: str) -> None:
    """Every compute function that takes rows calls this first: only ISIC 2019 rows, no target, no DDI or MIDAS."""
    if "dataset" not in df.columns:
        raise GuardError(f"{where}: rows carry no dataset column; the computation needs ISIC 2019 rows")
    dataset_refusals(df["dataset"], where)
    if "image_id" in df.columns:
        refuse_ddi_ids(df["image_id"], where)


def tag_present(repo_root=REPO_ROOT) -> bool:
    """True only when this repository (the one git finds from repo_root, with git's environment cleared) carries the
    tag prereg-v1. A copy without its own .git inside a tagged repository is not this repository."""
    # Review-15 ruling 9: the light registration record (annotated tag, anchor, no DRAFT), with no file hashing.
    from triage.study import lock

    return lock.tag_is_registered(Path(repo_root))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def registered_split(repo_root=REPO_ROOT) -> dict[str, str]:
    """The registered ISIC split file as {image_id: split}, after its sha256 is checked against SHA256SUMS.txt."""
    repo = Path(repo_root)
    csv = repo / REGISTERED_SPLIT
    sums = repo / SPLITS_SUMS
    if not csv.exists() or not sums.exists():
        raise GuardError(f"the registered ISIC split file is missing under {repo}; rows cannot be checked")
    recorded = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.strip().partition(" ")
        if name.strip():
            recorded.setdefault(name.strip(), digest.strip())
    expected = recorded.get(Path(REGISTERED_SPLIT).name)
    if expected is None or _sha256(csv) != expected:
        raise GuardError("the registered ISIC split file does not match its recorded sha256")
    table = pd.read_csv(csv, dtype=str)
    return dict(zip(table["image_id"].astype(str), table["split"].astype(str)))


def require_registered(image_ids, splits, repo_root=REPO_ROOT, *, where: str) -> None:
    """Every ISIC image row must be in the registered split with the same split value (the same rule for any route
    that reads image rows from a file). splits=None checks membership only."""
    index = registered_split(repo_root)
    ids = [str(i) for i in image_ids]
    missing = [i for i in ids if i not in index]
    if missing:
        raise GuardError(f"{where}: {len(missing)} image(s) are not in the registered ISIC split (e.g. {missing[:3]}); "
                         "the rows are refused")
    if splits is not None:
        wrong = [i for i, s in zip(ids, splits) if index[i] != str(s)]
        if wrong:
            raise GuardError(f"{where}: {len(wrong)} image(s) carry a split other than the registered one "
                             f"(e.g. {wrong[:3]}); the rows are refused")


def admit_figure(figure: str, example: bool, names, repo_root=REPO_ROOT) -> None:
    """A figure's route check: DDI and MIDAS always; a real (unstamped) figure only as the review allows."""
    names = _names(names or [])
    ddi = sorted(names & set(DDI_MIDAS))
    if ddi:
        raise GuardError(f"{figure}: DDI and MIDAS rows never enter these figures (refused: {ddi})")
    if example or figure in COUNT_FIGURES:
        return
    if figure in REAL_FIGURES_NEED_TAG and not tag_present(repo_root):
        raise GuardError(f"{figure}: the real version is refused until the tag {TAG} exists (registration; Task 15)")
    if figure in REAL_FIGURES_ISIC_ONLY:
        extra = sorted(names - {ISIC})
        if extra:
            raise GuardError(f"{figure}: a real {figure.upper()} comes only from ISIC 2019 before the tag {TAG}; "
                             f"refused {extra}")


def output_allowed(out, repo_root=REPO_ROOT) -> None:
    """A real figure's files are written outside the repository. The directory, and the final .pdf and .png paths, are
    resolved (links included), so no symlink at the output name can move a file into the repository (ruling 4)."""
    out = Path(out)
    repo = Path(repo_root).resolve()
    landing = [out.parent.resolve(), out.parent.resolve() / out.name]
    landing += [(out.parent / (out.name + suffix)).resolve() for suffix in (".pdf", ".png")]
    for place in landing:
        if place == repo or repo in place.parents:
            raise GuardError("a real figure is written outside the repository: it stays on the cluster")


def result_name_ok(name: str) -> None:
    if name not in RESULT_NAMES:
        raise GuardError(f"result tables have fixed names {list(RESULT_NAMES)}; refused {name!r}")


def result_columns_ok(table: pd.DataFrame, name: str) -> None:
    bad = [c for c in PER_IMAGE_COLUMNS if c in table.columns]
    if bad:
        raise GuardError(f"{name}: per-image columns {bad} never go into a result table")


def one_row_count(df: pd.DataFrame, column: str, where: str) -> dict[str, int]:
    """One row count per dataset: a column that differs between rows of one dataset is refused, never picked."""
    out = {}
    for ds, g in df.groupby("dataset", sort=False):
        values = sorted({int(v) for v in g[column]})
        if len(values) != 1:
            raise GuardError(f"{where}: {column} differs between rows of {ds} ({values}); one row count per dataset")
        out[str(ds)] = values[0]
    return out
