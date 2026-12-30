"""Are two results compared by date, and does an empty value count?"""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
import pandas as pd
import pytest

from signal_engine.causality import LookAheadError, assert_causal, find_leaks
from signal_engine.causality.compare import Difference, first_difference
from tests.causality.textbook import made_up_bars, moving_average


def difference(before: Any, after: Any) -> Difference | None:
    return first_difference(pd.DataFrame(before), pd.DataFrame(after), rtol=1e-9, atol=1e-12)


def test_equal_results_have_no_difference() -> None:
    table = {"a": [1.0, np.nan, np.inf], "b": ["x", None, "y"], "c": [True, False, True]}
    assert difference(table, table) is None


def test_an_empty_value_equals_only_an_empty_value() -> None:
    found = difference({"a": [1.0, np.nan]}, {"a": [1.0, 2.0]})
    assert found is not None
    assert (found.label, found.column) == (1, "a")
    assert np.isnan(found.before)
    assert found.after == 2.0


def test_the_earliest_row_is_named_first() -> None:
    found = difference({"a": [1, 2, 3], "b": [1, 2, 3]}, {"a": [1, 2, 0], "b": [1, 0, 3]})
    assert found is not None
    assert (found.label, found.column, found.before, found.after) == (1, "b", 2, 0)


def test_text_and_missing_columns_are_compared_as_well() -> None:
    assert difference({"a": ["x", "y"]}, {"a": ["x", "z"]}) is not None
    assert difference({"a": ["x", None]}, {"a": ["x", "z"]}) is not None
    assert difference({"a": [1.0, 2.0]}, {"a": [1.0, "z"]}) is not None
    assert difference({"a": [1.0]}, {"a": [1.0], "b": [2.0]}) is not None


def test_noise_in_the_last_digits_is_not_a_difference() -> None:
    assert difference({"a": [100.0]}, {"a": [100.0 + 1e-9]}) is None
    assert difference({"a": [100.0]}, {"a": [100.0 + 1e-6]}) is not None


def test_an_indicator_may_drop_its_empty_first_rows() -> None:
    assert_causal(lambda bars: moving_average(bars).dropna(), made_up_bars())


def test_weeks_named_after_their_first_day_know_the_rest_of_the_week() -> None:
    """A known trap: the label is Monday, the value is from Friday."""
    close = made_up_bars()["close"]

    def weekly(prices: pd.Series, label: Literal["left", "right"]) -> pd.Series:
        return prices.resample("W-SUN", label=label, closed="right").last()

    assert_causal(lambda prices: weekly(prices, "right"), close)
    with pytest.raises(LookAheadError):
        assert_causal(lambda prices: weekly(prices, "left"), close)


def test_several_columns_are_all_watched() -> None:
    def second_column_leaks(bars: pd.DataFrame) -> pd.DataFrame:
        return pd.DataFrame({"honest": bars["close"], "leaky": bars["close"].shift(-1)})

    report = find_leaks(second_column_leaks, made_up_bars())
    assert {leak.column for leak in report.leaks} == {"leaky"}


@pytest.mark.parametrize(
    ("function", "error", "message"),
    [
        (lambda bars: bars["close"].to_numpy()[1:], ValueError, "159 rows for 160 rows of data"),
        (lambda bars: (bars["close"], bars["low"]), TypeError, "returned tuple"),
        (lambda bars: bars["close"].iloc[::-1], ValueError, "must be sorted"),
        (lambda bars: bars["close"].reset_index(drop=True), TypeError, "same kind of row labels"),
    ],
    ids=["array too short", "tuple", "reversed", "dates thrown away"],
)
def test_results_that_cannot_be_matched_are_refused(
    function: Any, error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=message):
        find_leaks(function, made_up_bars(160))
