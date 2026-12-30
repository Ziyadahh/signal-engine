"""Do the pages still tell the truth?

Every code sample is run, twice in the same folder, and the output below a block is compared with
what the block prints today. The pictures are drawn again. A link inside the repository has to lead
to a file, and to a heading in it if it names one.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from signal_engine import __version__
from signal_engine.causality import assert_causal, find_leaks

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PAGES = {
    str(path.relative_to(ROOT)): path.read_text(encoding="utf-8")
    for path in [*sorted(ROOT.glob("*.md")), *sorted((ROOT / "docs").rglob("*.md"))]
}
README = PAGES["README.md"]
PICTURES = ("hero-light.svg", "hero-dark.svg", "social.svg")
BLOCK = re.compile(r"^```(\w+)\n(.*?)^```$", re.DOTALL | re.MULTILINE)
LINK = re.compile(r"""\]\(([^)\s]+)\)|(?:src|srcset)="([^"]+)\"""")
PRINTED = re.compile(r"^\s*print\(.*\)  # (.+)$", re.MULTILINE)


def headings(text: str) -> list[str]:
    """Return the headings of a page. In a code sample the same sign begins a comment."""
    return re.findall(r"^#+ (.+)$", BLOCK.sub("", text), re.MULTILINE)


@dataclass(frozen=True)
class Block:
    """A fenced block of a page, with the output that stands below it if there is one."""

    page: str
    heading: str
    language: str
    text: str
    output: str | None

    def __str__(self) -> str:
        """Name the place of the block."""
        return f"{self.page}, {self.heading}"


def blocks_of(page: str) -> list[Block]:
    """Return the fenced blocks of a page. One that is marked "text" is an output."""
    text = PAGES[page]
    found = [(match[1], match[2], match.start()) for match in BLOCK.finditer(text)]
    return [
        Block(page, headings(text[:start])[-1], language, code, below if marked == "text" else None)
        for (language, code, start), (marked, below, _) in pairwise([*found, ("", "", 0)])
    ]


BLOCKS = [block for page in PAGES for block in blocks_of(page)]
SAMPLES = [block for block in BLOCKS if block.language == "python"]
FIRST_SAMPLE = next(sample for sample in SAMPLES if sample.page == "README.md")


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


@pytest.mark.parametrize("sample", SAMPLES, ids=str)
def test_a_code_sample_runs_as_it_stands_and_prints_what_the_page_says(
    sample: Block,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Also for a reader who runs it a second time in the same folder."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    for _ in range(2):
        exec(compile(sample.text, sample.page, "exec"), {"__name__": "sample"})  # noqa: S102 - ours
        printed = capsys.readouterr().out
        assert [said for said in PRINTED.findall(sample.text) if said not in printed] == []
        assert sample.output in (None, printed)


def names_of_the_first_sample(line: str | None = None) -> dict[str, Any]:
    """Run the first sample, with this line in place of the one in its function if there is one."""
    sample = FIRST_SAMPLE.text
    if line is not None:
        sample, changed = re.subn(r"return .+", line, sample)
        assert changed == 1
    names: dict[str, Any] = {}
    exec(compile(sample, "README.md", "exec"), names)  # noqa: S102 - our own text
    return names


def test_the_first_sample_shows_a_leak() -> None:
    assert FIRST_SAMPLE.output is not None
    assert "The function looks ahead" in FIRST_SAMPLE.output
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
    (shown,) = [block for block in BLOCKS if block.language == "sh" and block.output is not None]
    assert shown.text.endswith("\npython examples/planted_leak.py\n")
    assert run(ROOT / "examples" / "planted_leak.py") == shown.output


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


def test_the_version_and_its_day_are_the_same_everywhere() -> None:
    _, coming, *released = headings(PAGES["CHANGELOG.md"])
    assert coming == "Unreleased"
    version, _, day = released[0].partition(", ")
    assert version == __version__
    assert PROJECT["tool"]["setuptools"]["dynamic"] == {
        "version": {"attr": "signal_engine.__version__"}
    }
    assert f'"signal-engine @ git+{PROJECT["project"]["urls"]["Source"]}@v{version}"' in README
    iso_day = time.strftime("%Y-%m-%d", time.strptime(day, "%d %B %Y"))
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    assert f"\nversion: {version}\ndate-released: {iso_day}\n" in citation


def test_the_versions_of_python_are_the_same_everywhere() -> None:
    """The ones that GitHub runs the tests with, and no other."""
    checks = (ROOT / ".github" / "workflows" / "checks.yml").read_text(encoding="utf-8")
    (listed,) = re.findall(r"^ +python: \[(.+)\]$", checks, re.MULTILINE)
    versions = re.findall(r'"([^"]+)"', listed)
    project = PROJECT["project"]
    named = [entry.rpartition(" ")[2] for entry in project["classifiers"] if ":: 3." in entry]
    assert named == versions
    assert project["requires-python"] == f">={versions[0]}"
    for page in ("README.md", "CONTRIBUTING.md"):
        assert f"Python {versions[0]} to {versions[-1]}" in PAGES[page], page


def test_the_readme_does_not_promise_too_many_planted_faults() -> None:
    faults = json.loads((ROOT / "docs" / "planted_faults.json").read_text(encoding="utf-8"))
    assert "More than a hundred faults" in README
    assert len(faults) > 100
    assert all(fault["noticed_by"] for fault in faults)


def test_the_readme_stays_short() -> None:
    """A stranger gives it two minutes. The rest has a page of its own in docs."""
    assert len(README.splitlines()) <= 200


@pytest.mark.parametrize("page", PAGES)
def test_no_line_of_code_is_cut_off(page: str) -> None:
    """In a window of 1280 pixels GitHub shows about this many characters of a code block."""
    lines = [line for block in blocks_of(page) for line in block.text.splitlines()]
    assert [line for line in lines if len(line) > 88] == []


@pytest.mark.parametrize("page", PAGES)
def test_what_is_pasted_into_a_shell_has_no_comments(page: str) -> None:
    """The shell of a Mac takes the "#" of a pasted comment for a command."""
    pasted = [block.text for block in blocks_of(page) if block.language == "sh"]
    assert [text for text in pasted if "#" in text] == []


def links_of(page: str) -> list[tuple[str, str]]:
    """Return the file and the heading of each link that stays inside the repository."""
    targets = [first or second for first, second in LINK.findall(PAGES[page])]
    inside = [target.partition("#") for target in targets if not target.startswith("https://")]
    return [
        (os.path.normpath(Path(page).parent / file) if file else page, heading)
        for file, _, heading in inside
    ]


def anchors_of(page: str) -> set[str]:
    """Return the names that GitHub gives to the headings of a page."""
    texts = [re.sub(r"\]\([^)]*\)", "", heading) for heading in headings(PAGES[page])]
    return {re.sub(r"[^\w -]", "", text.lower()).replace(" ", "-") for text in texts}


@pytest.mark.parametrize("page", PAGES)
def test_every_link_leads_to_a_file_and_to_a_heading_in_it(page: str) -> None:
    links = links_of(page)
    assert [file for file, _ in links if not (ROOT / file).exists()] == []
    assert [link for link in links if link[1] and link[1] not in anchors_of(link[0])] == []


def test_every_page_can_be_found_from_the_readme() -> None:
    found, to_read = set[str](), ["README.md"]
    while to_read:
        page = to_read.pop()
        found.add(page)
        to_read += [file for file, _ in links_of(page) if file in PAGES and file not in found]
    assert found == set(PAGES)
