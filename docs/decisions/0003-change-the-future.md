# 3. Change the future, do not only cut it off

## Problem

The usual test for look-ahead runs an indicator on shortened data and checks that the old values
stay the same. The command
[lookahead-analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/) of freqtrade does
this for its own strategies. A position that is made from today's close and traded on the same
day passes such a test, because it looks the same with and without tomorrow. The first version
of the detector worked that way, and a planted signal of this kind went through.

Other leaks show only on certain days. A back-fill does nothing on data without a gap, and a
filter that asks the next day whether a price was wrong does nothing while all prices are right.

## Choice

`find_leaks` runs the function up to four more times for every row: with the later rows cut
off, raised, lowered, and swapped for random rows of the same data. `lag` says where "later"
begins: 0 for an indicator, which may use its own row, and 1 for a position, which may only use
the rows before. You do not have to know the right value, only that later rows must not change
an old one. That makes it a metamorphic test, an idea of
[Chen, Cheung and Yiu](https://arxiv.org/abs/2002.12543) from 1998.

The swap exists because raising and lowering keep the shape of a bar, and a leak of the kind
"high minus low, divided by close" survives both.

What says when a row was stays in its place. That is the index, and also a column of dates, the
way `pandas.read_csv` returns them. The swap used to take such a column along, and then honest
functions failed, because pandas wants dates in order. Texts, and numbers such as 20310103, count
as dates when all of them can be read as dates and stand in order. Seconds since 1970 do not
count: turn them into dates first. A column of times stays in its place where a day has several
rows. With one row for each day it is something that happened, such as the time of the high, and
it is swapped like all the rest.

A table whose dates go back is refused, because its later rows can be the past.

When no value moved, the same is done around three rare days that are planted into the data: a
gap, a wrong price and a crash. Not every function accepts such data. An error there is no
failure, but the report names it. And a clean report says what it does not cover.

The detector also refuses to give a verdict that would prove nothing: for a function that gives
another result each time, and for one whose result never changes with the data.

## Cost

- About four runs of the function for each row, and about 130 for the rare days. A few hundred
  rows are fine. Long data needs `rows=`, and then the report says that a leak on the other rows
  would stay unseen.
- A tolerance is needed, because the same sum in another order differs in its last digits. A
  leak below the tolerance passes.
- Some honest functions look like leaks: the last trading day of the month, when it is read from
  the rows, a purchase at today's open, and a comparison of assets that stand under each other.
  [The page about the detector](../detector.md#when-it-accuses-an-honest-function) says what to do.
- Dates never change. So a position that uses a date of its own row passes, also when nobody could
  know it before, and a look at the date of a later row shows only when the rows are cut off. A
  clean report names the columns that were left alone.
- Out of reach: what was fitted outside the function, such as a scaler or the best window, and a
  leak through a second table, a file, a clock, or a list of names that was made later.

## What would change our mind

A leak that passes all of this. Then another change is added, as the swap and the rare days
were. And a way to prove from the source of pandas code that it cannot look ahead. We know none.

## Where to see it

[`causality/replay.py`](../../src/signal_engine/causality/replay.py),
[`causality/changes.py`](../../src/signal_engine/causality/changes.py),
[`causality/dates.py`](../../src/signal_engine/causality/dates.py) (what stays in its place),
[`causality/planted.py`](../../src/signal_engine/causality/planted.py) (five leaks that every
check has to catch), [`tests/causality/test_replay.py`](../../tests/causality/test_replay.py),
[`tests/causality/test_dates.py`](../../tests/causality/test_dates.py).
