"""Is a wrong "closed" an error, and is the date always the one in New York?"""

from __future__ import annotations

from collections.abc import Collection
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from signal_engine.market import (
    NEW_YORK,
    CalendarConflictError,
    ExchangeCalendar,
    new_york_date,
)

MONDAY = date(2027, 3, 15)
GOOD_FRIDAY = date(2027, 3, 26)


class MadeUpProvider:
    """Lists the trading days of the rules, with changes, and remembers what it was asked."""

    def __init__(self, *, without: Collection[date] = (), extra: Collection[date] = ()) -> None:
        self.without = set(without)
        self.extra = set(extra)
        self.asked: list[tuple[date, date]] = []

    def __call__(self, first: date, last: date) -> set[date]:
        self.asked.append((first, last))
        rules = ExchangeCalendar()
        every_day = [first + timedelta(days=count) for count in range((last - first).days + 1)]
        return {day for day in every_day if rules.is_session(day)} - self.without | self.extra


@pytest.mark.parametrize(
    ("day", "reason"),
    [
        (MONDAY, None),
        (GOOD_FRIDAY, "Good Friday"),
        (date(2027, 3, 27), "weekend"),
        (date(2027, 3, 28), "weekend"),
    ],
)
def test_the_rules_alone_give_the_reason(day: date, reason: str | None) -> None:
    calendar = ExchangeCalendar()
    assert calendar.why_closed(day) == reason
    assert calendar.is_session(day) is (reason is None)


def test_a_provider_that_agrees_is_asked_once_for_each_year() -> None:
    provider = MadeUpProvider()
    calendar = ExchangeCalendar(provider, now=lambda: datetime(2027, 3, 15, 12, tzinfo=NEW_YORK))
    assert calendar.is_session(MONDAY)
    assert not calendar.is_session(GOOD_FRIDAY)
    assert calendar.is_session(date(2028, 1, 3))
    assert provider.asked == [
        (date(2027, 1, 1), date(2027, 12, 31)),
        (date(2028, 1, 1), date(2028, 12, 31)),
    ]


def test_the_list_is_asked_for_again_when_a_new_day_begins_in_new_york() -> None:
    """A provider may add a closing later, and a program can run for many days."""
    moment = datetime(2027, 3, 15, 12, 0, tzinfo=NEW_YORK)
    provider = MadeUpProvider()
    calendar = ExchangeCalendar(provider, now=lambda: moment)
    wednesday = date(2027, 3, 17)
    assert calendar.is_session(wednesday)

    provider.without.add(wednesday)
    moment = datetime(2027, 3, 16, 3, 59, tzinfo=UTC)  # one minute to midnight in New York
    assert calendar.is_session(wednesday)
    assert len(provider.asked) == 1

    moment = datetime(2027, 3, 16, 4, 0, tzinfo=UTC)
    with pytest.raises(CalendarConflictError, match="does not list 2027-03-17"):
        calendar.is_session(wednesday)


def test_a_clock_without_a_time_zone_is_refused() -> None:
    calendar = ExchangeCalendar(MadeUpProvider(), now=lambda: datetime(2027, 3, 15, 12, 0))  # noqa: DTZ001
    with pytest.raises(ValueError, match="without a time zone"):
        calendar.is_session(MONDAY)


def test_a_list_that_is_cut_off_is_an_error_and_not_a_holiday() -> None:
    first_page = [date(2027, 1, 4), date(2027, 1, 5)]
    calendar = ExchangeCalendar(lambda *_: first_page)
    assert calendar.is_session(date(2027, 1, 5))
    with pytest.raises(CalendarConflictError, match="its list is incomplete"):
        calendar.is_session(MONDAY)


def test_an_empty_list_is_an_error_and_not_a_year_of_holidays() -> None:
    with pytest.raises(CalendarConflictError):
        ExchangeCalendar(lambda *_: []).is_session(MONDAY)


@pytest.mark.parametrize(
    "listed",
    [datetime(2027, 3, 15, tzinfo=NEW_YORK), "2027-03-15", None],
    ids=["a moment", "a text", "nothing"],
)
def test_a_list_of_something_else_than_dates_is_named_as_such(listed: Any) -> None:
    """A moment never equals a date, so every trading day would look like a conflict."""
    calendar = ExchangeCalendar(lambda *_: [listed])
    with pytest.raises(TypeError, match="the provider has to list dates"):
        calendar.is_session(MONDAY)


def test_a_list_that_can_be_read_only_once_is_enough() -> None:
    calendar = ExchangeCalendar(lambda first, last: iter(sorted(MadeUpProvider()(first, last))))  # type: ignore[arg-type, return-value]
    assert calendar.is_session(date(2027, 12, 1))
    assert calendar.is_session(MONDAY)


def test_a_trading_day_on_a_holiday_is_an_error_too() -> None:
    calendar = ExchangeCalendar(MadeUpProvider(extra=[GOOD_FRIDAY]))
    with pytest.raises(CalendarConflictError, match="by rule it is closed: Good Friday"):
        calendar.is_session(GOOD_FRIDAY)


def test_after_a_conflict_the_provider_is_asked_again() -> None:
    provider = MadeUpProvider(without=[MONDAY])
    calendar = ExchangeCalendar(provider)
    with pytest.raises(CalendarConflictError):
        calendar.is_session(MONDAY)
    provider.without.clear()
    assert calendar.is_session(MONDAY)
    assert len(provider.asked) == 2


def test_only_the_day_in_question_is_compared() -> None:
    calendar = ExchangeCalendar(MadeUpProvider(without=[date(2027, 12, 1)]))
    assert calendar.is_session(MONDAY)


def test_an_unplanned_closing_can_be_confirmed() -> None:
    provider = MadeUpProvider(without=[MONDAY])
    calendar = ExchangeCalendar(provider, also_closed=[MONDAY])
    assert calendar.why_closed(MONDAY) == "unplanned closing"


def test_an_error_of_the_provider_is_passed_on() -> None:
    def no_answer(*_: date) -> list[date]:
        raise ConnectionError("no answer")

    with pytest.raises(ConnectionError):
        ExchangeCalendar(no_answer).is_session(MONDAY)


@pytest.mark.parametrize(
    ("day", "opens", "closes"),
    [
        (date(2027, 11, 24), "2027-11-24T09:30:00-05:00", "2027-11-24T16:00:00-05:00"),
        (date(2027, 11, 26), "2027-11-26T09:30:00-05:00", "2027-11-26T13:00:00-05:00"),
        (MONDAY, "2027-03-15T09:30:00-04:00", "2027-03-15T16:00:00-04:00"),
    ],
    ids=["winter", "short day", "summer time"],
)
def test_the_hours_know_short_days_and_summer_time(day: date, opens: str, closes: str) -> None:
    hours = ExchangeCalendar().hours(day)
    assert (hours.opens.isoformat(), hours.closes.isoformat()) == (opens, closes)


def test_a_holiday_has_no_hours() -> None:
    with pytest.raises(ValueError, match="no session on 2027-03-26: Good Friday"):
        ExchangeCalendar().hours(GOOD_FRIDAY)


@pytest.mark.parametrize(
    ("day", "following"),
    [
        (MONDAY, date(2027, 3, 16)),
        (date(2027, 3, 25), date(2027, 3, 29)),
        (date(2027, 12, 23), date(2027, 12, 27)),
        (date(2027, 12, 31), date(2028, 1, 3)),
    ],
    ids=["ordinary day", "Easter", "Christmas", "New Year"],
)
def test_the_next_trading_day_skips_holidays(day: date, following: date) -> None:
    assert ExchangeCalendar(MadeUpProvider()).next_session(day) == following


@pytest.mark.parametrize(
    ("moment", "in_new_york"),
    [
        (datetime(2027, 3, 13, 9, 0, tzinfo=ZoneInfo("Australia/Sydney")), date(2027, 3, 12)),
        (datetime(2027, 3, 14, 20, 0, tzinfo=ZoneInfo("Pacific/Honolulu")), MONDAY),
    ],
    ids=["Sydney", "Honolulu"],
)
def test_the_date_is_the_one_in_new_york(moment: datetime, in_new_york: date) -> None:
    """A program asked about the date of its own machine and not of New York.

    So it skipped trading days without an error.
    """
    calendar = ExchangeCalendar()
    assert not calendar.is_session(moment.date())
    assert new_york_date(moment) == in_new_york
    assert calendar.is_session(in_new_york)


def test_a_moment_without_a_time_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="without a time zone"):
        new_york_date(datetime(2027, 3, 13, 9, 0, tzinfo=NEW_YORK).replace(tzinfo=None))


def test_a_moment_is_not_a_date() -> None:
    """A moment never equals a date, so a holiday would look like a trading day."""
    with pytest.raises(TypeError, match="give a date"):
        ExchangeCalendar().is_session(datetime(2027, 3, 26, 12, 0, tzinfo=NEW_YORK))
