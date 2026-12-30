"""Leaks to plant into your own indicator, to see whether your data would show them.

Problem: a detector that has never failed proves nothing. Whether a leak shows also depends on
the data: on a flat price line a centred average and a trailing one are the same.

Lesson: a planted leak, and not a review of the code, showed that the first detector was blind
for one kind of leak. Since then every check has to catch these five before it is believed.

Limits: five common leaks, not every possible one. They work on functions that return a pandas
Series or DataFrame. An indicator without empty first rows has nothing to fill, so
``back_filled`` leaves it as it was.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

import numpy as np
import pandas as pd

Function = Callable[[Any], Any]


def one_bar_early(function: Function) -> Function:
    """Give each row the value of the next row, as a forgotten or reversed shift does."""

    def leaky(data: Any) -> Any:
        return function(data).shift(-1)

    return leaky


def centred_window(function: Function, width: int = 7) -> Function:
    """Smooth the values with a window that reaches as far forward as back."""

    def leaky(data: Any) -> Any:
        return function(data).rolling(width, center=True, min_periods=1).mean()

    return leaky


def back_filled(function: Function) -> Function:
    """Fill the empty first rows with the first value that comes later."""

    def leaky(data: Any) -> Any:
        return function(data).bfill()

    return leaky


def scaled_by_full_sample(function: Function) -> Function:
    """Scale the values by the mean and the spread of all rows, later ones included."""

    def leaky(data: Any) -> Any:
        values = function(data)
        return (values - values.mean()) / values.std()

    return leaky


def only_on_some_dates(function: Function, every: int = 21) -> Function:
    """Use the next row only once in ``every`` rows, as a leak on month ends does."""

    def leaky(data: Any) -> Any:
        values = function(data)
        honest = pd.Series(np.arange(len(values)) % every != every - 1, index=values.index)
        return values.where(honest, values.shift(-1), axis=0)

    return leaky


PLANTED_LEAKS: Mapping[str, Callable[[Function], Function]] = MappingProxyType(
    {
        "one bar early": one_bar_early,
        "centred window": centred_window,
        "back-filled": back_filled,
        "scaled by the full sample": scaled_by_full_sample,
        "only on some dates": only_on_some_dates,
    }
)
"""The five leaks by name, for a test that runs once for each of them."""
