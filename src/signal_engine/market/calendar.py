"""Is the New York stock exchange open on this day? Ask twice, and stop when the answers differ.

Problem: a program that takes a trading day for a holiday does nothing, and "nothing" looks
exactly like a real holiday. No order fails and no alarm rings.

Lesson: a program asked about the date of its own machine and not of New York, so it skipped
trading days without an error. That is why a date here is always the date in New York, and why a
"closed" that only one source knows is an error. An earlier version of this calendar also kept
the list of the provider for as long as it ran, and never heard of a closing that was added
later. Now it keeps the list for one day.

Limits: it knows the days and the hours of the regular session, not the trading before and after
it. It does not know why a provider is wrong. Without a provider an unplanned closing stays
unnoticed.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import date, datetime, time, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from signal_engine.market.holidays import closings, early_closes

NEW_YORK = ZoneInfo("America/New_York")
_OPENS, _CLOSES, _CLOSES_EARLY = time(9, 30), time(16, 0), time(13, 0)

FetchSessions = Callable[[date, date], Collection[date]]
"""Returns each day on which a provider has the exchange open, from the first to the last date.

The days are plain dates. A moment or a text is refused.
"""


class CalendarConflictError(Exception):
    """The provider and the rules disagree about a day. A person has to look."""


class Hours(NamedTuple):
    """The regular session of one day, in New York time."""

    opens: datetime
    closes: datetime


def new_york_date(moment: datetime) -> date:
    """Return the date in New York at this moment. The moment needs a time zone."""
    if moment.tzinfo is None:
        raise ValueError("a time without a time zone can be on two different days in New York")
    return moment.astimezone(NEW_YORK).date()


class ExchangeCalendar:
    """The trading days of the New York exchanges, by rule, and checked with a provider if given."""

    def __init__(
        self,
        fetch_sessions: FetchSessions | None = None,
        *,
        also_closed: Collection[date] = (),
        now: Callable[[], datetime] = lambda: datetime.now(NEW_YORK),
    ) -> None:
        """Use the rules, and compare each answer with the provider when there is one.

        ``also_closed`` holds unplanned closings that a person has confirmed.

        ``now`` is the clock. When a new day has begun in New York, the provider is asked again,
        because it may have added a closing.
        """
        self._fetch_sessions = fetch_sessions
        self._also_closed = frozenset(also_closed)
        self._now = now
        self._listed: dict[int, frozenset[date]] = {}
        self._listed_on: date | None = None

    def is_session(self, day: date) -> bool:
        """Return True when the exchange is open on this day, also if it is a short one."""
        return self.why_closed(day) is None

    def why_closed(self, day: date) -> str | None:
        """Return why the exchange is closed on this day, or None when it is open.

        Raises CalendarConflictError when the provider says something else. The list of the
        provider is then forgotten, so the next question asks again. An error of the provider is
        passed on.
        """
        if isinstance(day, datetime):
            raise TypeError("give a date; new_york_date() finds the right one for a moment")
        reason = self._by_rule(day)
        if self._fetch_sessions is not None:
            today = new_york_date(self._now())
            if today != self._listed_on:
                self._listed_on, self._listed = today, {}
            if day.year not in self._listed:
                whole_year = date(day.year, 1, 1), date(day.year, 12, 31)
                self._listed[day.year] = _only_dates(self._fetch_sessions(*whole_year))
            if (day in self._listed[day.year]) != (reason is None):
                del self._listed[day.year]
                raise CalendarConflictError(self._describe_conflict(day, reason))
        return reason

    def hours(self, day: date) -> Hours:
        """Return when the regular session of this day begins and ends."""
        reason = self.why_closed(day)
        if reason is not None:
            raise ValueError(f"there is no session on {day}: {reason}")
        closes = _CLOSES_EARLY if day in early_closes(day.year) else _CLOSES
        return Hours(
            datetime.combine(day, _OPENS, NEW_YORK), datetime.combine(day, closes, NEW_YORK)
        )

    def next_session(self, day: date) -> date:
        """Return the first trading day after this day."""
        following = day + timedelta(days=1)
        while not self.is_session(following):
            following += timedelta(days=1)
        return following

    def _by_rule(self, day: date) -> str | None:
        if day.weekday() > 4:
            return "weekend"
        if day in self._also_closed:
            return "unplanned closing"
        return closings(day.year).get(day)

    @staticmethod
    def _describe_conflict(day: date, reason: str | None) -> str:
        if reason is not None:
            return f"the provider lists {day} as a trading day, but by rule it is closed: {reason}"
        return (
            f"the provider does not list {day} as a trading day, but by rule it is one. Either its "
            "list is incomplete, or the exchange is closed without a plan: then add the day to "
            "also_closed"
        )


def _only_dates(listed: Collection[date]) -> frozenset[date]:
    """Refuse moments and texts. They never equal a date, so every day would look closed."""
    days = frozenset(listed)
    for day in days:
        if isinstance(day, datetime) or not isinstance(day, date):
            raise TypeError(f"the provider has to list dates, and one of them is {day!r}")
    return days
