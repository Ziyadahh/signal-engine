"""Does the detector stay silent on honest indicators and speak up on every planted leak?"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from signal_engine.causality import (
    PLANTED_LEAKS,
    Change,
    LookAheadError,
    assert_causal,
    find_leaks,
)
from signal_engine.causality.planted import centred_window, one_bar_early
from tests.causality.textbook import TEXTBOOK, made_up_bars, moving_average


def above_average(bars: pd.DataFrame) -> pd.Series:
    """Return 1 in rows whose close is above the average that includes this close."""
    return (bars["close"] > moving_average(bars)).astype(int)


@pytest.mark.parametrize("name", TEXTBOOK)
def test_textbook_indicators_pass(name: str) -> None:
    assert_causal(TEXTBOOK[name], made_up_bars())


@pytest.mark.parametrize("name", TEXTBOOK)
def test_textbook_indicators_pass_as_positions_of_the_next_row(name: str) -> None:
    assert_causal(lambda bars: TEXTBOOK[name](bars).shift(1), made_up_bars(), lag=1)


@pytest.mark.parametrize("leak", PLANTED_LEAKS)
@pytest.mark.parametrize("name", TEXTBOOK)
def test_every_planted_leak_is_caught_in_every_indicator(name: str, leak: str) -> None:
    leaky = PLANTED_LEAKS[leak](TEXTBOOK[name])
    with pytest.raises(LookAheadError, match="looks ahead"):
        assert_causal(leaky, made_up_bars())


def test_a_position_that_uses_its_own_close_passes_as_an_indicator() -> None:
    """The blind spot that the first version had. The docs send positions to ``lag=1``."""
    assert_causal(above_average, made_up_bars())


def test_a_position_that_uses_its_own_close_is_caught_as_a_position() -> None:
    report = find_leaks(above_average, made_up_bars(), lag=1)
    assert not report.ok
    assert report.looks_ahead == 1
    assert Change.CUT not in {leak.change for leak in report.leaks}


def test_a_leak_of_the_shape_of_a_bar_is_only_seen_when_rows_are_swapped() -> None:
    """Multiplying a whole bar leaves its shape as it was."""

    def wide_bar(bars: pd.DataFrame) -> pd.Series:
        return ((bars["high"] - bars["low"]) / bars["close"] > 0.01).astype(int)

    report = find_leaks(wide_bar, made_up_bars(), lag=1)
    assert {leak.change for leak in report.leaks} == {Change.SWAPPED}


def test_a_leak_through_the_number_of_rows_is_only_seen_when_rows_are_cut() -> None:
    def share_of_the_sample(bars: pd.DataFrame) -> pd.Series:
        return bars["close"].expanding().mean() / len(bars)

    report = find_leaks(share_of_the_sample, made_up_bars(90))
    assert {leak.change for leak in report.leaks} == {Change.CUT}
    assert max(leak.changed_from for leak in report.leaks) == 89


@pytest.mark.parametrize("change", [Change.RAISED, Change.LOWERED])
@pytest.mark.parametrize(
    ("values", "low", "high"),
    [
        ([100.0, 100.5, 101.0, 100.5, 99.0, 99.5], 90, 110),
        ([0.0, 0.005, 0.01, 0.005, -0.01, -0.005], -0.015, 0.015),
    ],
    ids=["prices", "returns"],
)
def test_a_leak_in_one_direction_needs_a_change_in_this_direction(
    values: list[float], low: float, high: float, change: Change
) -> None:
    """The later rows never reach the limit, so only pushing them over it shows the leak."""

    def beyond_the_limit_tomorrow(data: pd.Series) -> pd.Series:
        beyond = data > high if change is Change.RAISED else data < low
        return beyond.shift(-1, fill_value=False)

    report = find_leaks(beyond_the_limit_tomorrow, pd.Series(values))
    assert {leak.change for leak in report.leaks} == {change}


def test_a_leak_on_some_dates_hides_from_a_sample() -> None:
    leaky = PLANTED_LEAKS["only on some dates"](moving_average)
    bars = made_up_bars()
    sampled = find_leaks(leaky, bars, rows=range(30, 88, 21), rare_days=False)
    assert sampled.ok
    assert "a leak on the other dates would stay unseen" in str(sampled)
    assert not find_leaks(leaky, bars).ok


@given(ahead=st.integers(1, 8), window=st.integers(1, 12), seed=st.integers(0, 99))
@settings(max_examples=15)
def test_the_distance_is_the_planted_distance(ahead: int, window: int, seed: int) -> None:
    prices = made_up_bars(40, seed)["close"]
    assert find_leaks(lambda data: data.rolling(window).mean(), prices).ok
    report = find_leaks(lambda data: data.rolling(window).mean().shift(-ahead), prices)
    assert report.looks_ahead == ahead


def test_the_distance_of_a_centred_window_is_half_its_width() -> None:
    report = find_leaks(centred_window(moving_average, width=9), made_up_bars())
    assert report.looks_ahead == 4


def test_a_position_that_knows_tomorrow_is_two_rows_too_early() -> None:
    report = find_leaks(one_bar_early(moving_average), made_up_bars(), lag=1)
    assert report.looks_ahead == 2


@pytest.mark.parametrize(
    "data",
    [
        made_up_bars()["close"],
        made_up_bars()["close"].rename(None),
        made_up_bars()[["high", "low"]],
        made_up_bars()["close"].to_numpy(),
        made_up_bars()[["high", "low"]].to_numpy(),
    ],
    ids=["series", "series without a name", "table", "array", "array of two columns"],
)
def test_the_function_gets_the_type_it_was_written_for(data: Any) -> None:
    def running_top(values: Any) -> Any:
        assert type(values) is type(data)
        assert values.shape[1:] == data.shape[1:]
        assert getattr(values, "name", None) == getattr(data, "name", None)
        if isinstance(values, np.ndarray):
            return np.maximum.accumulate(values, axis=0)
        return values.cummax()

    assert_causal(running_top, data)
    with pytest.raises(LookAheadError):
        assert_causal(lambda values: running_top(values) / values.max(), data)


def two_levels(prices: pd.Series) -> pd.DataFrame:
    """Two assets in one table, as many download functions return them."""
    names = pd.MultiIndex.from_product([["close"], ["ABC", "XYZ"]])
    return pd.concat([prices, prices * 1.1], axis=1).set_axis(names, axis=1)


@pytest.mark.parametrize(
    "form",
    [
        two_levels,
        lambda prices: prices.set_axis(pd.date_range("2030-03-01", periods=60, freq="h", tz="UTC")),
        lambda prices: prices.set_axis(pd.period_range("2030-01", periods=60, freq="M")),
        lambda prices: (100 * prices).round().astype("Int64"),
        lambda prices: prices.round().astype("category").to_frame().assign(price=prices),
    ],
    ids=["names on two levels", "hours", "months", "nullable whole numbers", "a category"],
)
def test_other_forms_of_data_are_checked_as_well(form: Callable[[pd.Series], Any]) -> None:
    data = form(made_up_bars(60)["close"])
    assert_causal(lambda values: values.shift(1), data, lag=1)
    with pytest.raises(LookAheadError):
        assert_causal(lambda values: values, data, lag=1)


def test_negative_numbers_are_shifted_instead_of_multiplied() -> None:
    """A return of 0 stays 0 when it is multiplied, so a leak of it would stay unseen."""
    returns = pd.Series([0.01, 0.0, -0.02, 0.0, 0.0, 0.03, 0.0, -0.01, 0.0, 0.02])
    report = find_leaks(lambda data: (data > 0.001).astype(int), returns, lag=1)
    assert set(np.flatnonzero(returns == 0)) <= {leak.moved_row for leak in report.leaks}


def test_a_column_without_negative_numbers_never_gets_one() -> None:
    """A function may refuse a volume below zero, and it would be right to."""

    def average(volume: pd.Series) -> pd.Series:
        if (volume < 0).any():
            raise ValueError("a volume below zero")
        return volume.rolling(3).mean()

    for volume in ([0.0, 30.0, 50.0, 0.0, 40.0], [0.2, 0.4, 0.0, 0.9, 0.1]):
        assert_causal(average, pd.Series(volume * 12))


def test_a_flat_line_below_zero_is_still_moved() -> None:
    assert_causal(lambda data: data.cumsum(), pd.Series([-1.0] * 6))


@pytest.mark.parametrize("rows", [50, 57, 60])
def test_a_column_that_repeats_every_week_is_watched_as_well(rows: int) -> None:
    """It holds no numbers, and swapping rows at a fixed distance can leave it as it was."""
    bars = made_up_bars(rows)
    bars["friday"] = pd.DatetimeIndex(bars.index).day_of_week == 4
    assert_causal(lambda table: table["friday"].shift(1), bars, lag=1)
    with pytest.raises(LookAheadError):
        assert_causal(lambda table: table["friday"], bars, lag=1)


def test_a_column_of_words_is_watched_as_well() -> None:
    words = np.random.default_rng(5).choice(["calm", "wild"], 60)
    bars = made_up_bars(60).assign(mood=words)
    assert_causal(lambda table: table["mood"].shift(1), bars, lag=1)
    with pytest.raises(LookAheadError):
        assert_causal(lambda table: table["mood"], bars, lag=1)


def test_the_function_cannot_spoil_the_data_of_the_next_run() -> None:
    def writes_into_its_argument(values: Any) -> Any:
        values[:] = np.cumsum(values)
        return values

    prices = made_up_bars(50)["close"].to_numpy()
    before = prices.copy()
    assert_causal(writes_into_its_argument, prices)
    np.testing.assert_array_equal(prices, before)


def test_an_error_on_short_data_is_reported_with_the_way_out() -> None:
    def needs_15_rows(bars: pd.DataFrame) -> Any:
        return bars["close"] / bars["close"].iloc[14]

    with pytest.raises(LookAheadError, match="pass min_rows=15"):
        assert_causal(needs_15_rows, made_up_bars())
    report = find_leaks(needs_15_rows, made_up_bars(90), min_rows=15)
    assert report.ok
    assert (report.rows_checked, report.rows_possible) == (75, 75)


def test_a_window_that_is_longer_than_the_data_is_reported_with_the_way_out() -> None:
    """For less than 7 rows ``numpy.convolve`` returns 7 rows all the same."""

    def centred(prices: npt.NDArray[Any]) -> npt.NDArray[Any]:
        return np.convolve(prices, np.ones(7) / 7, mode="same")

    prices = made_up_bars()["close"].to_numpy()
    report = find_leaks(centred, prices)
    assert report.looks_ahead == 3
    assert len(report.failures) == 6
    assert "  a hint       it failed on data of up to 6 rows" in str(report)
    assert not find_leaks(centred, prices, min_rows=7).failures
    with pytest.raises(
        ValueError, match=r"7 rows for 5 rows of data; .* pass min_rows=7 and longer"
    ):
        find_leaks(centred, prices[:5])


def test_a_result_of_another_kind_on_short_data_is_reported_with_the_way_out() -> None:
    def nothing_for_short_data(prices: pd.Series) -> Any:
        return prices.rolling(5).mean() if len(prices) >= 5 else None

    report = find_leaks(nothing_for_short_data, made_up_bars()["close"])
    assert "the function returned NoneType" in str(report)
    assert "pass min_rows=5" in str(report)


def test_an_error_on_changed_data_is_reported_without_that_hint() -> None:
    def refuses_big_moves(prices: pd.Series) -> pd.Series:
        if (prices.pct_change().abs() > 0.1).any():
            raise ValueError("a price moved by more than a tenth")
        return prices.cummax()

    report = find_leaks(refuses_big_moves, made_up_bars()["close"])
    assert not report.ok
    assert "a price moved by more than a tenth" in str(report)
    assert "min_rows" not in str(report)


def test_a_function_that_ignores_its_argument_is_refused() -> None:
    """The usual mistake in a test: the function reads the full prices from outside."""
    bars = made_up_bars()
    with pytest.raises(ValueError, match="nothing was tested"):
        assert_causal(lambda _: moving_average(bars), bars)


def test_a_function_that_only_counts_the_rows_is_refused() -> None:
    with pytest.raises(ValueError, match="nothing was tested"):
        assert_causal(lambda bars: pd.Series(range(len(bars)), index=bars.index), made_up_bars(30))


def test_data_that_is_too_short_for_a_single_value_is_refused() -> None:
    with pytest.raises(ValueError, match="nothing was tested"):
        assert_causal(moving_average, made_up_bars(15))


def test_a_function_with_random_results_is_refused() -> None:
    rng = np.random.default_rng(1)
    with pytest.raises(ValueError, match="another result each time"):
        assert_causal(lambda bars: bars["close"] + rng.normal(), made_up_bars())


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (made_up_bars().iloc[::-1], "oldest first"),
        (pd.concat([made_up_bars(5), made_up_bars(5)]).sort_index(), "must not repeat"),
        (made_up_bars()[["close", "close"]], "different names"),
        (made_up_bars(6).set_index("volume", append=True), "each asset into a column"),
        (made_up_bars(1), "no row to check"),
    ],
    ids=["reversed", "repeated days", "repeated names", "two labels per row", "one row"],
)
def test_data_that_cannot_be_checked_is_refused(data: pd.DataFrame, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        find_leaks(lambda bars: bars["close"].cummax(), data)


def test_other_types_of_data_are_refused() -> None:
    """The type checker refuses them as well, or it would call the comment in here unused."""
    with pytest.raises(TypeError, match="data must be a pandas Series"):
        find_leaks(np.asarray, [1.0, 2.0, 3.0])  # type: ignore[type-var]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"lag": -1}, "lag must be 0 or more"),
        ({"rows": []}, "no row to check"),
        ({"rows": [-1]}, "between 0 and 158"),
        ({"rows": [159]}, "between 0 and 158"),
        ({"rows": [3], "min_rows": 10}, "between 9 and 158"),
        ({"min_rows": 160}, "no row to check"),
    ],
)
def test_a_check_of_nothing_is_refused(arguments: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        assert_causal(moving_average, made_up_bars(160), **arguments)


def test_the_first_row_is_checked_for_positions() -> None:
    """Yesterday's price, and in the first row, which has no yesterday, the price of today."""
    prices = made_up_bars(30)["close"]
    report = find_leaks(lambda data: data.shift(1).fillna(data), prices, lag=1)
    assert [leak.moved_row for leak in report.leaks] == [0]


def test_the_last_row_is_checked_for_positions() -> None:
    """The newest row is the one that is traded, so a leak that only shows there matters."""

    def peeks_at_the_last_row(prices: pd.Series) -> pd.Series:
        known = prices.shift(1)
        known.iloc[-1] = prices.iloc[-1]
        return known

    report = find_leaks(peeks_at_the_last_row, made_up_bars(30)["close"], lag=1, rows=[29])
    assert [leak.moved_row for leak in report.leaks] == [29]
