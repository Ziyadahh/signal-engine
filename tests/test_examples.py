"""Does every example run by itself, in a short time, and tell the story that it promises?"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
STORIES = {
    "a_trading_day.py": [
        "May 10 ABC be bought?         yes: claimed, sent, and noted as B-1",
        "no: the order '2031-04-07 trend buy ABC' was claimed before",
        "Is this the right account?    no: the broker answers for another account",
        "Do its numbers fit together?  no: the balance moved since the last note",
        "May 10 ABC be bought?         no: trend is stopped",
        "Is the exchange open?         no: Good Friday",
        "The broker has 1 order.",
        "2031-04-10 trend buy ABC      not sent",
    ],
    "planted_leak.py": [
        "1. The shiny result",
        "The function looks ahead",
        "1 row too early",
        "The detector has nothing to say.",
    ],
    "crash_between_claim_and_send.py": [
        "Orders that the broker has: 0. The ledger notes: not sent.",
        "Orders that the broker has: 1. The ledger notes: sent.",
        "Orders that the broker has: 2, for one decision.",
    ],
    "does_timing_matter.py": [
        "1. A strategy that notices each new mood one day late",
        "2. A strategy that changes its mind now and then, for no reason at all",
        "Both made money.",
    ],
    "coin_against_the_house.py": [
        "a fair coin    50%       28.4%",
        "So the simulator may be asked about a strategy.",
    ],
}


def test_every_example_is_tested() -> None:
    assert {path.name for path in (ROOT / "examples").glob("*.py")} == set(STORIES)


@pytest.mark.parametrize("name", STORIES)
def test_the_example_tells_its_story(name: str) -> None:
    finished = subprocess.run(
        [sys.executable, ROOT / "examples" / name],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert finished.returncode == 0, finished.stderr
    assert not finished.stderr
    for phrase in STORIES[name]:
        assert phrase in finished.stdout
