"""Break the package on purpose, one small fault at a time, and see which test notices it.

A suite that is always green proves little. This is mutation testing with faults that were
picked by hand: the script takes each of them from ``tests/planted_faults/faults.toml``, puts it
into a temporary copy of the project and runs the tests of that module. It prints which test
failed first and writes the table to ``docs/planted_faults.json`` and
``docs/planted_faults.md``. It takes a few minutes.

Run it: python tools/planted_faults.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "tests" / "planted_faults" / "faults.toml"
DATA = ROOT / "docs" / "planted_faults.json"
PAGE = ROOT / "docs" / "planted_faults.md"
_LONGEST_RUN_SECONDS = 300


@dataclass(frozen=True)
class Fault:
    """One fault: where it is, what goes wrong with it, and the change of the source."""

    module: str
    what: str
    old: str
    new: str
    tests: str

    def put_into(self, source: str) -> str:
        """Return the source of the module with the fault in it."""
        if source.count(self.old) != 1:
            raise ValueError(
                f"{self.module} has the old text {source.count(self.old)} times and not once, so "
                f"the table is out of date: {self.what}"
            )
        return source.replace(self.old, self.new)


def read_table() -> list[Fault]:
    """Return all faults of the table."""
    entries = tomllib.loads(TABLE.read_text(encoding="utf-8"))["fault"]
    return [Fault(**{"tests": _tests_of(entry["module"]), **entry}) for entry in entries]


def first_failed_test(tests: Iterable[str], fault: Fault | None = None) -> str | None:
    """Run tests in a fresh copy of the project, and return the first that failed, or None.

    A run that ends in another way (a module that cannot be imported, no test at all) is an
    error. Breaking a module so badly that nothing starts says nothing about the tests.
    """
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder)
        for name in ("src", "tests", "tools"):
            shutil.copytree(
                ROOT / name, project / name, ignore=shutil.ignore_patterns("__pycache__")
            )
        shutil.copy(ROOT / "pyproject.toml", project)
        if fault is not None:
            module = project / "src" / "signal_engine" / fault.module
            module.write_text(fault.put_into(module.read_text(encoding="utf-8")), encoding="utf-8")
        finished = subprocess.run(
            [sys.executable, "-m", "pytest", "-x", "-q", "--tb=no", "--color=no", *tests],
            cwd=project,
            env={**os.environ, "NUMBA_DISABLE_JIT": "1"},
            capture_output=True,
            text=True,
            timeout=_LONGEST_RUN_SECONDS,
            check=False,
        )
    if finished.returncode == 0:
        return None
    failed = re.search(r"^FAILED (\S+?)(?:\[| - |$)", finished.stdout, re.MULTILINE)
    if failed is None:
        raise RuntimeError(f"the tests did not run:\n{finished.stdout}\n{finished.stderr}")
    return failed[1]


def main() -> None:
    """Plant every fault, print what noticed it, and write the two files."""
    faults = read_table()
    broken = first_failed_test(sorted({fault.tests for fault in faults}))
    if broken is not None:
        raise SystemExit(f"without any fault this test fails already: {broken}")
    rows = []
    for fault in faults:
        test = first_failed_test([fault.tests], fault)
        print(f"{fault.module:<28} {fault.what}\n{'':<28} {test or 'NOT NOTICED'}", flush=True)
        rows.append({"module": fault.module, "fault": fault.what, "noticed_by": test})
    missed = sum(row["noticed_by"] is None for row in rows)
    print(f"\n{len(rows)} faults were planted, and {missed} of them were not noticed.")
    if missed:
        raise SystemExit(1)
    DATA.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    PAGE.write_text(page_of(rows), encoding="utf-8")


def page_of(rows: list[dict[str, str | None]]) -> str:
    """Return the page for people: one table for each module, and every name in plain words."""
    modules: dict[str | None, list[str]] = {}
    for row in rows:
        file, _, test = (row["noticed_by"] or "").partition("::")
        words = test.removeprefix("test_").replace("_", " ")
        line = f"| {row['fault']} | [{words}](../{file}) |"
        modules.setdefault(row["module"], []).append(line)
    lines = [
        "# Planted faults",
        "",
        "Would the tests notice if the code were wrong? Each row is a small fault that was put",
        "into a copy of the package on purpose. The tests of that module then ran, and the one on",
        "the right failed first. This is mutation testing with faults picked by hand.",
        "",
        "`python tools/planted_faults.py` plants all faults again and writes this page. The faults",
        "are in [faults.toml](../tests/planted_faults/faults.toml), and `pytest -m planted_faults`",
        "fails when one of them is not noticed. The tests are named in plain words here. In the",
        "file the name begins with `test_` and has underscores.",
    ]
    for module, table in modules.items():
        lines += ["", f"## [{module}](../src/signal_engine/{module})", ""]
        lines += ["| With this fault | this test fails |", "| --- | --- |", *table]
    return "\n".join(lines) + "\n"


def _tests_of(module: str) -> str:
    package, _, file = module.partition("/")
    return f"tests/{package}/test_{file}"


if __name__ == "__main__":
    main()
