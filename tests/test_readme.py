"""Does the README still tell the truth?

Its code samples are run, the output below a block is compared with what the block prints today,
the picture is drawn again, and the links of every page have to lead to a file.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import tomllib
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from signal_engine.causality import assert_causal, find_leaks

ROOT = Path(__file__).parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
PAGES = [*sorted(ROOT.glob("*.md")), *sorted((ROOT / "docs").rglob("*.md"))]
PICTURES = ("hero-light.svg", "hero-dark.svg", "social.svg")
BLOCK = re.compile(r"^```(\w+)\n(.*?)^```$", re.DOTALL | re.MULTILINE)
LINK = re.compile(r"""\]\(([^)\s]+)\)|(?:src|srcset)="([^"]+)\"""")
PRINTED = re.compile(r"^\s*print\(.*\)  # (.+)$", re.MULTILINE)


def blocks(language: str) -> list[str]:
    """Return the text of every fenced block of the README that is marked with this language."""
    return [text for marked, text in BLOCK.findall(README) if marked == language]


def quoted_outputs(language: str) -> dict[str, str]:
    """Return the output that stands below a block of this language, for each block that has one."""
    return {
        block: output
        for (marked, block), (below, output) in pairwise(BLOCK.findall(README))
        if (marked, below) == (language, "text")
    }


def run(script: Path, *arguments: str) -> str:
    """Run a script of this repository and return what it printed."""
    finished = subprocess.run(
        [sys.executable, script, *arguments],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert finished.returncode == 0, finished.stderr
    return finished.stdout


@pytest.mark.parametrize("sample", blocks("python"), ids=lambda sample: sample.splitlines()[-1])
def test_a_code_sample_runs_as_it_stands_and_prints_what_its_comments_say(
    sample: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Also for a reader who runs it a second time in the same folder."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    for _ in range(2):
        exec(compile(sample, "README.md", "exec"), {"__name__": "readme"})  # noqa: S102 - our own text
        printed = capsys.readouterr().out
        assert [said for said in PRINTED.findall(sample) if said not in printed] == []
        assert quoted_outputs("python").get(sample, printed) == printed


def names_of_the_first_sample(line: str | None = None) -> dict[str, Any]:
    """Run the first sample, with this line in place of the one in its function if there is one."""
    sample = blocks("python")[0]
    if line is not None:
        sample, changed = re.subn(r"return .+", line, sample)
        assert changed == 1
    names: dict[str, Any] = {}
    exec(compile(sample, "README.md", "exec"), names)  # noqa: S102 - our own text
    return names


def test_the_first_sample_shows_a_leak() -> None:
    assert "The function looks ahead" in quoted_outputs("python")[blocks("python")[0]]
    names = names_of_the_first_sample()
    assert "`assert_causal(my_positions, prices, lag=1)`" in README
    with pytest.raises(AssertionError, match="The function looks ahead"):
        assert_causal(names["my_positions"], names["prices"], lag=1)


def test_the_line_that_repairs_the_first_sample_is_on_the_page() -> None:
    """A reader types it as it stands there. The brackets are easy to forget."""
    ((line, inside),) = re.findall(r"`(return \((.+)\)\.shift\(1\))`", README)
    for typed, ok in ((line, True), (f"return {inside}.shift(1)", False)):
        names = names_of_the_first_sample(typed)
        assert find_leaks(names["my_positions"], names["prices"], lag=1).ok is ok


def test_the_quoted_output_is_what_the_example_prints_today() -> None:
    ((commands, quoted),) = quoted_outputs("sh").items()
    assert commands.endswith("\npython examples/planted_leak.py\n")
    assert run(ROOT / "examples" / "planted_leak.py") == quoted


def test_the_pictures_are_what_the_script_draws_today(tmp_path: Path) -> None:
    run(ROOT / "docs" / "assets" / "src" / "draw.py", "--out", str(tmp_path))
    for name in PICTURES:
        drawn = (tmp_path / name).read_text(encoding="utf-8")
        assert drawn == (ROOT / "docs" / "assets" / name).read_text(encoding="utf-8"), name


def test_the_words_for_the_first_picture_are_the_ones_inside_it() -> None:
    picture = (ROOT / "docs" / "assets" / "hero-light.svg").read_text(encoding="utf-8")
    words = re.search(r"<title[^>]*>(.+)</title>", picture)
    assert words is not None
    assert f'alt="{words[1]}"' in README


def test_the_versions_of_python_are_the_ones_of_the_package() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    versions = sorted(
        entry.rpartition(" ")[2]
        for entry in project["classifiers"]
        if re.fullmatch(r"Programming Language :: Python :: 3\.\d+", entry)
    )
    assert f"Python {versions[0]} to {versions[-1]}" in README
    assert project["requires-python"] == f">={versions[0]}"


@pytest.mark.parametrize("page", PAGES, ids=lambda page: str(page.relative_to(ROOT)))
def test_what_is_pasted_into_a_shell_has_no_comments(page: Path) -> None:
    """The shell of a Mac takes the "#" of a pasted comment for a command."""
    for marked, text in BLOCK.findall(page.read_text(encoding="utf-8")):
        assert marked != "sh" or "#" not in text


@pytest.mark.parametrize("page", PAGES, ids=lambda page: str(page.relative_to(ROOT)))
def test_every_link_leads_to_a_file(page: Path) -> None:
    targets = [first or second for first, second in LINK.findall(page.read_text(encoding="utf-8"))]
    inside = [target for target in targets if not target.startswith(("https://", "#"))]
    assert inside or page.name != "README.md"
    missing = [target for target in inside if not (page.parent / target.partition("#")[0]).exists()]
    assert not missing
