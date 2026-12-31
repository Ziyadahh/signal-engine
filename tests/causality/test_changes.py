"""Does the detector find a leak that stays hidden until a price is missing, wrong or far down?

The made-up prices have no such day. So each leak in here passes the first check, and only the
data with a planted day shows it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
import pytest

from signal_engine.causality import LookAheadError, RareDay, assert_causal, find_leaks
from signal_engine.causality.changes import with_rare_day
from tests.causality.textbook import made_up_bars, moving_average

BARS = made_up_bars(120)
PRICES = BARS["close"]


def filled_backwards(prices: pd.Series) -> pd.Series:
    return prices.bfill().rolling(5).mean()


def filled_between(prices: pd.Series) -> pd.Series:
    return prices.interpolate().rolling(5).mean()


def without_wrong_prices(prices: pd.Series) -> pd.Series:
    """Drop a price that jumps and comes back, which only the next day can tell."""
    jumped = (prices / prices.shift(1) - 1).abs() > 0.2
    return prices.mask(jumped & jumped.shift(-1, fill_value=False)).ffill().rolling(5).mean()


def out_before_a_crash(prices: pd.Series) -> pd.Series:
    """Hold, except when the price is going to halve within the next 15 rows."""
    lowest_ahead = prices[::-1].rolling(15, min_periods=1).min()[::-1]
    return (lowest_ahead > prices / 2).astype(int) * prices


def only_columns_without_a_gap(bars: pd.DataFrame) -> pd.DataFrame:
    return bars.dropna(axis=1).pct_change(5)


HIDDEN: dict[str, tuple[Callable[[Any], Any], Any, RareDay]] = {
    "filled backwards": (filled_backwards, PRICES, RareDay.GAP),
    "filled between": (filled_between, PRICES, RareDay.GAP),
    "only columns without a gap": (only_columns_without_a_gap, BARS, RareDay.GAP),
    "without wrong prices": (without_wrong_prices, PRICES, RareDay.WRONG_PRICE),
    "out before a crash": (out_before_a_crash, PRICES, RareDay.CRASH),
}


@pytest.mark.parametrize("lag", [0, 1])
@pytest.mark.parametrize("name", HIDDEN)
def test_a_hidden_leak_is_found_on_a_rare_day_and_only_there(name: str, lag: int) -> None:
    function, data, day = HIDDEN[name]

    def held(values: Any) -> Any:
        return function(values).shift(lag)

    assert find_leaks(held, data, lag=lag, rare_days=False).ok
    report = find_leaks(held, data, lag=lag)
    assert day in {leak.planted.day for leak in report.leaks if leak.planted}


@pytest.mark.parametrize(
    "honest",
    [
        lambda prices: prices.ffill().rolling(5).mean(),
        lambda prices: prices.dropna().rolling(5).mean(),
        lambda prices: prices.where(prices < 1.2 * prices.shift(1).rolling(9).median()),
        lambda prices: prices[prices > 0.5 * prices.cummax()].ewm(span=9).mean(),
    ],
    ids=["filled forwards", "rows dropped", "wrong prices dropped", "out after a crash"],
)
def test_an_honest_answer_to_a_rare_day_passes(honest: Callable[[Any], Any]) -> None:
    assert_causal(honest, PRICES)


def test_the_rare_days_come_after_long_averages_have_settled() -> None:
    """In the middle of the data this function has no value yet, and the leak would not show."""
    assert not find_leaks(lambda prices: prices.bfill().rolling(100).mean(), PRICES).ok


def test_each_rare_day_is_what_its_name_says() -> None:
    """Prices are multiplied. Returns can be negative, so they are moved by standard deviations."""
    table = pd.DataFrame({"price": [10.0] * 8, "return": [0.5, -0.5] * 4, "mood": list("abcdefgh")})
    spread = table["return"].std()

    gap = with_rare_day(table, RareDay.GAP, 2, [])
    assert gap["price"].isna().tolist() == [False, False, True, True, True, False, False, False]
    assert gap["return"].isna().sum() == 3
    assert gap["mood"].tolist() == table["mood"].tolist()

    wrong = with_rare_day(table, RareDay.WRONG_PRICE, 2, [])
    assert wrong["price"].tolist() == [10, 10, 30, 10, 10, 10, 10, 10]
    assert wrong["return"].tolist() == [0.5, -0.5, 0.5 + 30 * spread, -0.5, 0.5, -0.5, 0.5, -0.5]

    crash = with_rare_day(table, RareDay.CRASH, 2, [])
    assert crash["price"].tolist() == [10, 10, 4, 4, 4, 4, 4, 4]
    np.testing.assert_allclose(crash["return"][2:], table["return"][2:] - 3 * spread)


def test_the_report_says_what_was_planted_and_where() -> None:
    with pytest.raises(LookAheadError) as caught:
        assert_causal(filled_backwards, PRICES)
    lines = str(caught.value).splitlines()
    assert lines[1] == (
        "  planted      three empty rows at 2020-06-05 (row 112), because your own rows do not "
        "show this leak"
    )
    assert lines[2] == "  what changed the rows from 2020-06-08 (row 113) on were cut off"
    assert "  how far      up to 3 rows too early" in lines
    assert not any("starting points" in line for line in lines)


def test_a_function_that_refuses_rare_days_passes_and_the_report_says_it() -> None:
    def strict(prices: pd.Series) -> pd.Series:
        if prices.isna().any():
            raise ValueError("a price is missing")
        return prices.rolling(5).mean()

    report = find_leaks(strict, PRICES)
    assert report.ok
    assert report.not_tested == ("three empty rows: ValueError: a price is missing",)
    assert "  not tested   three empty rows: ValueError: a price is missing" in str(report)


def test_an_error_after_the_later_rows_changed_is_noted_as_well() -> None:
    """The whole data ends with a price. It is the shortened data that ends with a gap."""

    def needs_a_last_price(prices: pd.Series) -> pd.Series:
        if np.isnan(prices.iloc[-1]):
            raise ValueError("the last price is missing")
        return prices.rolling(5).mean()

    report = find_leaks(needs_a_last_price, PRICES)
    assert report.ok
    assert report.not_tested == ("three empty rows: ValueError: the last price is missing",)


def test_an_array_that_comes_back_too_short_is_noted_and_not_raised() -> None:
    def drops_empty_values(prices: Any) -> Any:
        return np.maximum.accumulate(prices[~np.isnan(prices)])

    report = find_leaks(drops_empty_values, PRICES.to_numpy())
    assert report.ok
    assert "three empty rows: ValueError: the function returned 117 rows" in report.not_tested[0]


def test_data_that_is_too_short_for_a_rare_day_is_still_checked() -> None:
    report = find_leaks(lambda prices: prices.cummax(), PRICES.iloc[:8])
    assert report.ok
    assert report.not_tested == ("gaps, wrong prices and crashes: too few rows",)
    assert not find_leaks(lambda prices: prices.cummax(), PRICES.iloc[:9]).not_tested


def test_a_function_never_gets_fewer_rows_than_it_needs() -> None:
    seen = []

    def average(bars: pd.DataFrame) -> pd.Series:
        seen.append(len(bars))
        return moving_average(bars)

    assert_causal(average, BARS, min_rows=108)
    assert min(seen) == 108


def test_the_rare_days_can_be_left_out_and_the_report_says_it() -> None:
    report = find_leaks(filled_backwards, PRICES, rare_days=False)
    assert report.not_tested == ("gaps, wrong prices and crashes: left out",)
    assert "  not tested   gaps, wrong prices and crashes: left out" in str(report)
