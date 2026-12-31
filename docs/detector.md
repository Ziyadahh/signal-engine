# The look-ahead detector

An indicator that knows tomorrow's price looks brilliant in a test and is worthless on a real day.
The leak is often a single word: a centred window, a back-fill, a mean over all rows. Reading the
code does not find it reliably.

`signal_engine.causality` runs the function again with another future, and looks whether the past
moves. You do not have to know the right value, only that later rows must not change it.

## See it catch a leak

```sh
git clone https://github.com/Ziyadahh/signal-engine.git
cd signal-engine
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
python examples/planted_leak.py
```

```text
750 days of random prices. On average no strategy earns anything here.

1. The shiny result
   100 became 387

2. The detector: assert_causal(shiny_positions, prices, lag=1)
   The function looks ahead: an old value moved when only later rows were different.
     what changed the rows from 2031-01-14 (row 9) on were lowered
     what moved   'close' at 2031-01-14 (row 9): True became False
     how often    with 741 of 750 starting points
     how far      1 row too early
     checked      750 of 750 rows were checked

3. The honest result, after one shift: assert_causal(honest_positions, prices, lag=1)
   The detector has nothing to say.
   100 became 82
```

The picture at the top of the [README](../README.md) is this output, [drawn by a
script](assets/README.md). A test compares both with what the example prints today.

## What the check does

You hand over a function and data: a Series, a table or an array with one row for each point in
time, oldest first. Several assets go into several columns.

1. The function runs twice on the same data. If the results differ, nothing can be compared, and
   the check ends with an error. Random numbers without a fixed seed do that.
2. For each row, the later rows are changed: cut off, raised, lowered, and swapped for other rows
   of the same data. Each time the function runs again, and no value up to that row may move.
3. When none moved, a day that is rare in real data is planted into it, and the rows around that
   day are checked in the same way. There are three such days: a gap of three rows, one price that
   is far too high, and a deep fall that stays.

A function whose result never changes with the data is refused as well: nothing would be tested.

Dates never change, neither in the index nor in a column, because many functions need them in
order. Texts such as `2031-01-03` and numbers such as 20310103 count as dates too, as long as all
of them are dates and stand in order. A time of the day counts only where a day has several rows. A
clean report names the columns that it left alone. A table whose dates go back is refused, because
its later rows could be the past. That is so when the newest row comes first, and when several
assets stand under each other, one asset after the other.

This is about four runs for each row and about 130 for the rare days, so a few hundred rows are
enough. For long data name the rows to check with `rows=`. The report then says that a leak on the
other rows would stay unseen. All arguments are explained at `find_leaks` in
[replay.py](../src/signal_engine/causality/replay.py).

## Indicator or position: `lag`

`lag` says how many rows must pass before a value may be used.

- `lag=0`, the default, is for an indicator. Its value may use its own row.
- `lag=1` is for a position. What you hold during a row may depend only on the rows before it,
  because in the morning nobody knows the close of the day. The row itself is then changed as well.

The first version of the detector only cut the later rows off. A signal that is made from today's
close and traded on the same day went through, because it looks the same with and without tomorrow.
[Decision 3](decisions/0003-change-the-future.md) tells what followed from that and what it costs.

## In a test

`assert_causal(my_indicator, prices)` says nothing when all is well. Otherwise it raises a
`LookAheadError` with the report as its text. `find_leaks` takes the same arguments and returns the
report: ask it for `.ok`, or print it.

| Line of the report | What it tells you |
| --- | --- |
| what changed | From which row on the data was different, and in which way |
| what moved | The oldest value that moved, before and after |
| how often | For how many of the checked rows it happened |
| how far | How many rows too early something was known. This is the best clue. One row is a missing shift, half a window is a centred average, and everything up to the last row is a mean or a scale over all rows |
| planted | The rare day that it took, because your own data does not show this leak |
| the error | What the function said when it failed on changed data |
| a hint | What to try first when you think that the function is honest |
| not tested | A rare day that could not be tried, and why: the function may not accept it. And the columns with dates, because they never change |
| not covered | What no change of the data can show, see the next section |

## What a clean result does not cover

- **Anything that was fitted outside the function.** A scaler, a model or the best window that has
  seen all rows is out of reach: fit it inside. So is a second table, a file, a clock or a list of
  names that was made later.
- **A leak that waits for another kind of day.** A back-fill, for example, does nothing until a
  price is missing. That is why the check plants such days, but only the three kinds named above.
  `PLANTED_LEAKS` holds common leaks to put into your own function, so that you see whether your
  data would show them. [A sample](samples.md#does-an-indicator-use-data-from-the-future) does it.
- **A position that was checked with `lag=0`.** It may use the close of its own day then.
- **A date of the own row that nobody knew before.** Dates never change, so a position may use the
  date of its own row, and for the day itself that is right. The moment of the day's high is a date
  as well, and it comes later. The report has a line about it when a row has a second date.
- **A value in the very last row.** No later row is there to move it. An average of 200 rows has its
  only value there when the data has 200 rows. So give clearly more rows than your longest average
  needs.
- **A very small leak.** The same sum in another order differs in its last digits, so a tiny
  difference counts as none (`rtol` and `atol`).

## When it accuses an honest function

**The last trading day of the month**, when it is read from the rows. Whether a day is the last one
depends on the row after it, and that is the row that the check changes. Take such dates from a
calendar. With the one in `signal_engine.market` it is
`calendar.next_session(day).month != day.month`.

**An order at today's open.** The open is known when the order leaves, but it stands in the same
row as the close, and with `lag=1` that row is not allowed. Move the open into the row before:

```python
import numpy as np
import pandas as pd

from signal_engine.causality import assert_causal, find_leaks

rng = np.random.default_rng(0)
close = pd.Series(100 + rng.normal(0, 1, 250).cumsum())
table = pd.DataFrame({"open": close.shift(1) + rng.normal(0, 1, 250), "close": close})


def opens_higher(table: pd.DataFrame) -> pd.Series:
    return table["open"] > table["close"].shift(1)


assert not find_leaks(opens_higher, table, lag=1).ok  # honest, and accused all the same

moved = pd.DataFrame({"next_open": table["open"].shift(-1), "close": table["close"]})


def the_same_rule(table: pd.DataFrame) -> pd.Series:
    return (table["next_open"] > table["close"]).shift(1)


assert_causal(the_same_rule, moved, lag=1)  # passes
```

By moving it you promise that the open is known before the order leaves. The check cannot see at
which price you buy: who waits for the open buys a moment later, and often at another price. Do the
same with everything else in a row that is known in the morning, such as the closing time of a
short day.

**Several assets under each other.** The next row can then be another asset on the same day, so a
rank among the assets of one day looks like a leak. Put each asset into a column, for example with
`table.pivot(index="date", columns="name", values="close")`, and compare the columns.

**A function that returns its whole table**, with the positions in one more column. With `lag=1`
nothing in the result may come from the row itself, and the close of the day does. Return only the
positions.

**Times that are written as other numbers**, such as seconds since 1970, or a year, a month and a
day in three columns. They are raised and lowered like prices. Turn them into dates before the
check.

## When the function fails on short data

The check also runs the function on the first row alone, on the first two, and so on. A function
that needs more than that fails there, and that is no leak. The report then has a hint with the
number for `min_rows=`, the fewest rows that the function gets. A leak inside these first rows stays
unseen.

```python
import numpy as np

from signal_engine.causality import find_leaks

prices = 100 + np.random.default_rng(0).normal(0, 1, 250).cumsum()


def smooth(prices: np.ndarray) -> np.ndarray:
    return np.convolve(prices, np.ones(7) / 7, mode="same")  # for 1 price it gives 7


report = find_leaks(smooth, prices, min_rows=7)  # without it, 1 to 6 prices fail
assert report.looks_ahead == 3  # "same" means centred: half of the window is the future
```

## Read more

[Related work](related_work.md) compares this with the command of freqtrade that has the same aim.
[Planted faults](planted_faults.md) lists what was broken in the detector on purpose, and which
test noticed it.
