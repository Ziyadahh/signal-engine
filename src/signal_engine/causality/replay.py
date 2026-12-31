"""Run a function again with a different future and see whether the past moves.

Problem: an indicator that knows tomorrow's price looks brilliant in a test and is worthless on
a real day. The leak is often a single word (a centred window, a back-fill, a mean over all
rows), and reading the code does not find it reliably. This is a metamorphic test: you do not
have to know the right value, only that later rows must not change it.

Lesson: the first version only cut the later rows off. Another AI session, which had not written
it, planted a signal that is made from today's close and traded on the same day. The detector
stayed silent, because such a signal looks the same with and without tomorrow. Since then the
later rows are changed as well, and ``lag`` says from which row on. Other leaks stayed hidden,
because the data had no gap and no crash. So a function that passes is run again on data with
such days (see ``changes``).

Limits: no test proves that there is no leak. What was fitted outside the function is out of
reach, like a scaler, a model or the best window that has seen all rows: fit it inside. So is a
leak through a second table, a file, a clock or a list of names that was made later. A *position*
that uses the close of its own day passes with ``lag=0``: check positions with ``lag=1``. Whether
an indicator has settled after its first rows is another question, and it is not asked here.

False alarms: some honest functions look like leaks. The last trading day of the month, when it is
read from the rows, moves with the rows after it: take such dates from a calendar. A position
that is bought at today's open uses a number of its own row: move the open into the row before.
When several assets stand under each other, a later row can be the same day: put each asset into
a column.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from typing import Any, TypeVar

import numpy as np
import numpy.typing as npt
import pandas as pd

from signal_engine.causality.changes import number_columns, other_futures, with_rare_day
from signal_engine.causality.compare import Difference, as_frame, first_difference, rows_up_to
from signal_engine.causality.dates import (
    date_columns,
    has_a_second_date,
    out_of_order,
    share_a_date,
)
from signal_engine.causality.report import (
    Change,
    Failure,
    Leak,
    LookAheadError,
    Planted,
    RareDay,
    Report,
)

Data = TypeVar("Data", pd.Series, pd.DataFrame, npt.NDArray[Any])
Result = pd.Series | pd.DataFrame | npt.NDArray[Any]
"""What a function returns: one row for each row of the data, or fewer when they have labels."""

_RARE_DAY_FROM_THE_END = 8  # so that a gap of three rows still has rows after it to change
_ROWS_AROUND = (-21, -13, -8, -5, -3, -2, -1, 0, 1, 2, 3)  # the ones checked around a rare day
_ALL_RARE_DAYS = "gaps, wrong prices and crashes"
_ASSETS_UNDER_EACH_OTHER = (
    "some rows have the same date; if they are different assets, put each asset into a column"
)


def assert_causal(
    function: Callable[[Data], Result],
    data: Data,
    *,
    lag: int = 0,
    min_rows: int = 1,
    rows: Iterable[int] | None = None,
    rare_days: bool = True,
    rtol: float = 1e-9,
    atol: float = 1e-12,
) -> None:
    """Raise LookAheadError when an old value of ``function(data)`` depends on later rows.

    One line in a test is enough::

        assert_causal(my_indicator, prices)         # a value may use its own row
        assert_causal(my_positions, prices, lag=1)  # a position may only use the rows before

    The arguments are explained at ``find_leaks``.
    """
    report = find_leaks(
        function,
        data,
        lag=lag,
        min_rows=min_rows,
        rows=rows,
        rare_days=rare_days,
        rtol=rtol,
        atol=atol,
    )
    if not report.ok:
        raise LookAheadError(report)


def find_leaks(
    function: Callable[[Data], Result],
    data: Data,
    *,
    lag: int = 0,
    min_rows: int = 1,
    rows: Iterable[int] | None = None,
    rare_days: bool = True,
    rtol: float = 1e-9,
    atol: float = 1e-12,
) -> Report:
    """Change the rows after each row in turn, and report the old values that moved.

    The function runs up to four times for each row: with the later rows cut off, raised,
    lowered and swapped. When several old values move at once, the report names the earliest.

    ``data``: a Series, a DataFrame or an array with one row per point in time, oldest first. A
    few hundred rows are enough. The dates may be the index or a column, and they stay as they
    are. Seconds since 1970 are numbers like any other here, so turn them into dates first.

    ``lag``: how many rows must pass before a value may be used. 0 is for an indicator: its
    value may use its own row. 1 is for a position that is held during a row: it may only use
    the rows before.

    ``min_rows``: the function never gets fewer rows than this. Leaks inside the first
    ``min_rows`` rows stay unseen.

    ``rows``: the numbers of the rows to check, for long data. A leak on the other rows stays
    unseen, and the report says so.

    ``rare_days``: when no value moved, try again on data with a gap, with a wrong price and with
    a crash, which takes about 130 more runs. Not every function accepts such data. An error
    there is no failure, but the report names what was not tested.

    ``rtol``, ``atol``: the relative and the absolute difference that is still called equal.

    Raises ValueError when the check would prove nothing: the function gives another result each
    time, or its result never changes with the data.
    """
    if lag < 0:
        raise ValueError("lag must be 0 or more")
    given = _read(data)
    table, dates = given.table, given.dates
    replay = _Replay(function, given.hand_over, dates, lag, rtol, atol)
    full = replay.run(table)
    if replay.difference(full, replay.run(table)) is not None:
        raise ValueError(
            "the function gives another result each time for the same data, so it cannot be "
            "checked (random numbers without a fixed seed, or a memory between two calls)"
        )

    first, last = max(min_rows, 1) - 1, len(table) - (2 if lag == 0 else 1)
    checked = _rows_to_check(rows, first, last)
    found = replay.check(table, full, checked)
    if not (found.leaks or found.failures or found.reacted):
        raise ValueError(
            "the result never changed although the data did, so nothing was tested; does the "
            "function use its argument, and not only its dates, and is the data long enough to "
            "give a value?"
        )
    not_tested: list[str] = []
    if not (found.leaks or found.failures):
        if rare_days:
            found.leaks, not_tested = replay.check_rare_days(table, first)
        else:
            not_tested = [f"{_ALL_RARE_DAYS}: left out"]
    if dates:
        names = ", ".join(repr(name) for name in dates)
        not_tested.append(
            f"other dates in {names}: they say when a row was, so they stay as they are"
        )
    if lag > 0 and has_a_second_date(table, dates):
        not_tested.append(
            "whether a position could know every date of its own row: the moment of a high comes "
            "later"
        )
    hints = [_ASSETS_UNDER_EACH_OTHER] if share_a_date(table, dates) else []
    return Report(
        rows_checked=len(checked),
        rows_possible=last - first + 1,
        leaks=tuple(found.leaks),
        failures=tuple(found.failures),
        not_tested=tuple(not_tested),
        lag=lag,
        hints=tuple(hints),
    )


@dataclass
class _Found:
    leaks: list[Leak] = field(default_factory=list)
    failures: list[Failure] = field(default_factory=list)
    reacted: bool = False


@dataclass(frozen=True)
class _Replay:
    """The function, how to hand it the data, and what counts as a difference."""

    function: Callable[[Any], Any]
    hand_over: Callable[[pd.DataFrame], Any]
    dates: list[Any]
    lag: int
    rtol: float
    atol: float

    def run(self, table: pd.DataFrame) -> pd.DataFrame:
        """Run the function on a copy, because it may write into its argument."""
        return as_frame(self.function(self.hand_over(table.copy())), table.index)

    def difference(self, before: pd.DataFrame, after: pd.DataFrame) -> Difference | None:
        return first_difference(before, after, rtol=self.rtol, atol=self.atol)

    def check(self, table: pd.DataFrame, full: pd.DataFrame, rows: Iterable[int]) -> _Found:
        """Change what comes after each of these rows, and compare the result up to the row."""
        found = _Found()
        futures = other_futures(table, self.dates)
        for row in rows:
            newest = table.index[row]
            for change, start, replayed in self._replays(table, futures, row):
                try:
                    result = self.function(self.hand_over(replayed))
                    frame = as_frame(result, replayed.index)
                except Exception as error:  # noqa: BLE001 - any error belongs in the report
                    text = _in_words(error)
                    found.failures.append(Failure(change, start, table.index[start], text))
                    break
                moved = self.difference(rows_up_to(full, newest), rows_up_to(frame, newest))
                if moved is not None:
                    found.leaks.append(self._leak(table.index, change, start, moved))
                    break
                found.reacted = found.reacted or (
                    change is not Change.CUT and self.difference(full, frame) is not None
                )
        return found

    def check_rare_days(self, table: pd.DataFrame, first: int) -> tuple[list[Leak], list[str]]:
        """Plant each rare day, and check the rows around it. ``first`` is the first row allowed.

        Return the leaks, and in words what could not be tested.
        """
        row = len(table) - _RARE_DAY_FROM_THE_END
        if row <= first:
            return [], [f"{_ALL_RARE_DAYS}: too few rows"]
        leaks: list[Leak] = []
        not_tested: list[str] = []
        around = [row + step for step in _ROWS_AROUND if row + step >= first]
        for day in RareDay:
            planted = with_rare_day(table, day, row, self.dates)
            try:
                found = self.check(planted, self.run(planted), around)
            except Exception as error:  # noqa: BLE001 - not every function accepts such data
                not_tested.append(f"{day}: {_in_words(error)}")
                continue
            not_tested += [f"{day}: {failure.error}" for failure in found.failures[:1]]
            where = Planted(day, row, table.index[row])
            leaks += [replace(leak, planted=where) for leak in found.leaks]
        return leaks, not_tested

    def _replays(
        self, table: pd.DataFrame, futures: dict[Change, pd.DataFrame], row: int
    ) -> Iterator[tuple[Change, int, pd.DataFrame]]:
        """Yield the data with all that the value in ``row`` may not know cut off or changed."""
        if row + 1 < len(table):
            yield Change.CUT, row + 1, table.iloc[: row + 1].copy()
        start = max(row + 1 - self.lag, 0)
        for change, other in futures.items():
            changed = pd.concat([table.iloc[:start], other.iloc[start:]])
            yield change, start, changed.set_axis(table.index)

    def _leak(self, index: pd.Index, change: Change, start: int, moved: Difference) -> Leak:
        moved_row = int(index.searchsorted(moved.label, side="right")) - 1
        return Leak(
            change=change,
            changed_from=start,
            changed_from_label=index[start],
            moved_row=moved_row,
            moved_label=moved.label,
            looks_ahead=start - moved_row + self.lag,
            column=moved.column,
            before=moved.before,
            after=moved.after,
        )


def _in_words(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"


@dataclass(frozen=True)
class _Given:
    """The data as a table, and the way back to the type that the function expects."""

    table: pd.DataFrame
    hand_over: Callable[[pd.DataFrame], Any]
    dates: list[Any] = field(default_factory=list)


def _read(data: Any) -> _Given:
    if isinstance(data, pd.DataFrame):
        given = _Given(data, lambda table: table)
    elif isinstance(data, pd.Series):
        given = _Given(
            data.to_frame("value"),
            lambda table: table["value"].rename(data.name),  # type: ignore[call-overload] # any name
        )
    elif isinstance(data, np.ndarray) and data.ndim in (1, 2):
        given = _Given(
            pd.DataFrame(data),
            lambda table: table.to_numpy(copy=True).reshape(len(table), *data.shape[1:]),
        )
    else:
        raise TypeError(
            "data must be a pandas Series, a DataFrame or an array of 1 or 2 dimensions"
        )
    table = given.table
    if isinstance(table.index, pd.MultiIndex):
        raise ValueError("data must have one row per point in time: put each asset into a column")
    if not (table.index.is_unique and table.index.is_monotonic_increasing):
        raise ValueError("the rows of the data must be sorted, oldest first, and must not repeat")
    if not table.columns.is_unique:
        raise ValueError("the columns of the data must have different names")
    for name in out_of_order(table):
        raise ValueError(
            f"the rows of the data must be sorted, oldest first, but the dates in {name!r} go "
            "back. If the newest row comes first, turn them around with "
            "data[::-1].reset_index(drop=True). If there are several assets under each other, sort "
            "them by date, or put each asset into a column"
        )
    dates = date_columns(table)
    numbers = table.astype(dict.fromkeys(number_columns(table, dates), float))
    return replace(given, table=numbers, dates=dates)


def _rows_to_check(rows: Iterable[int] | None, first: int, last: int) -> list[int]:
    checked = list(range(first, last + 1)) if rows is None else sorted(set(rows))
    if not checked:
        raise ValueError("there is no row to check: give more data, or a smaller min_rows")
    if checked[0] < first or checked[-1] > last:
        raise ValueError(f"rows must lie between {first} and {last} for this data")
    return checked
