"""Every project module that a registered module imports, directly or through another, is itself registered
(review-15 ruling 2). Read-only: reads source text and the committed hash list; never imports the project under test
beyond lock.import_closure (the same walk the hash builder uses, so the two cannot drift).

A project module is a file under src/triage. Importing a submodule runs its package __init__.py, so those count too.
Imports inside functions count (ast.walk), since they run when the function does.
"""
from __future__ import annotations

import json
from pathlib import Path

from triage.study import lock

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"


def registered_project_files() -> set[Path]:
    doc = json.loads((REPO / lock.HASH_FILE).read_text(encoding="utf-8"))
    return {REPO / e["path"] for e in doc["entries"]
            if e["base"] == "repo" and e["path"].startswith("src/triage/") and e["path"].endswith(".py")}


def test_every_project_module_imported_by_registered_code_is_registered():
    registered = registered_project_files()
    assert registered, "no project module is registered: the hash list is wrong"
    closure = lock.import_closure(SRC, sorted(registered))
    missing = sorted(p.relative_to(REPO).as_posix() for p in closure - registered)
    assert not missing, f"imported by registered code but not registered: {missing}"


def test_the_modules_named_in_ruling_2_are_required_by_the_lock():
    assert "src/triage/config.py" in lock.REQUIRED_CODE
    assert "src/triage/data/splits.py" in lock.REQUIRED_CODE
    assert "env/freeze.txt" in lock.REQUIRED_CODE


def test_a_module_reached_through_a_package_init_is_part_of_the_closure(tmp_path):
    src = tmp_path / "src"
    (src / "triage" / "pkg").mkdir(parents=True)
    (src / "triage" / "__init__.py").write_text("", encoding="utf-8")
    (src / "triage" / "pkg" / "__init__.py").write_text("X = 1\n", encoding="utf-8")
    (src / "triage" / "pkg" / "leaf.py").write_text("Y = 2\n", encoding="utf-8")
    (src / "triage" / "top.py").write_text("from triage.pkg import leaf\n", encoding="utf-8")
    closure = lock.import_closure(src, [src / "triage" / "top.py"])
    assert src / "triage" / "pkg" / "__init__.py" in closure
    assert src / "triage" / "pkg" / "leaf.py" in closure
    assert src / "triage" / "__init__.py" in closure


def test_a_function_level_import_is_part_of_the_closure(tmp_path):
    src = tmp_path / "src"
    (src / "triage").mkdir(parents=True)
    (src / "triage" / "__init__.py").write_text("", encoding="utf-8")
    (src / "triage" / "lazy.py").write_text("Z = 3\n", encoding="utf-8")
    (src / "triage" / "top.py").write_text("def f():\n    import triage.lazy\n    return triage.lazy\n", encoding="utf-8")
    assert src / "triage" / "lazy.py" in lock.import_closure(src, [src / "triage" / "top.py"])


def test_a_stdlib_or_third_party_import_is_not_a_project_module(tmp_path):
    src = tmp_path / "src"
    (src / "triage").mkdir(parents=True)
    (src / "triage" / "__init__.py").write_text("", encoding="utf-8")
    (src / "triage" / "top.py").write_text("import json\nimport numpy\nfrom pathlib import Path\n", encoding="utf-8")
    assert lock.import_closure(src, [src / "triage" / "top.py"]) == {src / "triage" / "top.py", src / "triage" / "__init__.py"}
