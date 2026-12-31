"""Find the columns that say when a row was.

Problem: another future has other prices, but the same calendar. An index of dates is easy to
leave alone. ``pandas.read_csv`` returns the date as a column, often still as text, and nothing
marks it.

Lesson: the detector used to swap whole rows together with their dates. A developer who saw the
project for the first time tried it on such a table, and it accused three honest functions,
because pandas refuses dates that are out of order. And a table whose newest row comes first,
as many websites give it, passed with an average of the days that come next. So did a table of two
assets, one under the other, when the second one knew what the first one costs tomorrow. Now both
are refused, as an index that goes back always was. And a time of the day stays in its place only
where a day has several rows. With one row for each day it is something that happened, such as the
time of the high, and a position that used it in the morning passed.

Limits: seconds since 1970, a year, a month and a day in three columns, and words that pandas does
not know are not found: turn them into dates before the check. Texts and numbers such as 20310103
count only when all of them can be read as dates and stand in order, because some words and prices
can be read as dates as well.
"""

from __future__ import annotations

import warnings
from collections.abc import Iterator, Sequence
from typing import Any

import pandas as pd
from pandas.api.types import infer_dtype

_DATES = {"datetime64", "datetime", "date", "period"}
_FIRST_YEAR = 1700  # pandas can read "may", "t1" and "1,500" as dates, but as much older ones


def date_columns(table: pd.DataFrame) -> list[Any]:
    """Return the names of the columns that say when a row was: dates, and times of the day.

    A table that holds nothing else has none of these columns, because then the dates are what the
    function works on.
    """
    names = [name for name, column in table.items() if _says_when(column)]
    clocks = [name for name in names if _is_clock(table[name])]
    if clocks and _has_one_row_a_day(table):
        names = [name for name in names if name not in clocks]
    return names if len(names) < table.shape[1] else []


def out_of_order(table: pd.DataFrame) -> list[Any]:
    """Return the names of the columns whose dates go back, when no others are in order.

    In such a table later rows can be the past, and no change of the past shows a look ahead.
    """
    names = []
    for name, column in (("index", table.index.to_series()), *table.items()):
        goes_back = False
        for dates in _as_dates(column):
            if dates.nunique() > 1:
                if dates.is_monotonic_increasing:
                    return []
                goes_back = True
        if goes_back:
            names.append(name)
    return names


def share_a_date(table: pd.DataFrame, dates: Sequence[Any]) -> bool:
    """Tell whether two rows have the same date, and no index of dates tells them apart."""
    if not dates or _says_when(table.index.to_series()):
        return False
    return bool(table.duplicated(subset=list(dates)).any())


def has_a_second_date(table: pd.DataFrame, dates: Sequence[Any]) -> bool:
    """Tell whether a row has another date than its own, such as an expiry or a moment."""
    days = [name for name in dates if not _is_clock(table[name])]
    return len(days) + _says_when(table.index.to_series()) > 1


def _says_when(column: pd.Series) -> bool:
    if _kind(column) in _DATES or _is_clock(column):
        return True
    return any(dates.is_monotonic_increasing for dates in _as_dates(column))


def _kind(column: pd.Series) -> str:
    return infer_dtype(column.astype(object))


def _is_clock(column: pd.Series) -> bool:
    """Tell whether a column holds times of the day. They start again every morning."""
    if _kind(column) not in {"time", "string"}:
        return False
    return bool(column.dropna().astype(str).str.match(r"\d?\d:\d\d").all())


def _has_one_row_a_day(table: pd.DataFrame) -> bool:
    """Tell whether no two rows share a day. A date as text begins with its day, in ten signs."""
    columns = (table.index.to_series(), *(column for _, column in table.items()))
    return any(
        len(dates) == len(table) and dates.astype(str).str[:10].is_unique
        for column in columns
        for dates in _as_dates(column)
    )


def _as_dates(column: pd.Series) -> Iterator[pd.Series]:
    """Yield each way to read a column as dates. For texts there may be two, or none.

    "01.02.2031" is a day in January or in February. Prices can be read as dates too, but then
    different prices are the same day: pandas takes "2000.25" and "2000.50" for the first day of
    the year 2000.
    """
    kind = _kind(column)
    if kind in _DATES:
        yield column.dropna()
    elif kind in {"integer", "floating"}:
        yield from _from_numbers(column.dropna().astype(float))
    elif kind == "string" and not _is_clock(column):
        texts = column.dropna().astype(str)
        for day_first in (False, True):
            dates = _from_texts(texts, day_first)
            if (
                dates.notna().all()
                and dates.nunique() == texts.nunique()
                and dates.min().year >= _FIRST_YEAR
            ):
                yield dates


def _from_texts(texts: pd.Series, day_first: bool) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # pandas will stop reading some texts, and says so
        return pd.to_datetime(texts, format="mixed", dayfirst=day_first, errors="coerce", utc=True)


def _from_numbers(numbers: pd.Series) -> Iterator[pd.Series]:
    """Read 20310103 as the third of January. A volume is not a day in every row."""
    if numbers.min() >= _FIRST_YEAR * 10_000:  # an empty column has no lowest number
        days = pd.to_datetime(numbers.astype(str), format="%Y%m%d.0", errors="coerce")
        if days.notna().all():
            yield days
