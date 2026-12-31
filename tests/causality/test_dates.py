"""Does the detector leave the dates alone when they are a column, as ``read_csv`` returns them?

An index of dates never moved. A column of dates was swapped together with the rows, so honest
functions failed with "index values must be monotonic".
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, time
from typing import Any

import pandas as pd
import pytest

from signal_engine.causality import (
    PLANTED_LEAKS,
    Change,
    LookAheadError,
    RareDay,
    assert_causal,
    find_leaks,
)
from signal_engine.causality.changes import other_futures, with_rare_day
from signal_engine.causality.dates import date_columns
from signal_engine.causality.planted import one_bar_early
from tests.causality.textbook import made_up_bars

BARS = made_up_bars(60).reset_index(names="date")
RATES = pd.DataFrame({"date": BARS["date"][5::10], "rate": [0.01, 0.02, 0.03, 0.02, 0.01, 0.02]})

# How a file or a database may give the date, and how a function reads it.
FORMS: dict[str, tuple[Callable[[Any], Any], Callable[[Any], Any]]] = {
    "dates": (lambda days: days, lambda column: column),
    "with a time zone": (
        lambda days: days.dt.tz_localize("America/New_York"),
        lambda column: column,
    ),
    "periods": (lambda days: days.dt.to_period("D"), lambda column: column.dt.to_timestamp()),
    "objects": (lambda days: days.dt.date, pd.to_datetime),
    "text, year first": (lambda days: days.dt.strftime("%Y-%m-%d"), pd.to_datetime),
    "text, month first": (lambda days: days.dt.strftime("%m/%d/%Y"), pd.to_datetime),
    "text, day first": (
        lambda days: days.dt.strftime("%d.%m.%Y"),
        lambda column: pd.to_datetime(column, format="%d.%m.%Y"),
    ),
    "text, name of the month": (
        lambda days: days.dt.strftime("%d-%b-%y"),
        lambda column: pd.to_datetime(column, format="%d-%b-%y"),
    ),
    "text in categories": (
        lambda days: days.dt.strftime("%Y-%m-%d").astype("category"),
        lambda column: pd.to_datetime(column.astype(str)),
    ),
    "a number": (
        lambda days: days.dt.strftime("%Y%m%d").astype(int),
        lambda column: pd.to_datetime(column.astype(str), format="%Y%m%d"),
    ),
}


def average_of_a_month(bars: pd.DataFrame) -> Any:
    """Return the mean close of the last 30 days on the calendar."""
    return bars.rolling("30D", on="date", min_periods=10)["close"].mean()


def close_and_rate(bars: pd.DataFrame) -> pd.Series:
    """Merge a second table on the date, and use the newest rate that was known by then."""
    return bars["close"] * pd.merge_asof(bars, RATES, on="date")["rate"]


def last_finished_week(bars: pd.DataFrame) -> pd.Series:
    """Return the close of the last week that was over, from a second table made of the bars."""
    weeks = bars.resample("W-FRI", on="date")["close"].last().shift(1).rename("week")
    return pd.merge_asof(bars, weeks, on="date", direction="forward")["week"]


HONEST: dict[str, Callable[[Any], Any]] = {
    "average of a month": average_of_a_month,
    "close and rate": close_and_rate,
    "last finished week": last_finished_week,
}


@pytest.mark.parametrize("name", HONEST)
def test_functions_that_need_dates_in_order_pass(name: str) -> None:
    assert_causal(HONEST[name], BARS)
    assert_causal(lambda bars: HONEST[name](bars).shift(1), BARS, lag=1)


@pytest.mark.parametrize("form", FORMS)
def test_an_honest_function_passes_with_every_form_of_a_date(form: str) -> None:
    write, read = FORMS[form]
    bars = BARS.assign(date=write(BARS["date"]))
    assert_causal(lambda table: average_of_a_month(table.assign(date=read(table["date"]))), bars)


@pytest.mark.parametrize("clock", ["%H:%M", "%H:%M:%S"])
def test_an_honest_function_passes_when_date_and_time_are_two_columns(clock: str) -> None:
    """The time starts again every day, so this column alone is never in order."""
    half_hours = pd.date_range("2031-01-06", periods=5 * 48, freq="30min")
    times = half_hours[half_hours.indexer_between_time("09:30", "13:00")]
    bars = made_up_bars(len(times)).reset_index(drop=True)
    bars = bars.assign(date=times.strftime("%Y.%m.%d"), time=times.strftime(clock))

    def average_of_two_hours(table: pd.DataFrame) -> Any:
        when = pd.to_datetime(table["date"] + " " + table["time"])
        return table["close"].set_axis(when).rolling("2h").mean().reset_index(drop=True)

    assert_causal(average_of_two_hours, bars)
    with pytest.raises(LookAheadError, match="looks ahead"):
        assert_causal(one_bar_early(average_of_two_hours), bars)


@pytest.mark.parametrize("place", ["index", "column"])
@pytest.mark.parametrize("write", [str, time.fromisoformat], ids=["text", "times"])
def test_a_time_of_the_day_in_a_daily_table_is_something_that_happened(
    write: Callable[[str], Any], place: str
) -> None:
    """In the morning nobody knows at what time the high of the day will come.

    Where a day has several rows, such a column says when a row was, and it stays in its place.
    While it stayed there in every table, this leak passed.
    """
    times = [write(f"{10 + 7 * row % 6}:30") for row in range(len(BARS))]
    bars = BARS.assign(high_at=times)
    if place == "index":
        bars = bars.set_index("date")

    def held_when_the_high_comes_late(table: pd.DataFrame) -> Any:
        return table["close"].shift(1).where(table["high_at"].astype(str) > "13")

    def held_after_a_late_high(table: pd.DataFrame) -> Any:
        return held_when_the_high_comes_late(table.assign(high_at=table["high_at"].shift(1)))

    report = find_leaks(held_when_the_high_comes_late, bars, lag=1)
    assert {leak.change for leak in report.leaks} == {Change.SWAPPED}
    assert_causal(held_after_a_late_high, bars, lag=1)


@pytest.mark.parametrize("place", ["index", "column"])
def test_a_position_may_use_the_time_of_its_own_row_when_a_day_has_several(place: str) -> None:
    """Everybody knows at half past nine that it is half past nine."""
    hours = pd.date_range("2031-01-06", periods=20 * 24, freq="h")
    hours = hours[hours.hour.isin(range(10, 16))]
    bars = made_up_bars(len(hours)).reset_index(drop=True)
    bars = bars.assign(at=hours, time=hours.strftime("%H:%M"))
    if place == "index":
        bars = bars.set_index("at")

    def held_in_the_last_hour(table: pd.DataFrame) -> Any:
        return table["close"].shift(1).where(table["time"] == "15:00")

    report = find_leaks(held_in_the_last_hour, bars, lag=1)
    assert report.ok
    assert len(report.not_tested) == 1  # and no doubt about what a position could know


def test_dates_as_text_are_not_read_again_for_every_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With 50,000 rows the check took twelve seconds, and nearly all of it was reading dates."""
    bars, read = BARS.assign(date=BARS["date"].dt.strftime("%Y-%m-%d")), pd.to_datetime
    readings = []

    def count(*arguments: Any, **options: Any) -> Any:
        readings.append(options)
        return read(*arguments, **options)

    monkeypatch.setattr(pd, "to_datetime", count)
    assert_causal(lambda table: table["close"].rolling(5).mean(), bars)
    assert 1 <= len(readings) <= 2


def test_seconds_since_1970_get_the_hint_to_turn_them_into_dates() -> None:
    """The check lowers them like prices, and pandas says no more than "must be monotonic"."""
    seconds = (BARS["date"] - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)

    def average(bars: pd.DataFrame) -> Any:
        return average_of_a_month(bars.assign(date=pd.to_datetime(bars["date"], unit="s")))

    report = find_leaks(average, BARS.assign(date=seconds))
    assert (
        "  a hint       it failed when every number was raised or lowered; if one of them is a "
        "time, such as seconds since 1970, turn it into a date before the check\n"
    ) in str(report)
    assert_causal(average, BARS)


def test_a_result_with_the_dates_as_its_labels_is_refused_with_two_ways_out() -> None:
    """The labels of the data are numbers here, so the rows of the two do not fit together."""

    def average(bars: pd.DataFrame) -> pd.Series:
        return bars.set_index("date")["close"].rolling("30D").mean()

    ways_out = r"set_index or reset_index, do that before the check, or .* with to_numpy\(\)"
    with pytest.raises(TypeError, match=f"the same kind of row labels as the data.*{ways_out}"):
        assert_causal(average, BARS)
    assert_causal(lambda bars: bars["close"].rolling("30D").mean(), BARS.set_index("date"))
    assert_causal(lambda bars: average(bars).to_numpy(), BARS)


@pytest.mark.parametrize("leak", PLANTED_LEAKS)
@pytest.mark.parametrize("name", HONEST)
def test_every_planted_leak_is_still_caught(name: str, leak: str) -> None:
    with pytest.raises(LookAheadError, match="looks ahead"):
        assert_causal(PLANTED_LEAKS[leak](HONEST[name]), BARS)


@pytest.mark.parametrize("form", FORMS)
def test_all_but_the_date_is_still_swapped(form: str) -> None:
    """This leak shows neither when rows are cut off nor when whole bars are raised or lowered."""
    bars = BARS.assign(date=FORMS[form][0](BARS["date"]))

    def wide_bar(table: pd.DataFrame) -> pd.Series:
        return ((table["high"] - table["low"]) / table["close"] > 0.01).astype(int)

    report = find_leaks(wide_bar, bars, lag=1)
    assert {leak.change for leak in report.leaks} == {Change.SWAPPED}


def test_a_merge_with_a_week_that_is_not_over_is_caught() -> None:
    def this_week(bars: pd.DataFrame) -> pd.Series:
        weeks = bars.resample("W-FRI", on="date")["close"].last().rename("week")
        return pd.merge_asof(bars, weeks, on="date", direction="forward")["week"]

    report = find_leaks(this_week, BARS)
    assert report.looks_ahead == 4


@pytest.mark.parametrize("form", FORMS)
def test_no_change_of_the_data_moves_a_date(form: str) -> None:
    bars = BARS.assign(date=FORMS[form][0](BARS["date"]))
    changed = list(other_futures(bars, date_columns(bars)).values())
    changed += [with_rare_day(bars, day, 50, date_columns(bars)) for day in RareDay]
    for table in changed:
        assert not table["close"].equals(bars["close"])
        pd.testing.assert_series_equal(table["date"], bars["date"])


@pytest.mark.parametrize(
    "texts",
    [
        ["calm", "wild"] * 30,
        ["may"] * 40 + ["sep"] * 20,
        ["t1"] * 40 + ["t2"] * 20,
        ["1,500"] * 40 + ["1,720"] * 20,
        ["1850", "1900"] * 30,
        ["2000.25"] * 40 + ["2000.50"] * 20,
        ["2031-01-02"] * 40 + ["2031-01-03", "unknown"] * 10,
    ],
    ids=["words", "months", "groups", "thousands", "up and down", "prices", "dates with a gap"],
)
def test_texts_that_can_be_mistaken_for_dates_are_still_swapped(texts: list[str]) -> None:
    """Some versions of pandas read "may", "t1" and "1,500" as days in the years 1 and 500."""
    bars = BARS.assign(mood=texts)
    assert date_columns(bars) == ["date"]
    assert_causal(lambda table: table["mood"].shift(1), bars, lag=1)
    with pytest.raises(LookAheadError):
        assert_causal(lambda table: table["mood"], bars, lag=1)


@pytest.mark.parametrize(
    "numbers",
    [
        [20_310_228] * 40 + [20_310_230] * 20,
        [20_310_103.0] * 40 + [20_310_104.5] * 20,
        [20_310_104, 20_310_103] * 30,
        [16_991_230] * 40 + [16_991_231] * 20,
        [2e21] * 40 + [3e21] * 20,
    ],
    ids=["no such day", "not whole", "up and down", "very old", "very big"],
)
def test_numbers_that_can_be_mistaken_for_dates_still_change(numbers: list[float]) -> None:
    """A volume of 20 million has eight digits as well, but it is not a day in every row."""
    bars = BARS.assign(volume=numbers, nothing=float("nan"))
    assert date_columns(bars) == ["date"]
    assert_causal(lambda table: table["volume"].shift(1), bars, lag=1)
    report = find_leaks(lambda table: table["volume"], bars, lag=1)
    assert Change.RAISED in {leak.change for leak in report.leaks}


def test_a_volume_that_is_a_day_in_most_rows_does_not_put_the_table_out_of_order() -> None:
    """There is no 30th of February, so these are no dates, and nothing goes back."""
    bars = BARS.drop(columns="date").assign(volume=[20_310_228, 20_310_227, 20_310_230] * 20)
    assert_causal(lambda table: table["volume"].rolling(5).mean(), bars)


def test_dates_are_swapped_when_there_is_nothing_else() -> None:
    days = BARS["date"]
    assert_causal(lambda dates: dates.shift(1), days, lag=1)
    with pytest.raises(LookAheadError):
        assert_causal(lambda dates: dates, days, lag=1)


def test_a_date_of_the_own_row_stays_unseen_and_the_report_says_it() -> None:
    """Most dates are known in advance, so this is honest. A date that is not looks the same."""

    def held_on_mondays(bars: pd.DataFrame) -> pd.Series:
        return bars["close"].shift(1).where(bars["date"].dt.day_of_week == 0)

    report = find_leaks(held_on_mondays, BARS, lag=1)
    assert report.ok
    line = "other dates in 'date': they say when a row was, so they stay as they are"
    assert report.not_tested == (line,)
    assert f"  not tested   {line}\n" in str(report)


@pytest.mark.parametrize("place", ["index", "column"])
def test_a_second_date_of_the_own_row_gets_a_line_in_the_report(place: str) -> None:
    """An expiry is known before, the moment of the day's high is not. Both are dates in order."""
    moments = BARS["date"] + pd.to_timedelta([10 + 7 * row % 6 for row in range(60)], unit="h")
    bars = BARS.assign(high_at=moments)
    if place == "index":
        bars = bars.set_index("date")

    def held_when_the_high_comes_late(table: pd.DataFrame) -> Any:
        return table["close"].shift(1).where(table["high_at"].dt.hour > 13)

    line = "whether a position could know every date of its own row: the moment of a high comes "
    line += "later"
    report = find_leaks(held_when_the_high_comes_late, bars, lag=1)
    assert report.ok
    assert report.not_tested[-1] == line
    assert line not in find_leaks(lambda table: table["close"], bars).not_tested


def test_a_later_row_of_a_second_table_stays_unseen() -> None:
    """The detector changes the data that it hands over, and nothing that the function brings."""

    def rate_that_comes_next(bars: pd.DataFrame) -> pd.Series:
        return bars["close"] * pd.merge_asof(bars, RATES, on="date", direction="forward")["rate"]

    assert_causal(rate_that_comes_next, BARS)


def test_a_function_of_nothing_but_the_dates_is_refused() -> None:
    """Only other dates could show a leak of a calendar, and dates never change."""

    def mondays(bars: pd.DataFrame) -> Any:
        return (bars["date"].dt.day_of_week == 0).astype(int)

    with pytest.raises(ValueError, match="and not only its dates"):
        assert_causal(mondays, BARS, lag=1)


@pytest.mark.parametrize("form", FORMS)
def test_a_table_whose_newest_row_comes_first_is_refused(form: str) -> None:
    """The average of five rows is then one of the days that come next.

    No change of the later rows can show it, because the later rows are the past. Many websites
    give their data that way.
    """
    bars = BARS.assign(date=FORMS[form][0](BARS["date"]))
    backwards = bars[::-1].reset_index(drop=True)

    def average(table: pd.DataFrame) -> pd.Series:
        return table["close"].rolling(5).mean()

    with pytest.raises(ValueError, match="oldest first, but the dates in 'date' go back"):
        assert_causal(average, backwards)
    assert_causal(average, backwards[::-1].reset_index(drop=True))  # what the error says to do


@pytest.mark.parametrize("other", ["2031-12-31", BARS["date"] + pd.Timedelta(days=2)])
def test_a_second_column_of_dates_does_not_hide_that_the_newest_row_comes_first(other: Any) -> None:
    backwards = BARS.assign(other=other)[::-1].reset_index(drop=True)
    with pytest.raises(ValueError, match="oldest first, but the dates in 'date' go back"):
        assert_causal(lambda table: table["close"].rolling(5).mean(), backwards)


def two_assets(form: str, *by: str, newest_first: bool = False) -> pd.DataFrame:
    """Return the bars of two assets under each other, sorted by these columns."""
    other_close = BARS["close"].to_numpy()[::-1]
    both = pd.concat([BARS.assign(asset="ABC"), BARS.assign(asset="XYZ", close=other_close)])
    directions = [name == "asset" or not newest_first for name in by]
    both = both.sort_values(list(by), ascending=directions, ignore_index=True)
    return both.assign(date=FORMS[form][0](both["date"]))


def xyz_follows_abc(bars: pd.DataFrame) -> pd.Series:
    """Give XYZ the close of ABC of the next day. ABC gets its own close."""
    abc = bars[bars["asset"] == "ABC"].drop_duplicates("date").set_index("date")["close"]
    return bars["close"].where(bars["asset"] == "ABC", bars["date"].map(abc.shift(-1)))


@pytest.mark.parametrize("newest_first", [False, True])
@pytest.mark.parametrize("form", FORMS)
def test_a_table_whose_dates_start_again_with_each_asset_is_refused(
    form: str, *, newest_first: bool
) -> None:
    """All rows of XYZ come after those of ABC in the table, but not in time.

    XYZ knew the close of ABC of the next day here, and nothing moved, because no row of ABC was a
    later row for it.
    """
    bars = two_assets(form, "asset", "date", newest_first=newest_first)
    with pytest.raises(ValueError, match=r"dates in 'date' go back.* assets .* sort them by date"):
        assert_causal(xyz_follows_abc, bars)


@pytest.mark.parametrize("form", FORMS)
def test_assets_under_each_other_are_accepted_when_the_days_are_in_order(form: str) -> None:
    bars = two_assets(form, "date", "asset")
    assert_causal(lambda table: table.groupby("asset")["close"].cummax(), bars)
    with pytest.raises(LookAheadError):
        assert_causal(xyz_follows_abc, bars)


def test_a_rank_among_assets_gets_the_hint_to_put_each_of_them_into_a_column() -> None:
    """It is honest. But the other assets of the same day are later rows in this table."""
    bars = two_assets("dates", "date", "asset")
    report = find_leaks(lambda table: table.groupby("date")["close"].rank(), bars)
    assert (
        "  a hint       some rows have the same date; if they are different assets, put each asset "
        "into a column\n"
    ) in str(report)

    closes = bars.pivot(index="date", columns="asset", values="close")
    assert_causal(lambda table: table.rank(axis=1), closes)
    own = find_leaks(lambda table: table.groupby("asset")["close"].cummax(), bars)
    assert "a hint" not in str(own)


@pytest.mark.parametrize("place", ["index", "column"])
def test_a_date_that_stays_for_weeks_is_no_reason_for_the_hint(place: str) -> None:
    """The day of the last report comes again and again, and the date still tells rows apart."""
    bars = BARS.assign(reported=["2031-01-31"] * 30 + ["2031-04-30"] * 30)
    if place == "index":
        bars = bars.set_index("date")
    report = find_leaks(lambda table: table["close"].shift(-1), bars)
    assert not report.ok
    assert "a hint" not in str(report)


def test_one_day_in_the_wrong_place_is_enough_to_refuse_the_table() -> None:
    order = [*range(30), 31, 30, *range(32, 60)]
    bars = BARS.take(order).reset_index(drop=True)
    with pytest.raises(ValueError, match="oldest first, but the dates in 'date' go back"):
        assert_causal(lambda table: table["close"].rolling(5).mean(), bars)


@pytest.mark.parametrize("place", ["index", "column"])
def test_other_dates_may_run_backwards_when_the_rows_are_in_order(place: str) -> None:
    """The later rows may belong to a contract that ends earlier. That is no reason to stop."""
    bars = BARS.assign(ends_on=["2031-06-20"] * 30 + ["2031-03-21"] * 30)
    if place == "index":
        bars = bars.set_index("date")
    assert_causal(lambda table: table["close"].rolling(5).mean(), bars)
    with pytest.raises(LookAheadError):
        assert_causal(lambda table: table["close"].shift(-1), bars)


@pytest.mark.parametrize(
    "column",
    [
        ["2031-01-31"] * 60,
        ["31.01.2031"] * 30 + ["01.02.2031"] * 30,
        [date(2031, 6, 20), date(2031, 3, 21)] * 30,
    ],
    ids=["one day", "end of a month", "up and down"],
)
def test_a_column_that_only_seems_to_run_backwards_is_accepted(column: list[Any]) -> None:
    """Read with the month first, "01.02.2031" would come before "31.01.2031"."""
    bars = BARS.assign(other=column)
    assert date_columns(bars) == ["date", "other"]
    assert_causal(lambda table: table["close"].rolling(5).mean(), bars)
