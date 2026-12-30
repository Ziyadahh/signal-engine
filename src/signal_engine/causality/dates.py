"""Find the columns that say when a row was.

Problem: another future has other prices, but the same calendar. An index of dates is easy to
leave alone. ``pandas.read_csv`` returns the date as a column, often still as text, and nothing
marks it.

Lesson: the detector used to swap whole rows together with their dates. A developer who saw the
project for the first time tried it on such a table, and it accused three honest functions,
because pandas refuses dates that are out of order.

Limits: a date that is written as a number (20310103, or the seconds since 1970) or in words that
pandas does not know is not found: turn it into a date before the check. Texts count only when
all of them can be read as dates and stand in order, because some words and prices can be read as
dates as well.
"""

from __future__ import annotations

import warnings
from typing import Any

import pandas as pd
from pandas.api.types import infer_dtype

_DATES = {"datetime64", "datetime", "date", "period"}
_FIRST_YEAR = 1700  # pandas can read "may", "t1" and "1,500" as dates, but as much older ones


def date_columns(table: pd.DataFrame) -> list[Any]:
    """Return the names of the columns that hold dates or times of the day.

    A table that holds nothing else has none of these columns, because then the dates are what the
    function works on.
    """
    names = [name for name, column in table.items() if _says_when(column)]
    return names if len(names) < table.shape[1] else []


def _says_when(column: pd.Series) -> bool:
    kind = infer_dtype(column.astype(object))
    if kind != "string":
        return kind in _DATES or kind == "time"
    return _is_clock(column) or any(dates.is_monotonic_increasing for dates in _as_dates(column))


def _is_clock(texts: pd.Series) -> bool:
    """Tell whether texts are times of the day. They start again every morning."""
    return bool(texts.dropna().astype(str).str.match(r"\d?\d:\d\d").all())


def _as_dates(texts: pd.Series) -> list[pd.Series]:
    """Return each way to read texts as dates: "01.02.2031" is a day in January or in February.

    Prices can be read as dates too, but then different prices are the same day: pandas takes
    "2000.25" and "2000.50" for the first day of the year 2000.
    """
    texts = texts.dropna().astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # pandas will stop reading some texts, and says so
        readings = [
            pd.to_datetime(texts, format="mixed", dayfirst=day_first, errors="coerce", utc=True)
            for day_first in (False, True)
        ]
    return [
        dates
        for dates in readings
        if dates.notna().all()
        and dates.nunique() == texts.nunique()
        and dates.min().year >= _FIRST_YEAR
    ]
