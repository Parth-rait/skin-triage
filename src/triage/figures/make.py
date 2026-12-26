"""`make figures` driver (plan 5.6, Task 14B): redraw the real figures from hash-checked files.

Rule (review-14 item 1): a real, unstamped figure is drawn only from files whose recorded sha256 is checked first.
The bytes are hashed once, and the same bytes are parsed, so a file cannot change between the check and the read.
An input that this run uses and that is missing, changed, unlisted or repeated in the sums stops the whole run with an
error, before any figure is drawn. Files in the sums that this run does not use are normal and are not checked.

Inputs: F1 and F2 from registry/splits/ (counts only). F3, F4 and F11 from aggregate tables in registry/results/
(written by triage.figures.compute, with SHA256SUMS.txt). F12 and F13 need per-image data that never enters git:
they are drawn on the cluster, not here.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import sys
from pathlib import Path

import pandas as pd

from triage.figures import guard, plots

REPO_ROOT = Path(__file__).resolve().parents[3]
SPLITS_SUMS = "registry/splits/SHA256SUMS.txt"
RESULTS_SUMS = "registry/results/SHA256SUMS.txt"

# figure -> (input files relative to the repository, the sums file that records their sha256)
SOURCES = {
    "f1": (("registry/splits/f1_study_flow.csv",), SPLITS_SUMS),
    "f2": (("registry/splits/f2_cancer_mix.csv",), SPLITS_SUMS),
    "f3": (("registry/results/f3_tradeoff_dinov2_vitb14.csv",), RESULTS_SUMS),
    "f4": (("registry/results/f4_repeats_dinov2_vitb14.csv", "registry/results/f4_summary_dinov2_vitb14.csv"),
           RESULTS_SUMS),
    "f11": (("registry/results/f11_reliability_dinov2_vitb14.csv",), RESULTS_SUMS),
}
PENDING = {
    "f12": "needs per-image data that stays on the cluster; drawn by a cluster command, not make figures",
    "f13": "needs per-image embedding coordinates that stay on the cluster",
}
DEFAULT_FIGURES = ("f1", "f2", "f3", "f4", "f11")  # display round: DINOv2's F3, F4 and F11 come from registry/results
DEFAULT_OUT = "reports/figures"
F4_TITLE = "Measured miss rates vary widely between calibrations, even when nothing changes"  # decision rev. 1


class MakeError(Exception):
    """A run stopped: a missing, changed or unlisted input, a repeated sums entry, or an unknown figure."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_sums(path: Path) -> dict[str, str]:
    """`<sha256>  <name>` lines. A name listed twice is refused, because it would be ambiguous."""
    sums: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        digest, _, name = line.strip().partition(" ")
        name = name.strip()
        if not name or len(digest) != 64:
            raise MakeError(f"{path.name}: malformed line {line!r}")
        if name in sums:
            raise MakeError(f"{path.name}: {name} is listed more than once (repeated entry)")
        sums[name] = digest
    return sums


def _verified_bytes(path: Path, sums_path: Path) -> bytes:
    """Hash the file's bytes against the recorded sha256 and return those same bytes."""
    if not sums_path.is_file():
        raise MakeError(f"{sums_path.name} is missing: {sums_path}")
    sums = _read_sums(sums_path)
    if not path.is_file():
        raise MakeError(f"missing input file: {path}")
    if path.name not in sums:
        raise MakeError(f"{path.name} is not listed in {sums_path.name}; its sha256 is not recorded")
    data = path.read_bytes()
    got = _sha256(data)
    if got != sums[path.name]:
        raise MakeError(f"{path} sha256 {got} does not match the recorded {sums[path.name]}")
    return data


_DS_NAME = {"isic2019": "ISIC 2019", "milk10k": "MILK10k", "padufes20": "PAD-UFES-20"}


def _f1_title(df: pd.DataFrame) -> str:
    """The finding, from the counts: images used for the study against all images, and set-aside images.
    Study use: ISIC 2019 = usable rows (training and test); MILK10k and PAD-UFES-20 = target draw 0 (pool + test).
    Set-aside images are never counted as used."""
    parts = []
    for ds, g in df.groupby("dataset", sort=False):
        step = g["step"].str.lower()
        total = int(g.loc[step.str.startswith("rows hashed"), "images"].sum())
        draws = g.loc[step.str.startswith("target draw"), "images"]
        used = int(draws.sum()) if len(draws) else int(g.loc[step.str.startswith("usable"), "images"].sum())
        set_aside = int(g.loc[step.str.startswith("unsplit"), "images"].sum())
        text = f"{_DS_NAME.get(str(ds).lower(), ds)} {used:,} of {total:,} images"
        if set_aside:
            text += f" ({set_aside:,} set aside: shares a duplicate cluster with ISIC 2019)"
        parts.append(text)
    return "Used for the study: " + "; ".join(parts)


_CANCER_PLAIN = {"MEL": "melanoma", "BCC": "basal cell carcinoma", "SCC": "squamous cell carcinoma"}
_DS_PLAIN = {"isic2019": "ISIC 2019", "milk10k": "MILK10k", "padufes20": "PAD-UFES-20"}


def _f2_title(df: pd.DataFrame) -> str:
    """The finding, computed from the counts: which cancer type is largest in each dataset."""
    by_type: dict[str, list[str]] = {}
    for ds, g in df.groupby("dataset", sort=False):
        cancers = g[g["subtype"].isin(("MEL", "BCC", "SCC"))]
        top = cancers.groupby("subtype")["lesions"].sum().idxmax()
        by_type.setdefault(top, []).append(_DS_PLAIN.get(str(ds).lower(), str(ds)))
    parts = [f"{_CANCER_PLAIN[t]} in {' and '.join(names)}" for t, names in by_type.items()]
    return "Largest cancer type: " + "; ".join(parts)


def _attrs(df: pd.DataFrame, title: str, population: str) -> pd.DataFrame:
    frame = df.copy()
    frame.attrs = {"example": False, "title": title, "population": population}
    return frame


def _load(repo_root: Path, rels, sums_rel: str) -> list[bytes]:
    return [_verified_bytes(repo_root / rel, repo_root / sums_rel) for rel in rels]


def run(figures, out, repo_root: Path = REPO_ROOT) -> list[Path]:
    """Draw each named real figure. Raises MakeError before drawing anything that fails its checks."""
    repo_root = Path(repo_root)
    known = set(SOURCES) | set(PENDING)
    for name in figures:
        if name not in known:
            raise MakeError(f"unknown figure {name!r}; known: {sorted(known)}")
        if name in PENDING:
            raise MakeError(f"{name.upper()} has no real route in make figures: {PENDING[name]}")
    # Every requested input is loaded and checked against its recorded sha256 before the first figure is drawn
    # (review-14 final review, ruling 12). The F2 check needs F1, so F1 is loaded whenever F2 is asked for.
    loaded = {name: _load(repo_root, *SOURCES[name]) for name in figures}
    if "f2" in figures and "f1" not in loaded:
        loaded["f1"] = _load(repo_root, *SOURCES["f1"])
    made: list[Path] = []
    for name in figures:
        rels, sums_rel = SOURCES[name]
        blobs = loaded[name]
        shas = [_sha256(b)[:12] for b in blobs]
        try:
            if name == "f1":
                df = pd.read_csv(io.BytesIO(blobs[0]))
                pop = (f"Counts: registry/splits/f1_study_flow.csv (sha256 {shas[0]}). Zero-image rows left out. "
                       "Actinic keratosis: training only for ISIC 2019 (plan 3.3), sensitivity check elsewhere. "
                       "Lesion and cluster counts are per row, not summed. Aggregate only.")
                pdf = plots.f1(_attrs(df, _f1_title(df), pop), Path(out) / "f1_study_flow")
            elif name == "f2":
                df = pd.read_csv(io.BytesIO(blobs[0]))
                f1_blob = loaded["f1"][0]
                problems = plots.f2_against_f1_problems(df, pd.read_csv(io.BytesIO(f1_blob)))
                if problems:
                    raise MakeError("F2 does not agree with F1: " + "; ".join(problems))
                pop = f"Counts from registry/splits/f2_cancer_mix.csv (sha256 {shas[0]}); aggregate only, no images"
                pdf = plots.f2(_attrs(df, _f2_title(df), pop), Path(out) / "f2_cancer_mix")
            elif name == "f3":
                df = pd.read_csv(io.BytesIO(blobs[0]))
                pop = f"{plots.display_name('dinov2_vitb14')}; sha256 {shas[0]}. {plots.F3_PICKED_CAPTION}"
                pdf = plots.f3(_attrs(df, plots.f3_finding(df), pop), Path(out) / "f3_tradeoff")
            elif name == "f4":
                df = pd.read_csv(io.BytesIO(blobs[0]))
                summ = pd.read_csv(io.BytesIO(blobs[1]))
                row = summ.iloc[0].to_dict()
                summary_keys = ("n_repeats", "observed_share_above_beta", "expected_share_above_beta",
                                "design_share_above_beta", "tied_cancer_scores")
                df.attrs = {"example": False, "title": F4_TITLE, "population": plots.F4_CAPTION,
                            **{k: row[k] for k in summary_keys}}
                pdf = plots.f4(df, Path(out) / "f4_repeats")
            else:  # f11
                df = pd.read_csv(io.BytesIO(blobs[0]))
                pop = (f"{plots.display_name('dinov2_vitb14')}, ISIC 2019 test, biopsy rule (decision 2026-12-21-16): "
                       f"observed cancer rate among confirmed cancers and all non-cancers, by score band; "
                       f"Wilson 95% intervals; sha256 {shas[0]}")
                title = plots.f11_finding(df, plots.display_name("dinov2_vitb14"))
                frame = _attrs(df, title, pop)
                # the printed n is the row count that compute wrote into the results table (rows_in_dataset); the
                # figure checks that its bins add up to it
                if "rows_in_dataset" not in df.columns:
                    raise ValueError("the F11 results table has no rows_in_dataset column (compute writes it)")
                frame.attrs["n_rows"] = guard.one_row_count(df, "rows_in_dataset", "F11")  # one count per dataset, or refused
                pdf = plots.f11(frame, Path(out) / "f11_reliability")
        except ValueError as err:  # a figure refused its input (balance, DDI, a missing field, a bad interval)
            raise MakeError(f"{name.upper()} refused its input: {err}") from err
        made.append(pdf)
    return made


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Redraw the real figures from hash-checked inputs.")
    parser.add_argument("figures", nargs="*", default=list(DEFAULT_FIGURES))
    parser.add_argument("--out", default=None, help=f"output folder (default: {DEFAULT_OUT} under the repository)")
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root)
    out = Path(args.out) if args.out else repo_root / DEFAULT_OUT
    try:
        made = run(args.figures, out, repo_root)
    except MakeError as err:
        print(f"make figures stopped: {err}", file=sys.stderr)
        return 1
    for path in made:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
