"""Work out on which days the New York stock exchanges are closed or close early.

Problem: a typed list of holidays ends one day, and the program that uses it goes on. The rules
behind the list do not end.

One of them has an exception that is easy to miss. A holiday on a Saturday is kept on the Friday
before, but when New Year's Day is a Saturday the exchanges stay open on Friday, because it is
the last day of the year. The calendar of federal holidays closes on that day.

Limits: only from 2013 on; before, the short day before Independence Day followed another rule.
An unplanned closing (a storm, a day of mourning) is not in the rules. The two since 2013 are
listed below, and the next one is a case for the check in ``calendar``.
"""

from __future__ import annotations

from datetime import date, timedelta

FIRST_YEAR = 2013

_MONDAY, _THURSDAY, _SATURDAY, _SUNDAY = 0, 3, 5, 6
_ONE_DAY = timedelta(days=1)
_DAYS_OF_MOURNING = (date(2018, 12, 5), date(2025, 1, 9))


def closings(year: int) -> dict[date, str]:
    """Return the weekdays of a year on which the exchanges stay closed, with the reason."""
    _require_known(year)
    days = {
        _nth(year, 1, _MONDAY, 3): "Martin Luther King Jr. Day",
        _nth(year, 2, _MONDAY, 3): "Washington's Birthday",
        _easter(year) - 2 * _ONE_DAY: "Good Friday",
        _nth(year, 6, _MONDAY, 1) - 7 * _ONE_DAY: "Memorial Day",
        _kept_on(date(year, 7, 4)): "Independence Day",
        _nth(year, 9, _MONDAY, 1): "Labor Day",
        _nth(year, 11, _THURSDAY, 4): "Thanksgiving Day",
        _kept_on(date(year, 12, 25)): "Christmas Day",
    }
    if date(year, 1, 1).weekday() != _SATURDAY:
        days[_kept_on(date(year, 1, 1))] = "New Year's Day"
    if year >= 2022:
        days[_kept_on(date(year, 6, 19))] = "Juneteenth"
    days |= {day: "day of mourning" for day in _DAYS_OF_MOURNING if day.year == year}
    return dict(sorted(days.items()))


def early_closes(year: int) -> dict[date, str]:
    """Return the days of a year on which the exchanges close at 13:00, with the reason."""
    _require_known(year)
    eves = {
        date(year, 7, 3): "day before Independence Day",
        date(year, 12, 24): "Christmas Eve",
    }
    # On a Friday the exchanges are closed all day, because the holiday falls on Saturday.
    days = {day: reason for day, reason in eves.items() if day.weekday() <= _THURSDAY}
    days[_nth(year, 11, _THURSDAY, 4) + _ONE_DAY] = "day after Thanksgiving"
    return dict(sorted(days.items()))


def _require_known(year: int) -> None:
    if year < FIRST_YEAR:
        raise ValueError(f"the rules are only known from {FIRST_YEAR} on, not for {year}")


def _nth(year: int, month: int, weekday: int, count: int) -> date:
    """Return, for example, the third Monday of a month."""
    first = date(year, month, 1)
    return first + ((weekday - first.weekday()) % 7 + 7 * (count - 1)) * _ONE_DAY


def _kept_on(day: date) -> date:
    """Return the weekday on which a holiday with a fixed date is kept."""
    if day.weekday() == _SATURDAY:
        return day - _ONE_DAY
    if day.weekday() == _SUNDAY:
        return day + _ONE_DAY
    return day


def _easter(year: int) -> date:
    """Return Easter Sunday, by the method known as "anonymous Gregorian"."""
    golden = year % 19
    century, rest = divmod(year, 100)
    moon = (19 * golden + century - century // 4 - (8 * century + 13) // 25 + 15) % 30
    sunday = (32 + 2 * (century % 4) + 2 * (rest // 4) - moon - rest % 4) % 7
    correction = (golden + 11 * moon + 22 * sunday) // 451
    month, day = divmod(moon + sunday - 7 * correction + 114, 31)
    return date(year, month, day + 1)
