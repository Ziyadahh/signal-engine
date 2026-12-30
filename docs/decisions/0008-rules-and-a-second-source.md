# 8. Holiday rules, checked against a second source

## Problem

A typed list of holidays ends one day, and the program that uses it goes on. And a program that
takes a trading day for a holiday does nothing, which looks exactly like a real holiday. A
program asked about the date of its own machine and not of New York, so it skipped trading days
without an error.

## Choice

The closings are worked out by rule: the third Monday, the Friday before Easter, the weekday on
which a fixed date is kept. A test compares the rules with the lists that the exchange has
published.

`ExchangeCalendar` asks a provider as well, when it has one. A day that one source calls closed
and the other open is a `CalendarConflictError`, and never a quiet holiday. The list of the
provider is kept until a new day begins in New York, because a closing may be added later. A
date is always the date in New York, and a time without a time zone is refused.

## Cost

- Rules cannot know an unplanned closing. The two since 2013 are typed in, and the next one
  needs `also_closed` and a person who confirms it.
- Only the regular session of one exchange, and only from 2013 on.
- A provider with a wrong list stops the day, although the rules were right.

## What would change our mind

A change of the rules by the exchange, as when a new holiday came in 2022: then the rules and
the published list in the test are updated together. And a need for other exchanges: then a
maintained calendar library becomes the second source, and the rules stay as small as they are.

## Where to see it

[`market/holidays.py`](../../src/signal_engine/market/holidays.py),
[`market/calendar.py`](../../src/signal_engine/market/calendar.py),
[`tests/market/test_holidays.py`](../../tests/market/test_holidays.py).
