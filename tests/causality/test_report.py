"""Does the report name the date, the numbers and the distance?"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pandas as pd
import pytest

from signal_engine.causality import (
    Change,
    Failure,
    Leak,
    LookAheadError,
    Report,
    assert_causal,
    find_leaks,
)

PRICES = pd.Series(
    [10.0, 11.0, 12.5], index=pd.to_datetime(["2020-03-02", "2020-03-03", "2020-03-04"])
)
LEAK = Leak(
    change=Change.RAISED,
    changed_from=5,
    changed_from_label=5,
    moved_row=4,
    moved_label=4,
    looks_ahead=1,
    column="value",
    before=1.0,
    after=2.0,
)
FAILURE = Failure(Change.CUT, changed_from=2, changed_from_label=2, error="IndexError: too short")


def test_a_leak_reads_like_a_sentence() -> None:
    with pytest.raises(LookAheadError) as caught:
        assert_causal(lambda prices: prices.shift(-1), PRICES)
    assert str(caught.value) == (
        "The function looks ahead: an old value moved when only later rows were different.\n"
        "  what changed the rows from 2020-03-03 (row 1) on were cut off\n"
        "  what moved   'value' at 2020-03-02 (row 0): 11 became nan\n"
        "  how often    with 2 of 2 starting points\n"
        "  how far      1 row too early\n"
        "  checked      2 of 2 rows were checked"
    )
    assert caught.value.report.looks_ahead == 1


def test_a_clean_report_says_what_was_checked_and_what_was_not() -> None:
    report = find_leaks(lambda prices: prices.cummax(), PRICES)
    assert str(report) == (
        "No look-ahead found: the past never moved when the later rows changed.\n"
        "  checked      2 of 2 rows were checked\n"
        "  not tested   gaps, wrong prices and crashes: too few rows\n"
        "  not covered  what was fitted outside the function: scalers, models, the best window\n"
        "  not covered  a position that uses the close of its own row: check it with lag=1"
    )
    assert report.looks_ahead == 0


def test_a_clean_position_does_not_need_the_advice_about_positions() -> None:
    report = find_leaks(lambda prices: prices.shift(1), PRICES, lag=1)
    assert report.ok
    assert "check it with lag=1" not in str(report)


def test_a_column_is_called_by_its_name() -> None:
    report = find_leaks(lambda prices: prices.shift(-1).rename("my indicator"), PRICES)
    assert "  what moved   'my indicator' at 2020-03-02" in str(report)


def test_rows_without_dates_are_named_by_their_number() -> None:
    report = find_leaks(lambda values: values[::-1], PRICES.to_numpy())
    assert "'0' at row 0: 12.5 became 10" in str(report)


def test_leaks_and_errors_are_both_reported() -> None:
    def leaks_and_needs_two_rows(prices: pd.Series) -> Any:
        return prices.shift(-1) + 0 * prices.iloc[1]

    report = find_leaks(leaks_and_needs_two_rows, PRICES)
    assert (len(report.leaks), len(report.failures)) == (1, 1)
    assert "The function looks ahead" in str(report)
    assert "The function raised an error" in str(report)


def test_an_error_alone_is_no_pass() -> None:
    assert Report(rows_checked=9, rows_possible=9, leaks=(), failures=()).ok
    assert not Report(rows_checked=9, rows_possible=9, leaks=(), failures=(FAILURE,)).ok


def test_a_report_is_neither_true_nor_false() -> None:
    """Otherwise ``assert find_leaks(...)`` would pass with every leak."""
    report = find_leaks(lambda prices: prices.shift(-1), PRICES)
    with pytest.raises(TypeError, match=r"ask report\.ok"):
        bool(report)


def test_the_longest_distance_is_the_one_that_counts() -> None:
    leaks = tuple(replace(LEAK, looks_ahead=rows) for rows in (1, 7, 3))
    report = Report(rows_checked=9, rows_possible=9, leaks=leaks, failures=())
    assert report.looks_ahead == 7
    assert "up to 7 rows too early" in str(report)


def test_rows_that_were_left_out_are_mentioned() -> None:
    warning = "so a leak on the other dates would stay unseen"
    assert warning in str(Report(rows_checked=3, rows_possible=9, leaks=(), failures=()))
    assert warning not in str(Report(rows_checked=9, rows_possible=9, leaks=(), failures=()))


def test_a_function_that_needs_more_rows_gets_a_hint() -> None:
    failures = (FAILURE, replace(FAILURE, changed_from=4), replace(FAILURE, change=Change.RAISED))
    report = Report(rows_checked=9, rows_possible=9, leaks=(), failures=failures)
    assert "it failed on data of up to 4 rows" in str(report)
    assert "pass min_rows=5" in str(report)


def test_an_error_on_changed_rows_gets_no_such_hint() -> None:
    failures = (replace(FAILURE, change=Change.RAISED),)
    report = Report(rows_checked=9, rows_possible=9, leaks=(), failures=failures)
    assert "min_rows" not in str(report)
