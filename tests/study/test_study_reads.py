"""Study code reads registered files only through `lock.load_registered` (review-15 ruling 1).

An AST scanner looks at every module under src/triage/study/ (every subpackage too) and lists each READ of a score or
feature file that does not use an approved route: calls AND references (`map(pd.read_parquet, paths)`,
`r = pd.read_parquet`), pandas, pyarrow (parquet and dataset), numpy, json, pathlib and open, and reader functions of
other triage modules. Aliases are resolved through the imports.

Two routes are approved and never flagged: `lock.load_registered` (registered files, after a passed lock) and
`lock.read_isic2019_only` (the stated pre-registration exception: ISIC 2019 files only, checked by path and by the
dataset column). lock.py and hash_registry.py may read in the named functions of ALLOWED_FUNCTIONS only.

Every other flagged read is in one of two lists, and the scanner must match them exactly:
- PENDING_EDITS: score or feature reads that must move to read_isic2019_only (the edit is in the Task 15 report). Delete
  the entry when the edit lands; a stale entry fails the test.
- NON_SCORE_READS: reads that can never go through read_isic2019_only (CSV splits, raw labels, count JSON). Each has a
  reason. A new read fails the test; a removed read must also be deleted here.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

STUDY = Path(__file__).resolve().parents[2] / "src" / "triage" / "study"
APPROVED = {"load_registered", "read_isic2019_only"}
LOADER_NAME = re.compile(r"^_?(load|read)(_|$)")
EXTRA_READERS = {"open", "ParquetFile", "ParquetDataset", "memmap", "fromfile", "loadtxt", "genfromtxt"}
READER_PREFIXES = ("pyarrow.dataset",)
# Functions of these triage modules that read a file themselves.
READER_MODULES = {"triage.scoring.heads", "triage.scoring.classic", "triage.scoring.finetune",
                  "triage.data.splits", "triage.data.labels", "triage.data.download"}
READER_ATTRS = {"run", "read_scores"}

# lock.py and hash_registry.py may read in these functions only, and never parse a target score (see their docstrings).
ALLOWED_FUNCTIONS = {
    "lock.py": {"load_registered", "read_isic2019_only", "_sha256", "_parse_parquet", "_parse_csv", "_parse_npz",
                "_lock_state", "_imported_names", "run_studies", "dynamic_import_sites", "_call_name",
                "_registered_isic_feature_entries"},
    "hash_registry.py": {"_read_sums", "_sha256_file", "entries_from_sums", "refit_head", "load_heads", "write_heads",
                         "refit_main", "_manifest_fingerprint", "main"},
}

# (module, enclosing function, resolved call) that must move to read_isic2019_only (Task 15 report, exact edits).
PENDING_EDITS: dict[str, set[tuple[str, str, str]]] = {}  # empty: every ISIC score and feature read uses read_isic2019_only

# Reads of non-score inputs that read_isic2019_only cannot serve. Each reason is part of the record.
NON_SCORE_READS: dict[str, dict[tuple[str, str], str]] = {
    "direction_run.py": {
        ("train_labels", "pandas.read_csv"):
            "ISIC 2019 split CSV (registered in registry/splits); a label input, not a score or feature",
        ("train_labels", "triage.data.splits._load_isic_api"):
            "ISIC 2019 API metadata pages (labels); not a score or feature",
    },
    "power_run.py": {
        ("main", "pandas.read_csv"):
            "MILK10k and ISIC split CSVs (registered); the MILK10k split feeds COUNTS only (plan Task 15)",
        ("main", "triage.data.splits.load_labelled"):
            "labels of every dataset, used for COUNTS only (plan Task 15: target counts, never miss rates)",
    },
    "power_scenarios.py": {
        ("main", "<expr>.read_text"): "count JSON written by power_run.py; not a score or feature",
    },
    "power_scenarios_main.py": {
        ("main", "<expr>.read_text"): "count JSON written by power_run.py; not a score or feature",
    },
    "direction_units.py": {
        ("main", "z.open"):
            "PAD-UFES-20 metadata.csv inside the raw zip: labels for COUNTS only; not a score or feature",
        ("main", "pandas.read_csv"):
            "registered PAD-UFES-20 draw-0 split CSV: membership for COUNTS only",
        ("main", "<expr>.read_text"):
            "registered H2 direction result JSON; not a score or feature",
    },
    "report_numbers.py": {
        ("_rows_from_files", "<expr>.read_text"): "registered result JSON files; not a score or feature",
        ("assemble_camera", "<expr>.read_text"): "registered camera result JSON; not a score or feature",
        ("_main_cli", "<expr>.read_text"): "pad_units.json, the PAD-UFES-20 unit summary written by the stage; not a score or feature",
    },
    "power_report.py": {
        ("main", "<expr>.read_text"): "count and rate JSON written by earlier stages; not a score or feature",
    },
}


def _is_reader(last: str) -> bool:
    return bool(LOADER_NAME.match(last)) or last in EXTRA_READERS


# Review round 3, ruling 1: an allowlist of imports. Anything not listed fails (including duckdb, polars, subprocess,
# importlib, relative imports, and triage modules or names not listed here).
ALLOWED_IMPORT_ROOTS = (
    "__future__", "argparse", "json", "math", "pathlib", "os", "sys", "io", "re", "hashlib", "platform", "csv", "glob",
    "dataclasses", "typing", "datetime", "collections", "functools", "itertools",
    "numpy", "pandas", "scipy", "triage.guarantee", "triage.stats", "triage.config", "triage.study",
)
# Named functions of other triage packages, each with its reason.
NAMED_IMPORTS: dict[str, dict[str, str]] = {
    "triage.scoring.heads": {
        "one_per_group": "one image per duplicate group; no read", "join_features": "joins rows to features; no read",
        "fit_heads": "fits heads on rows it is given; no read", "Heads": "the fitted-head class; no read",
        "MAX_ITER": "constant", "SEEDS": "constant", "CV_FOLDS": "constant", "TRAIN_SPLIT": "constant",
        "FEATURE_META": "constant",
    },
    "triage.data.splits": {
        "load_labelled": "labels of every dataset, read for COUNTS only (plan Task 15); not a score",
        "_load_isic_api": "ISIC API label pages; not a score or feature",
    },
    "triage.data.labels": {"harmonise": "maps raw labels to the registered label map; no score"},
}
NAMED_MODULE_OBJECTS = {"triage.scoring.heads": "imported as a module object; its functions are named above"}
# Per-module exemptions, by full dotted name, each with its reason.
EXEMPT_IMPORTS: dict[str, set[str]] = {
    "lock.py": {"subprocess", "importlib", "importlib.metadata", "importlib.util", "ast", "pyarrow", "pyarrow.parquet"},
    "hash_registry.py": {"subprocess", "sklearn.linear_model"},
    "direction_run.py": {"sklearn.model_selection"},
    "direction_units.py": {"zipfile"},
}
DYNAMIC_NAMES = {"getattr", "__import__", "eval", "exec", "compile"}


def _import_allowed(module: str, name: str | None, extra) -> bool:
    full = module if name is None else f"{module}.{name}"
    if any(full == root or full.startswith(root + ".") for root in ALLOWED_IMPORT_ROOTS):
        return True
    if name is not None and name in NAMED_IMPORTS.get(module, {}):
        return True
    if full in NAMED_MODULE_OBJECTS:
        return True
    return full in extra or module in extra


class _Scanner(ast.NodeVisitor):
    def __init__(self, extra=()) -> None:
        self.stack = ["<module>"]
        self.alias: dict[str, str] = {}
        self.found: set[tuple[str, str]] = set()
        self.extra = set(extra)

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Import(self, node):
        for a in node.names:
            self.alias[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
            if not _import_allowed(a.name, None, self.extra):
                self.found.add((self.stack[-1], f"import {a.name}"))
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        if node.level:
            self.found.add((self.stack[-1], "relative import"))
        module = node.module or ""
        for a in node.names:
            self.alias[a.asname or a.name] = f"{module}.{a.name}" if module else a.name
            if node.level == 0 and module and not _import_allowed(module, a.name, self.extra):
                self.found.add((self.stack[-1], f"import {module}.{a.name}"))
        self.generic_visit(node)

    def _resolve(self, node) -> str | None:
        """The dotted name of a Name or Attribute chain, with the import alias applied. None for a plain local name."""
        parts = []
        cur = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            if not parts and cur.id not in self.alias:
                return None
            return ".".join([self.alias.get(cur.id, cur.id), *reversed(parts)])
        if parts:
            return f"<expr>.{parts[0]}"
        return None

    def _flag(self, full: str | None) -> None:
        if not full:
            return
        last = full.rsplit(".", 1)[-1]
        module = full.rsplit(".", 1)[0] if "." in full else ""
        if last in APPROVED:
            return
        in_reader_prefix = any(full.startswith(p + ".") for p in READER_PREFIXES)  # a module object is not a read
        if _is_reader(last) or in_reader_prefix or (module in READER_MODULES and last in READER_ATTRS):
            self.found.add((self.stack[-1], full))

    def visit_Attribute(self, node):
        self._flag(self._resolve(node))
        self.generic_visit(node)

    def visit_Name(self, node):
        if node.id in self.alias:
            self._flag(self._resolve(node))
        elif node.id in EXTRA_READERS:
            self._flag(node.id)

    def visit_Call(self, node):
        func = node.func
        name = func.id if isinstance(func, ast.Name) else (func.attr if isinstance(func, ast.Attribute) else "")
        if (isinstance(func, ast.Name) and name in DYNAMIC_NAMES) or name == "import_module":
            self.found.add((self.stack[-1], f"dynamic {name}"))
        self.generic_visit(node)


def find_reads(source: str, extra=()) -> set[tuple[str, str]]:
    """(enclosing function, what) for every read, disallowed import, relative import and dynamic call in `source`.
    `extra` is the set of per-module import exemptions (EXEMPT_IMPORTS)."""
    scanner = _Scanner(extra)
    scanner.visit(ast.parse(source))
    return scanner.found


def study_modules(root: Path = STUDY) -> list[Path]:
    """Every module under `root`, subpackages included (not __init__.py, not __pycache__)."""
    return sorted(p for p in root.rglob("*.py") if p.name != "__init__.py" and "__pycache__" not in p.parts)


def violations_of(path: Path, root: Path = STUDY) -> set[tuple[str, str, str]]:
    key = path.relative_to(root).as_posix()
    allowed = ALLOWED_FUNCTIONS.get(key, set())
    extra = EXEMPT_IMPORTS.get(key, set())
    return {(key, func, call) for func, call in find_reads(path.read_text(encoding="utf-8"), extra)
            if func not in allowed}


def expected_of(key: str) -> set[tuple[str, str, str]]:
    permanent = {(key, f, c) for (f, c) in NON_SCORE_READS.get(key, {})}
    return set(PENDING_EDITS.get(key, set())) | permanent


def module_diff(module: Path, root: Path = STUDY) -> tuple[set, set]:
    """(new reads that are not expected, expected reads that are no longer found) for one module."""
    key = module.relative_to(root).as_posix()
    found = violations_of(module, root)
    expected = expected_of(key)
    return found - expected, expected - found


def _assert_clean(new: set, stale: set, name: str) -> None:
    assert not new, f"new read outside the approved routes in {name}: {sorted(new)}"
    assert not stale, f"stale entry (the edit has landed, or the read is gone; delete it): {sorted(stale)}"


# ---------- the scanner itself ----------

@pytest.mark.parametrize("source,expected", [
    ("import pandas as pd\ndef f(p):\n    return pd.read_parquet(p)\n", {("f", "pandas.read_parquet")}),
    ("from pandas import read_csv as rc\ndef f(p):\n    return rc(p)\n", {("f", "pandas.read_csv")}),
    ("def f(p):\n    return open(p).read()\n", {("f", "open"), ("f", "<expr>.read")}),
    ("from pathlib import Path\ndef f(p):\n    return Path(p).read_text()\n", {("f", "<expr>.read_text")}),
    ("import numpy as np\ndef f(p):\n    return np.load(p)\n", {("f", "numpy.load")}),
    ("import json\ndef f(p):\n    return json.load(p)\n", {("f", "json.load")}),
    ("from triage.scoring import heads as h\ndef f(p):\n    return h.run(p)\n",
     {("f", "triage.scoring.heads.run")}),
    ("from triage.data.splits import _load_isic_api\ndef f(p):\n    return _load_isic_api(p)\n",
     {("f", "triage.data.splits._load_isic_api")}),
    ("import pyarrow.parquet as pq\ndef f(p):\n    return pq.read_table(p)\n", {("f", "pyarrow.parquet.read_table")}),
    # references, not only calls
    ("import pandas as pd\ndef f(paths):\n    return list(map(pd.read_parquet, paths))\n",
     {("f", "pandas.read_parquet")}),
    ("import pandas as pd\ndef f(p):\n    r = pd.read_parquet\n    return r(p)\n", {("f", "pandas.read_parquet")}),
    ("from pandas import read_parquet\ndef f(ps):\n    return [read_parquet(p) for p in ps]\n",
     {("f", "pandas.read_parquet")}),
    # pyarrow dataset API and ParquetDataset
    ("import pyarrow.dataset as ds\ndef f(p):\n    return ds.dataset(p)\n", {("f", "pyarrow.dataset.dataset")}),
    ("from pyarrow.parquet import ParquetDataset\ndef f(p):\n    return ParquetDataset(p)\n",
     {("f", "pyarrow.parquet.ParquetDataset")}),
])
def test_scanner_flags_every_reader_form(source, expected):
    # reads only: the import and dynamic-call flags have their own tests below
    reads = {f for f in find_reads(source) if not f[1].startswith(("import ", "relative", "dynamic "))}
    assert reads == expected


@pytest.mark.parametrize("source", [
    "import json\ndef f(s):\n    return json.loads(s)\n",
    "from triage.study.lock import load_registered\ndef f():\n    return load_registered('x', 'y', repo_root=1)\n",
    "from triage.study.lock import read_isic2019_only\ndef f(p):\n    return read_isic2019_only(p)\n",
    "from triage.study.lock import read_isic2019_only\ndef f(p):\n    return list(map(read_isic2019_only, [p]))\n",
    "from triage.scoring.heads import one_per_group\ndef f(d):\n    return one_per_group(d)\n",
    "def f(x):\n    return x.reload()\n",
    "def f():\n    load = 3\n    read = 4\n    return load + read\n",
])
def test_scanner_does_not_flag_approved_or_non_reading_names(source):
    assert find_reads(source) == set()


def test_scanner_reports_the_enclosing_function_not_the_module():
    source = "import pandas as pd\nVALUE = pd.read_csv('a')\ndef g(p):\n    return pd.read_csv(p)\n"
    assert find_reads(source) == {("<module>", "pandas.read_csv"), ("g", "pandas.read_csv")}


def test_lock_does_not_import_the_unregistered_hash_registry():
    source = (STUDY / "lock.py").read_text(encoding="utf-8")
    assert "hash_registry" not in source


def test_approved_names_are_the_only_exceptions_outside_allowed_functions():
    assert APPROVED == {"load_registered", "read_isic2019_only"}


def test_study_modules_include_subpackages(tmp_path):
    (tmp_path / "top.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "deep.py").write_text("Y = 2\n", encoding="utf-8")
    (tmp_path / "sub" / "__init__.py").write_text("", encoding="utf-8")
    names = [p.relative_to(tmp_path).as_posix() for p in study_modules(tmp_path)]
    assert names == ["sub/deep.py", "top.py"]


def test_a_read_in_a_subpackage_is_found(tmp_path):
    (tmp_path / "sub").mkdir()
    module = tmp_path / "sub" / "fresh.py"
    module.write_text("import pandas as pd\n\ndef f(p):\n    return pd.read_csv(p)\n", encoding="utf-8")
    new, _ = module_diff(module, tmp_path)
    assert new == {("sub/fresh.py", "f", "pandas.read_csv")}


def test_every_permanent_non_score_read_has_a_reason():
    for module, reads in NON_SCORE_READS.items():
        for key, reason in reads.items():
            assert reason.strip(), (module, key)


# ---------- every module under src/triage/study ----------

MODULES = study_modules()


@pytest.mark.parametrize("module", MODULES, ids=lambda p: p.relative_to(STUDY).as_posix())
def test_study_module_reads_only_through_the_approved_routes(module):
    new, stale = module_diff(module)
    _assert_clean(new, stale, module.relative_to(STUDY).as_posix())


def test_a_new_read_in_a_module_fails_the_check(tmp_path):
    module = tmp_path / "fresh_module.py"
    module.write_text("import pandas as pd\n\ndef f(p):\n    return pd.read_csv(p)\n", encoding="utf-8")
    new, stale = module_diff(module, tmp_path)
    assert new == {("fresh_module.py", "f", "pandas.read_csv")}
    with pytest.raises(AssertionError, match="new read"):
        _assert_clean(new, stale, module.name)


def test_a_stale_entry_that_no_longer_matches_fails_the_check(tmp_path):
    module = tmp_path / "power_report.py"
    module.write_text("def main():\n    return 1\n", encoding="utf-8")
    new, stale = module_diff(module, tmp_path)
    assert stale == expected_of("power_report.py")
    with pytest.raises(AssertionError, match="stale entry"):
        _assert_clean(new, stale, module.name)


def test_every_pending_or_permanent_entry_names_an_existing_module():
    names = {p.relative_to(STUDY).as_posix() for p in MODULES}
    assert set(PENDING_EDITS) <= names
    assert set(NON_SCORE_READS) <= names
    assert set(ALLOWED_FUNCTIONS) <= names


# ---------- review round 3, ruling 1: an allowlist of imports; dynamic calls and relative imports flagged ----------

@pytest.mark.parametrize("source", [
    "import duckdb\nr = duckdb.sql('select 1')\n",
    "import subprocess\nsubprocess.run(['cat', 'x'])\n",
    "import importlib\nm = importlib.import_module('pandas')\n",
    "import pandas as pd\ndf = getattr(pd, 'read_parquet')\n",
    "x = __import__('os')\n",
    "from triage.scoring.classic import predict as go\n",
    "from triage.scoring.features import scores_frame\n",
    "from triage.data.splits import something_unlisted\n",
    "from . import sibling\n",
    "import polars as pl\n",
])
def test_scanner_flags_disallowed_imports_and_dynamic_calls(source):
    assert find_reads(source) != set()


@pytest.mark.parametrize("source", [
    "from triage.data.splits import load_labelled\n",
    "from triage.scoring.heads import fit_heads\n",
    "import numpy as np\nimport pandas as pd\nfrom scipy.stats import binom\n",
    "from triage.guarantee.threshold import fit_threshold\n",
    "from triage.study import power as pw\n",
    "from __future__ import annotations\nimport json\nfrom pathlib import Path\n",
])
def test_scanner_allows_the_listed_imports(source):
    assert find_reads(source) == set()
