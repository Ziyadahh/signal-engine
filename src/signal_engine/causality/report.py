"""Say what a look-ahead test found, in words that lead to the faulty line.

Problem: "assertion failed" does not lead to a line of code. A report needs one example with a
date and two numbers, how often it happened, and how far ahead the function looked. The distance
is the best clue. One row ahead is a missing shift, half a window is a centred average, and
everything up to the last row is a mean or a scale taken over the full data.

Lesson: a clean report used to say "no look-ahead found" and nothing else. Another AI session,
which had not written it, then named several leaks that had passed, and some of them no change of
the data could have shown. Now a clean report also says what it could not try and what it does not
cover.

Limits: the distance is what this data showed. The real one can be longer.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, NoReturn


class Change(StrEnum):
    """What was done to the later rows before the function ran again."""

    CUT = "cut off"
    RAISED = "raised"
    LOWERED = "lowered"
    SWAPPED = "swapped for random rows of the data"


class RareDay(StrEnum):
    """What was planted into the data, because most data does not have it."""

    GAP = "three empty rows"
    WRONG_PRICE = "one row that is far too high"
    CRASH = "a deep fall that stays"


@dataclass(frozen=True)
class Planted:
    """A rare day and the row in which it begins."""

    day: RareDay
    row: int
    label: Any


@dataclass(frozen=True)
class Leak:
    """An old value that moved although only later rows were different.

    ``changed_from`` is the first row that was different. ``moved_row`` is the row of the value
    that moved. ``looks_ahead`` is the number of rows that the value knew too early. ``planted``
    is the rare day that it took to see this leak. Without it the given data showed the leak.
    """

    change: Change
    changed_from: int
    changed_from_label: Any
    moved_row: int
    moved_label: Any
    looks_ahead: int
    column: str
    before: Any
    after: Any
    planted: Planted | None = None


@dataclass(frozen=True)
class Failure:
    """The function raised an error when the later rows were different."""

    change: Change
    changed_from: int
    changed_from_label: Any
    error: str


@dataclass(frozen=True)
class Report:
    """The result of a look-ahead test. Ask ``ok``, or print it.

    ``not_tested`` says in words what could not be tried, and why. ``hints`` say what can make an
    honest function look like a leak.
    """

    rows_checked: int
    rows_possible: int
    leaks: tuple[Leak, ...]
    failures: tuple[Failure, ...]
    not_tested: tuple[str, ...] = ()
    lag: int = 0
    hints: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        """True when no old value moved and the function never failed."""
        return not self.leaks and not self.failures

    @property
    def looks_ahead(self) -> int:
        """The largest number of rows that any value knew too early."""
        return max((leak.looks_ahead for leak in self.leaks), default=0)

    def __bool__(self) -> NoReturn:
        """Refuse a question that can be read both ways: leaks were found, or all is well."""
        raise TypeError("a report is neither true nor false: ask report.ok")

    def __str__(self) -> str:
        """Return the report as text of a few lines."""
        checked = f"{self.rows_checked} of {self.rows_possible} rows were checked"
        if self.rows_checked < self.rows_possible:
            checked += ", so a leak on the other dates would stay unseen"
        lines = []
        if self.leaks:
            lines += self._about_leaks()
        if self.failures:
            lines += self._about_failures()
        if self.ok:
            lines = ["No look-ahead found: the past never moved when the later rows changed."]
        else:
            lines += [f"  a hint       {hint}" for hint in self.hints]
        lines.append(f"  checked      {checked}")
        if self.ok:
            lines += self._what_is_left_open()
        return "\n".join(lines)

    def _about_leaks(self) -> list[str]:
        leak, planted = self.leaks[0], self.leaks[0].planted
        rows = "1 row" if self.looks_ahead == 1 else f"up to {self.looks_ahead} rows"
        often = f"  how often    with {len(self.leaks)} of {self.rows_checked} starting points"
        moved = (
            f"  what moved   {leak.column!r} at {_place(leak.moved_row, leak.moved_label)}: "
            f"{_value(leak.before)} became {_value(leak.after)}"
        )
        far = f"  how far      {rows} too early"
        lines = [
            "The function looks ahead: an old value moved when only later rows were different."
        ]
        if planted is None:
            return [*lines, _what_changed(leak), moved, often, far]
        lines.append(
            f"  planted      {planted.day} at {_place(planted.row, planted.label)}, because your "
            "own rows do not show this leak"
        )
        return [*lines, _what_changed(leak), moved, far]

    def _what_is_left_open(self) -> list[str]:
        lines = [f"  not tested   {what}" for what in self.not_tested]
        lines.append(
            "  not covered  what was fitted outside the function: scalers, models, the best window"
        )
        if self.lag == 0:
            lines.append(
                "  not covered  a position that uses the close of its own row: check it with lag=1"
            )
        return lines

    def _about_failures(self) -> list[str]:
        failure = self.failures[0]
        lines = [
            "The function raised an error when only later rows were different.",
            _what_changed(failure),
            f"  the error    {failure.error}",
            f"  how often    with {len(self.failures)} of {self.rows_checked} starting points",
        ]
        cuts = [failure.changed_from for failure in self.failures if failure.change is Change.CUT]
        if cuts:
            lines.append(
                f"  a hint       it failed on data of up to {max(cuts)} rows; if it needs more "
                f"rows to start, pass min_rows={max(cuts) + 1}"
            )
        if {failure.change for failure in self.failures} & {Change.RAISED, Change.LOWERED}:
            lines.append(
                "  a hint       it failed when every number was raised or lowered; if one of them "
                "is a time, such as seconds since 1970, turn it into a date before the check"
            )
        return lines


class LookAheadError(AssertionError):
    """A function uses rows that it could not have known. The report is in ``report``."""

    def __init__(self, report: Report) -> None:
        super().__init__(str(report))
        self.report = report


def _what_changed(finding: Leak | Failure) -> str:
    place = _place(finding.changed_from, finding.changed_from_label)
    return f"  what changed the rows from {place} on were {finding.change}"


def _place(row: int, label: object) -> str:
    name = str(label).removesuffix(" 00:00:00")
    return f"row {row}" if name == str(row) else f"{name} (row {row})"


def _value(value: object) -> str:
    return f"{value:.6g}" if isinstance(value, float) else str(value)
