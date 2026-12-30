"""Find the first value that differs between two results of the same function.

Problem: a look-ahead test runs a function again and again and asks whether an old value moved.
Rows have to be matched by their label and not by their position, because an indicator may drop
the rows for which it has no value yet. And a leak often shows as a number where the shortened
data gives none. A comparison that skips empty values would miss it, so here an empty value
equals only an empty one.

Limits: a small tolerance is needed, because adding the same numbers in another order changes
the last digits. A leak that is smaller than the tolerance stays unseen.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.api.types import is_numeric_dtype


@dataclass(frozen=True)
class Difference:
    """The first value that is not the same in both results."""

    label: Any
    column: str
    before: Any
    after: Any


def as_frame(result: object, index: pd.Index) -> pd.DataFrame:
    """Return the result of a function as a table with sorted, unique labels."""
    if isinstance(result, pd.DataFrame):
        frame = result
    elif isinstance(result, pd.Series):
        frame = result.to_frame("value" if result.name is None else result.name)
    elif isinstance(result, np.ndarray) and result.ndim in (1, 2):
        if len(result) != len(index):
            text = (
                f"the function returned {len(result)} rows for {len(index)} rows of data; an array "
                "has no labels, so it needs exactly one row for each row of the data"
            )
            if len(result) > len(index):  # as numpy.convolve does when its window is longer
                text += f"; if only short data does it, pass min_rows={len(result)} and longer data"
            raise ValueError(text)
        frame = pd.DataFrame(result, index=index)
    else:
        raise TypeError(
            f"the function returned {type(result).__name__}; it must return a pandas Series, "
            "a DataFrame or an array (put several results into the columns of one DataFrame)"
        )
    if not (frame.index.is_unique and frame.index.is_monotonic_increasing):
        raise ValueError("the rows of the result must be sorted and must have unique labels")
    return frame


def rows_up_to(frame: pd.DataFrame, label: Any) -> pd.DataFrame:
    """Return the rows of a result up to and including a label of the data."""
    try:
        count = frame.index.searchsorted(label, side="right")
    except TypeError as error:
        raise TypeError(
            "the result must carry the same kind of row labels as the data; when the function "
            "calls set_index or reset_index, do that before the check, or return the plain values "
            "with to_numpy()"
        ) from error
    return frame.iloc[:count]


def first_difference(
    before: pd.DataFrame, after: pd.DataFrame, *, rtol: float, atol: float
) -> Difference | None:
    """Return the earliest value that differs, or None. A missing row counts as an empty row."""
    if before.equals(after):  # usually so, and faster than looking at each value
        return None
    before, after = before.align(after)
    differs = np.zeros(before.shape, dtype=bool)
    for position in range(before.shape[1]):
        differs[:, position] = _differs(
            before.iloc[:, position], after.iloc[:, position], rtol=rtol, atol=atol
        )
    places = np.flatnonzero(differs)
    if places.size == 0:
        return None
    row, position = divmod(int(places[0]), before.shape[1])
    return Difference(
        label=before.index[row],
        column=str(before.columns[position]),
        before=before.iat[row, position],
        after=after.iat[row, position],
    )


def _differs(
    before: pd.Series, after: pd.Series, *, rtol: float, atol: float
) -> npt.NDArray[np.bool_]:
    if is_numeric_dtype(before) and is_numeric_dtype(after):
        close: npt.NDArray[np.bool_] = np.isclose(
            before.to_numpy(dtype=float, na_value=np.nan),
            after.to_numpy(dtype=float, na_value=np.nan),
            rtol=rtol,
            atol=atol,
            equal_nan=True,
        )
        return ~close
    unequal = before.astype(object) != after.astype(object)
    both_empty = before.isna() & after.isna()
    return np.asarray(unequal & ~both_empty, dtype=bool)
