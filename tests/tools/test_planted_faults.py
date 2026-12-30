"""Is the page about the planted faults made from the data next to it?"""

from __future__ import annotations

import json

from tools.planted_faults import DATA, PAGE, page_of


def test_the_page_says_what_the_data_says() -> None:
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    assert PAGE.read_text(encoding="utf-8") == page_of(rows)
