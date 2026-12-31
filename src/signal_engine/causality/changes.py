"""Make other versions of the data: another future, or a day that the data does not have.

Problem: a leak shows only when the right thing changes. A function that asks whether tomorrow's
price is higher needs a later row that goes up, and a back-fill does nothing at all as long as
no price is missing.

Lesson: every change in here was added after a leak had passed the ones before it. Cutting the
later rows off missed a position that uses the close of its own day. Raising and lowering them
missed "high minus low, divided by close", because they keep the shape of a bar. And all of
these missed a back-fill, on data without a gap.

Limits: there are three rare days, and each comes once, near the end of the data, where long
averages have settled. A leak that waits for another kind of day stays unseen. And dates never
change (see ``dates``). So a position that uses the date of its own row passes, and a look at the
date of a later row shows only when the rows are cut off.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from signal_engine.causality.report import Change, RareDay

# What the prices are multiplied by, how many standard deviations other numbers move, and for
# how many rows. None stands for all rows from there on.
_RARE_DAYS: dict[RareDay, tuple[float, float, int | None]] = {
    RareDay.GAP: (math.nan, math.nan, 3),
    RareDay.WRONG_PRICE: (3.0, 30.0, 1),
    RareDay.CRASH: (0.4, -3.0, None),
}


def number_columns(table: pd.DataFrame, dates: Sequence[Any]) -> list[Any]:
    """Return the names of the columns that hold numbers, and not only yes or no, or dates."""
    return [
        name
        for name, kind in table.dtypes.items()
        if is_numeric_dtype(kind) and not is_bool_dtype(kind) and name not in dates
    ]


def other_futures(table: pd.DataFrame, dates: Sequence[Any]) -> dict[Change, pd.DataFrame]:
    """Return three other tables of the same shape, from which the later rows are taken.

    The third one takes whole rows from elsewhere, at random and always in the same way. A fixed
    distance could put every Friday on a Friday. Only the columns named in ``dates`` stay in
    their place.
    """
    elsewhere = np.random.default_rng(0).permutation(len(table))
    swapped = table.take(elsewhere).set_axis(table.index)
    swapped[list(dates)] = table[list(dates)]
    return {
        Change.RAISED: _moved(table, dates, factor=1.25, spreads=1),
        Change.LOWERED: _moved(table, dates, factor=0.8, spreads=-1),
        Change.SWAPPED: swapped,
    }


def with_rare_day(
    table: pd.DataFrame, day: RareDay, row: int, dates: Sequence[Any]
) -> pd.DataFrame:
    """Return the table with a rare day that begins at this row. The dates stay as they are."""
    factor, spreads, rows = _RARE_DAYS[day]
    end = len(table) if rows is None else row + rows
    moved = _moved(table, dates, factor=factor, spreads=spreads)
    return pd.concat([table.iloc[:row], moved.iloc[row:end], table.iloc[end:]])


def _moved(
    table: pd.DataFrame, dates: Sequence[Any], *, factor: float, spreads: float
) -> pd.DataFrame:
    """Return the table with all its numbers raised or lowered.

    A column without negative numbers (prices, volume) is multiplied, so that a high stays above
    its low. Other columns are moved by some standard deviations, because 0 times 3 is still 0.
    """
    moved = table.copy()
    for name in number_columns(table, dates):
        column = table[name]
        if (column.dropna() >= 0).all():
            moved[name] = column * factor
        else:
            spread = float(column.std())
            moved[name] = column + spreads * (spread if spread > 0 else 1.0)
    return moved
