"""Do the packages stay apart, and does nothing reach out of the machine?

Research may never touch an order, and an order may never wait for research. Nothing in the
library opens a connection: data and orders go through functions that the caller hands over.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

import signal_engine

SOURCE = Path(signal_engine.__file__).parent
MODULES = sorted(path.relative_to(SOURCE) for path in SOURCE.rglob("*.py"))
REACHES_OUT = {
    "aiohttp",
    "asyncio",
    "ftplib",
    "http",
    "httpx",
    "imaplib",
    "importlib",  # it can load any of the others by name
    "multiprocessing",
    "poplib",
    "requests",
    "smtplib",
    "socket",
    "socketserver",
    "ssl",
    "subprocess",
    "urllib.request",
    "urllib3",
    "websockets",
    "xmlrpc",
}
MAY_USE = {
    "_durable.py": set[str](),
    "causality": {"numpy", "pandas"},
    "market": set[str](),
    "orders": {"signal_engine._durable"},
    "research": {"numba", "numpy", "pandas"},
    "safety": {"signal_engine._durable"},
}


def imports(source: str) -> Iterator[str]:
    """Return the full name of everything that is imported, also inside of functions."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            yield from (name.name for name in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "write the full name of the module"
            yield from (f"{node.module}.{name.name}" for name in node.names)


def belongs_to(name: str, modules: set[str]) -> bool:
    return any(name == module or name.startswith(f"{module}.") for module in modules)


@pytest.mark.parametrize("module", MODULES, ids=str)
def test_nothing_reaches_out_of_the_machine(module: Path) -> None:
    found = {
        name for name in imports((SOURCE / module).read_text()) if belongs_to(name, REACHES_OUT)
    }
    assert not found


@pytest.mark.parametrize(
    "module", [path for path in MODULES if path.name != "__init__.py"], ids=str
)
def test_a_module_uses_only_its_own_package_and_what_is_listed_for_it(module: Path) -> None:
    package = module.parts[0]
    allowed = MAY_USE[package] | {f"signal_engine.{package}"} | set(sys.stdlib_module_names)
    names = imports((SOURCE / module).read_text())
    assert not {name for name in names if not belongs_to(name, allowed)}


@pytest.mark.parametrize(("one", "other"), [("research", "orders"), ("orders", "research")])
def test_research_and_orders_do_not_know_each_other(one: str, other: str) -> None:
    sources = [path.read_text() for path in (SOURCE / one).glob("*.py")]
    assert sources
    for source in sources:
        assert not [
            name for name in imports(source) if belongs_to(name, {f"signal_engine.{other}"})
        ]


@pytest.mark.parametrize(
    "source",
    [
        "import socket",
        "import http.client",
        "from urllib import request",
        "from urllib.request import urlopen",
        "def later():\n    import requests",
    ],
)
def test_every_way_to_import_is_seen(source: str) -> None:
    assert [name for name in imports(source) if belongs_to(name, REACHES_OUT)]


def test_a_part_of_a_name_is_not_the_name() -> None:
    assert not belongs_to("urllib.parse.quote", REACHES_OUT)
    assert not belongs_to("httpish", REACHES_OUT)
