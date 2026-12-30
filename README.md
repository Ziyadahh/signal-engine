# Signal Engine

Small Python modules from a paper-trading system: a look-ahead detector for any pandas function,
an order ledger that never sends twice, an emergency stop, and tests that tell skill from luck.

[![checks](https://github.com/Ziyadahh/signal-engine/actions/workflows/checks.yml/badge.svg)](https://github.com/Ziyadahh/signal-engine/actions/workflows/checks.yml)
[![planted faults](https://github.com/Ziyadahh/signal-engine/actions/workflows/planted-faults.yml/badge.svg)](https://github.com/Ziyadahh/signal-engine/actions/workflows/planted-faults.yml)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img src="docs/assets/hero-light.svg" width="100%" alt="The same random prices twice. With a look-ahead leak 100 becomes 387. The detector fails it on row 9. After one shift 100 becomes 82.">
</picture>

**Paper money only. No claim of profit.**

## Check your own function

Keep the address: the `signal-engine` on PyPI belongs to another project.

```sh
pip install "signal-engine @ git+https://github.com/Ziyadahh/signal-engine"
```

```python
import numpy as np
import pandas as pd

from signal_engine.causality import find_leaks

prices = pd.Series(100 + np.random.default_rng(0).normal(0, 1, 250).cumsum())


def my_positions(prices: pd.Series) -> pd.Series:
    return prices > prices.rolling(10).mean()


print(find_leaks(my_positions, prices, lag=1))
```

```text
The function looks ahead: an old value moved when only later rows were different.
  what changed the rows from row 9 on were raised
  what moved   'value' at row 9: False became True
  how often    with 241 of 250 starting points
  how far      1 row too early
  checked      250 of 250 rows were checked
```

These positions are made from the close of the day on which they are held, and in the morning
nobody knows it yet. This line repairs the function:
`return (prices > prices.rolling(10).mean()).shift(1)`. The brackets matter: without them only the
average moves, and the close of the day stays in. Now put your own function there, and a few
hundred rows of your data. In a test one line is enough:
`assert_causal(my_positions, prices, lag=1)`, from the same module.

The check changes the later rows (cut off, raised, lowered, swapped), runs the function again each
time, and looks whether an older value moves. When none does, it plants a gap, a wrong price and a
crash into the data and does the same again. `lag=1` is for positions: what you hold during a row
may depend only on the rows before it. An indicator may use its own row, so it gets `lag=0`, which
is the default.

What a clean result does not cover:

- **Anything that was fitted outside the function.** A scaler, a model or the best window that has
  seen all rows is out of reach: fit it inside. So is a file, a clock or a list of names that was
  made later.
- **A leak that waits for another kind of day.** A back-fill, for example, does nothing until a
  price is missing. That is why the check plants such days, but only the three kinds named above.
  `PLANTED_LEAKS` holds five common leaks to put into your own function, so that you see whether
  your data would show them.
- **A position that was checked with `lag=0`.** It may use the close of its own day then.

It can also accuse an honest function. The last trading day of the month looks like a leak when it
is read from the rows, so take such dates from a calendar. For an order at today's open, move the
open into the row before.

Everything here needs numpy, pandas and Python 3.11 or newer. It was tested on a Mac with
Python 3.11 to 3.13, and [the checks on GitHub](.github/workflows/checks.yml) run it on Linux and
with 3.14 as well. Windows does not have the file locks that the ledger and the stop need.

## What was tested and thrown out

[docs/rejected.md](docs/rejected.md) lists the trading ideas that were tested in the private
system behind this code, and why they were rejected. Two of them, and one rule of our own that
failed the same marks:

- **Leave the market when a fear index is high.** The result for each unit of risk was lower, and
  the worst fall was just as deep.
- **Buy a name only when the plain 200-day rule says yes as well.** With a fixed place for every
  name this held very well in a made-up crash, and was clearly worse in the older years.
- **Choose by our own ranking.** On three of four lists without hindsight it did worse than equal
  parts of the same names, and on the fourth it was level. It still runs on paper, without the
  claim that it can choose. Whether the same book is better without any ranking is still open.

The page gives the promise, the test and the reason for each. It has no settings and no names of
assets.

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

The picture above is this output, drawn by [`docs/assets/src/draw.py`](docs/assets/src/draw.py).
A test compares both with what the example prints today.

Four more, to read or to run:

- [a_trading_day.py](examples/a_trading_day.py): how the parts fit together. Is the exchange open,
  is this the right account, do the numbers of the broker fit together, is there a stop? Then an
  order is claimed and sent, and its answer is noted. Five more runs end at one of these steps
  and order nothing.
- [crash_between_claim_and_send.py](examples/crash_between_claim_and_send.py): a program is killed
  just before and just after an order leaves. With the ledger the broker gets the order once.
  Without it, twice.
- [does_timing_matter.py](examples/does_timing_matter.py): two strategies make money in the same
  rising market. Random days do as well as one of them.
- [coin_against_the_house.py](examples/coin_against_the_house.py): a coin plays a trading
  evaluation, and the simulator has to agree with the exact formula. Then you see how little a
  history of 250 days can tell.

## What is in here

Every module says in its first lines which problem it solves and what it does not do. The
failures in this table are real: each happened in the private system or in an earlier version of
this code.

| Module | The failure that taught it, and the test against it |
| --- | --- |
| [causality](src/signal_engine/causality/replay.py) | The first detector only cut the later rows off. A signal that is made from today's close and traded on the same day went through.<br>[Every planted leak is caught in every textbook indicator](tests/causality/test_replay.py) |
| [orders: ledger](src/signal_engine/orders/ledger.py), [submit](src/signal_engine/orders/submit.py) | "Is it noted? Note it. Send it." were three steps. Two programs could both hear "no".<br>[Real processes are killed in the middle of an order, and two race for the same one](tests/orders/test_processes.py) |
| [orders: broker answers](src/signal_engine/orders/broker_answers.py) | A paper account once showed no shares and an equity equal to its cash. Both numbers were wrong and fitted each other.<br>[Hidden shares are noticed although all numbers agree](tests/orders/test_broker_answers.py) |
| [orders: account](src/signal_engine/orders/account.py) | Accounts were told apart by their symbols, until one symbol was on both sides.<br>[Another account is refused, and the error does not name it](tests/orders/test_account.py) |
| [safety: emergency stop](src/signal_engine/safety/emergency_stop.py) | A stop file that could not be read was taken for "not stopped".<br>[A missing directory, an unreadable one and a typing mistake all mean stopped](tests/safety/test_emergency_stop.py) |
| [safety: redaction](src/signal_engine/safety/redaction.py) | The log message was cleaned and the traceback was not.<br>[A secret in an error is missing from the traceback as well](tests/safety/test_redaction.py) |
| [market](src/signal_engine/market/calendar.py) | A program asked about the date of its own machine and not of New York, so it skipped trading days without an error.<br>[The rules give the days that the exchange published](tests/market/test_holidays.py) |
| [research: random entry](src/signal_engine/research/random_entry.py) | A strategy with one single trade was ranked "exactly in the middle" of its random rivals. It had none.<br>[Every possible placement is equally likely](tests/research/test_random_entry.py) |
| [research: evaluation](src/signal_engine/research/evaluation.py), [coin race](src/signal_engine/research/coin_race.py) | Two simulators of one contract disagreed, and both looked reasonable.<br>[The simulator knows the exact answer for a coin](tests/research/test_evaluation.py) |

Would these tests notice a wrong line? [docs/planted_faults.md](docs/planted_faults.md) lists the
faults that were put into the code on purpose, and the test that caught each one. The reasons for
the larger choices are in [docs/decisions](docs/decisions/README.md).

## Samples

Each block runs as it stands, and a test runs all of them.

### Does an indicator use data from the future?

```python
import numpy as np
import pandas as pd

from signal_engine.causality import PLANTED_LEAKS, assert_causal, find_leaks

prices = pd.Series(100 + np.random.default_rng(0).normal(0, 1, 250).cumsum())


def trailing(prices: pd.Series) -> pd.Series:
    return prices.rolling(7).mean()


def centred(prices: pd.Series) -> pd.Series:
    return prices.rolling(7, center=True).mean()


assert_causal(trailing, prices)  # passes: no old value ever moved
assert find_leaks(centred, prices).looks_ahead == 3  # half the window: the clue to the faulty word

for name, plant in PLANTED_LEAKS.items():  # would this data show a leak at all?
    assert not find_leaks(plant(trailing), prices).ok, f"this data would not show: {name}"
```

### Send an order at most once

```python
from decimal import Decimal
from pathlib import Path
from tempfile import mkdtemp

from signal_engine.orders import (
    AlreadyClaimedError,
    AskTheBrokerError,
    ClaimLedger,
    Order,
    Receipt,
    Side,
    send_once,
)

arrived = []


def broker(**order: str) -> dict[str, str]:  # stands for yours, and takes whole shares only
    arrived.append(order)
    return {**order, "qty": order["qty"].partition(".")[0], "id": f"B-{len(arrived)}"}


def send(order: Order) -> Receipt:
    answer = broker(key=order.key, symbol=order.symbol, side=order.side, qty=str(order.quantity))
    taken = Order(answer["key"], answer["symbol"], Side(answer["side"]), Decimal(answer["qty"]))
    return Receipt(order=taken, broker_id=answer["id"])  # from the answer, and not from the order


folder = Path(mkdtemp())  # in real life one fixed place, and a person makes the ledger there once
ledger = ClaimLedger.create(folder / "orders.ledger")
order = Order("2031-03-14 trend buy ABC", "ABC", Side.BUY, Decimal(10))
send_once(ledger, order, send)
try:
    send_once(ledger, order, send)  # a second run on the same day
except AlreadyClaimedError:
    assert len(arrived) == 1

order = Order("2031-03-17 trend buy ABC", "ABC", Side.BUY, Decimal("2.5"))
try:
    send_once(ledger, order, send)
except AskTheBrokerError as error:
    print(error)  # The receipt is for another order
```

### Stop trading, and let every doubt mean "stopped"

```python
from pathlib import Path
from tempfile import mkdtemp

from signal_engine.safety import EmergencyStop

# In real life this is one fixed place that a person makes once. A missing one means "stopped".
stops = Path(mkdtemp())
stop = EmergencyStop(stops, strategies={"trend", "value"})

stop.stop("prices look wrong", by="the morning check", strategy="trend")
assert stop.is_stopped("trend")
assert not stop.is_stopped("value")

stop.release("the prices were right", by="a person", strategy="trend")
(stops / "al.stop").touch()  # a typing mistake: it should have been all.stop
assert stop.is_stopped("trend")
assert stop.is_stopped("value")
```

All programs that share the directory have to list the same strategies. To ask at the last moment
before an order leaves, hand the question to the ledger:
`send_once(ledger, order, send, may_send=lambda: stop.require_running("trend"))`.

### Doubt what the broker says about the account

```python
from decimal import Decimal

from signal_engine.orders import AccountAnswer, AnswerInDoubtError, Holding, check_answer

shares = Holding("ABC", quantity=Decimal(90), price=Decimal(101), paid=Decimal(100))
monday = AccountAnswer(
    equity=Decimal(10_090), cash=Decimal(1_000), last_close=None, holdings=(shares,)
)
noted = check_answer(monday, noted_balance=None)  # 10,000: the cash, and what the shares cost

# On Tuesday the shares are missing. Nothing was sold, and all numbers fit each other.
tuesday = AccountAnswer(equity=Decimal(1_000), cash=Decimal(1_000), last_close=None, holdings=())
try:
    check_answer(tuesday, noted_balance=noted, cost_of_sold=Decimal(0), proceeds=Decimal(0))
except AnswerInDoubtError as doubt:
    print(doubt)  # the balance moved since the last note and no sale explains it
```

### Did the timing earn the money?

```python
import numpy as np

from signal_engine.research import compare_with_random_days

days = np.arange(2_000)
returns = np.random.default_rng(3).normal(0.0005, 0.01, days.size)  # a market that rises
held = days % 25 < 20  # in the market for 20 days, out for 5, whatever happens

result = compare_with_random_days(returns, held)
assert result.growth > 1.5  # it made money
assert result.chance > 0.2  # and so do the same trades on random days
```

## Signal Desk

<img src="docs/assets/signal-desk.gif" width="640" alt="The price of crude oil on black, as a moving picture. It begins with the finished picture: the 200-day line, amber and at 92 dollars, lies above the last price at 87 dollars, and the words say: under the line, the rule says out. Then pointers with the names of language models come in, with the small labels that they put on the price. A pointer named Judge goes over the labels: 12 are true and 5 are struck out.">

A private page of the same system. It is not in this repository. Nine language models read one
chart, here the price of crude oil. Plain code checks every mark that they put on it; in this
round it struck out 5 of 17. One 200-day average decides. The models do not decide, because they
were tested first: on 599 charts with hidden names the best of the four that took part was right
on 342, and simply staying in was right on 338 (numbers from the private record).

The film with sound is on [the page of the author](https://github.com/Ziyadahh). Its voice and
its music are made by machine. Prices in the film: U.S. Energy Information Administration
(Dec 2026).

## How an idea is judged

An idea takes these steps in this order. One failed step is enough: it is rejected, and that is
written down.

1. **Marks.** What counts as a pass is written down before the test runs. The marks are in
   [docs/rejected.md](docs/rejected.md). That page also names the five ideas for which this was
   not done.
2. **Look-ahead.** Later rows are cut off, raised, lowered and swapped, and no old value may
   move. Here: `signal_engine.causality`.
3. **Random rivals.** The same trades on random days have to do worse. A contract with a fee is
   also played by a coin. Here: `signal_engine.research`.
4. **Costs doubled.** The test runs again with every cost twice as high. This step is a habit and
   not code.
5. **Another AI session.** One that did not write the test recomputes the key numbers with other
   code and tries to break the verdict.
6. **Paper.** The system runs on every trading day, and its orders go to a paper account. Here:
   `signal_engine.orders`, `safety` and `market`.
7. **Money.** Nothing has reached this step.

## Related work

- **[lookahead-analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/) of freqtrade**
  runs a strategy again on data that ends right after each of its trades, and compares the
  signals. It needs a strategy written for freqtrade. The detector here takes any function of a
  Series, a table or an array, changes the later rows as well as cutting them off, plants days
  that the data lacks, and finds with `lag=1` a position that is made from the close of its own
  day.
- **[Write-ahead logs](https://www.postgresql.org/docs/current/wal-intro.html)** and
  **[idempotency keys](https://docs.stripe.com/api/idempotent_requests).** The ledger is a small
  log of the first kind, and the key of an order works like the second. A payment service lets
  you repeat a request with the same key. A broker may not, so an order without an answer is never
  repeated here.
- **[Permutation tests](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.permutation_test.html)**
  ask how often chance does as well. `compare_with_random_days` is one. What it shuffles is a set
  of trades, which keep their number and their lengths.
- **The gambler's ruin**, a chapter in Feller's *An Introduction to Probability Theory and Its
  Applications*, gives the exact answer that the simulator has to know for a coin.

## What this is not

- **Not a strategy.** There are no rules for buying or selling in here, no settings, no list of
  assets and no results.
- **Not advice, and not a promise.** See [DISCLAIMER.md](DISCLAIMER.md).
- **Not a backtester and not a broker connection.** The library opens no connection at all. You
  hand it the function that sends an order or fetches a calendar.
- **Not proof.** No test proves that there is no leak, and a ledger cannot know what a broker
  filled.
- **Not affiliated** with any broker, exchange, data provider or prop firm.

## How it was made

The code was written with the help of AI coding assistants. It is checked by tests and by faults
that are planted on purpose. Other AI sessions, which had not written it, read the code and tried
to break it. A person decided what to build, what to test and what to throw away.

The commits were written when the code was taken out of the private system. They are in the order
in which it is best read, not a diary of the work.

[CONTRIBUTING.md](CONTRIBUTING.md) says how to take part and how to run the checks, and
[SECURITY.md](SECURITY.md) how to report a weakness.

## Licence

MIT, see [LICENSE](LICENSE). Packages and fonts of others are named in [NOTICE](NOTICE).
