"""Do the tests notice when the package is wrong? Every fault of the table has to be caught."""

from __future__ import annotations

import json

import pytest

from tools.planted_faults import DATA, ROOT, Fault, first_failed_test, read_table

FAULTS = read_table()
SOURCE = ROOT / "src" / "signal_engine"


def name_of(fault: Fault) -> str:
    return f"{fault.module}, {fault.what}"


def test_every_module_has_a_fault() -> None:
    modules = {path for path in SOURCE.rglob("*.py") if path.name != "__init__.py"}
    assert {SOURCE / fault.module for fault in FAULTS} == modules


@pytest.mark.parametrize("fault", FAULTS, ids=name_of)
def test_the_fault_still_fits_the_code(fault: Fault) -> None:
    compile(fault.put_into((SOURCE / fault.module).read_text()), fault.module, "exec")


def test_the_published_table_is_about_these_faults_and_these_tests() -> None:
    published = json.loads(DATA.read_text(encoding="utf-8"))
    assert [(row["module"], row["fault"]) for row in published] == [
        (fault.module, fault.what) for fault in FAULTS
    ]
    for row in published:
        file, _, test = row["noticed_by"].partition("::")
        assert f"def {test}(" in (ROOT / file).read_text(encoding="utf-8")


@pytest.mark.planted_faults
def test_without_a_fault_everything_passes() -> None:
    assert first_failed_test(sorted({fault.tests for fault in FAULTS})) is None


@pytest.mark.planted_faults
@pytest.mark.parametrize("fault", FAULTS, ids=name_of)
def test_the_fault_is_noticed(fault: Fault) -> None:
    assert first_failed_test([fault.tests], fault) is not None
