"""Do the rules give the same days as the published lists of the exchange?

The lists are taken from the yearly announcements "Holiday and Early Closings Calendar" of the
NYSE Group, and those for 2028 and 2029 from the web page of the exchange. The list for 2013 is
a table of that time which names the exchanges as its source. The two days of mourning, in
December 2018 and in January 2025, were announced on their own.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from dateutil.easter import easter

from signal_engine.market import FIRST_YEAR, closings, early_closes

PUBLISHED_CLOSINGS = {
    2013: "01-01 01-21 02-18 03-29 05-27 07-04 09-02 11-28 12-25",
    2014: "01-01 01-20 02-17 04-18 05-26 07-04 09-01 11-27 12-25",
    2015: "01-01 01-19 02-16 04-03 05-25 07-03 09-07 11-26 12-25",
    2016: "01-01 01-18 02-15 03-25 05-30 07-04 09-05 11-24 12-26",
    2017: "01-02 01-16 02-20 04-14 05-29 07-04 09-04 11-23 12-25",
    2018: "01-01 01-15 02-19 03-30 05-28 07-04 09-03 11-22 12-05 12-25",
    2019: "01-01 01-21 02-18 04-19 05-27 07-04 09-02 11-28 12-25",
    2020: "01-01 01-20 02-17 04-10 05-25 07-03 09-07 11-26 12-25",
    2021: "01-01 01-18 02-15 04-02 05-31 07-05 09-06 11-25 12-24",
    2022: "01-17 02-21 04-15 05-30 06-20 07-04 09-05 11-24 12-26",
    2023: "01-02 01-16 02-20 04-07 05-29 06-19 07-04 09-04 11-23 12-25",
    2024: "01-01 01-15 02-19 03-29 05-27 06-19 07-04 09-02 11-28 12-25",
    2025: "01-01 01-09 01-20 02-17 04-18 05-26 06-19 07-04 09-01 11-27 12-25",
    2026: "01-01 01-19 02-16 04-03 05-25 06-19 07-03 09-07 11-26 12-25",
    2027: "01-01 01-18 02-15 03-26 05-31 06-18 07-05 09-06 11-25 12-24",
    2028: "01-17 02-21 04-14 05-29 06-19 07-04 09-04 11-23 12-25",
    2029: "01-01 01-15 02-19 03-30 05-28 06-19 07-04 09-03 11-22 12-25",
}
PUBLISHED_EARLY_CLOSES = {
    2013: "07-03 11-29 12-24",
    2014: "07-03 11-28 12-24",
    2015: "11-27 12-24",
    2016: "11-25",
    2017: "07-03 11-24",
    2018: "07-03 11-23 12-24",
    2019: "07-03 11-29 12-24",
    2020: "11-27 12-24",
    2021: "11-26",
    2022: "11-25",
    2023: "07-03 11-24",
    2024: "07-03 11-29 12-24",
    2025: "07-03 11-28 12-24",
    2026: "11-27 12-24",
    2027: "11-26",
    2028: "07-03 11-24",
    2029: "07-03 11-23 12-24",
}
YEARS = range(FIRST_YEAR, 2500)


def days(year: int, listed: str) -> list[date]:
    return [date.fromisoformat(f"{year}-{day}") for day in listed.split()]


@pytest.mark.parametrize("year", PUBLISHED_CLOSINGS)
def test_the_closings_match_the_published_list(year: int) -> None:
    assert list(closings(year)) == days(year, PUBLISHED_CLOSINGS[year])


@pytest.mark.parametrize("year", PUBLISHED_EARLY_CLOSES)
def test_the_short_days_match_the_published_list(year: int) -> None:
    assert list(early_closes(year)) == days(year, PUBLISHED_EARLY_CLOSES[year])


def test_new_years_day_on_a_saturday_is_not_kept_on_the_friday_before() -> None:
    assert date(2022, 1, 1).weekday() == 5
    assert date(2021, 12, 31) not in closings(2021)
    assert date(2022, 1, 3) not in closings(2022)


def test_juneteenth_is_kept_since_2022() -> None:
    assert closings(2022)[date(2022, 6, 20)] == "Juneteenth"
    assert "Juneteenth" not in closings(2021).values()


def test_every_year_since_the_first_one_was_compared_with_a_list() -> None:
    assert min(PUBLISHED_CLOSINGS) == min(PUBLISHED_EARLY_CLOSES) == FIRST_YEAR
    assert closings(2018)[date(2018, 12, 5)] == "day of mourning"


def test_good_friday_is_two_days_before_easter() -> None:
    for year in YEARS:
        assert closings(year)[easter(year) - timedelta(days=2)] == "Good Friday"


def test_closings_and_short_days_are_weekdays_and_never_the_same_day() -> None:
    for year in YEARS:
        closed, short = closings(year), early_closes(year)
        assert all(day.weekday() < 5 for day in [*closed, *short])
        assert not closed.keys() & short.keys()
        assert all(day.year == year for day in [*closed, *short])


@pytest.mark.parametrize("function", [closings, early_closes])
def test_years_before_the_rules_are_refused(function: object) -> None:
    assert callable(function)
    with pytest.raises(ValueError, match="only known from 2013 on"):
        function(FIRST_YEAR - 1)
