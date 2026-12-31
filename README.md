# Signal Engine

Small Python modules from a paper-trading system: a look-ahead detector for pandas functions, an
order ledger against double orders, an emergency stop, and a comparison with random trades.

[![checks](https://github.com/Ziyadahh/signal-engine/actions/workflows/checks.yml/badge.svg)](https://github.com/Ziyadahh/signal-engine/actions/workflows/checks.yml)
[![planted faults](https://github.com/Ziyadahh/signal-engine/actions/workflows/planted-faults.yml/badge.svg)](https://github.com/Ziyadahh/signal-engine/actions/workflows/planted-faults.yml)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img src="docs/assets/hero-light.svg" width="100%" alt="The same random prices twice. With a look-ahead leak 100 becomes 387. The detector fails it on row 9. After one shift 100 becomes 82.">
</picture>

**Paper money only. No claim of profit.** The system behind this code has a website:
[its record with the falls, how its gates work, and what is wrong today](https://ziyadahh.github.io/signal-engine/).

## The look-ahead detector

An indicator that knows tomorrow's price looks brilliant in a test and is worthless on a real day.
The detector gives your data another future and runs the function again. If an old value moves, the
function has looked ahead. It needs numpy, pandas and Python 3.11 or newer.

```sh
pip install "signal-engine @ git+https://github.com/Ziyadahh/signal-engine@v0.1.0"
```

`pip install signal-engine` would give you another project's package.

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

- **What the check does.** It cuts off, raises, lowers and swaps the later rows, but never changes
  a date, and runs the function again each time. When no old value moves, it plants a gap, a wrong
  price and a crash into the data and does it all again. With `lag=1` a position may use only the
  rows before its own, and its own date. An indicator may use its own row: `lag=0`, the default.
- **What a clean result does not cover.** What was made outside the function from all rows: a
  scaler, a model, the best window, a second table. A leak that waits for another kind of day than
  the three planted ones. A position that was checked with `lag=0`.
- **When it accuses an honest function.** The last trading day of a month depends on the row after
  it: take it from a calendar. Today's open stands in the same row as the close: for an order at the
  open, move it into the row before. Assets under each other share a day: give each its own column.

[docs/detector.md](docs/detector.md) says all of this in full, explains the lines of the report,
and has the example that is in the picture above.

## The order ledger

An order that is sent twice is a position twice as big as planned. The ledger sends each order at
most once, also when a program is started twice or dies in the middle.

```python
from decimal import Decimal
from pathlib import Path
from tempfile import mkdtemp

from signal_engine.orders import (
    AlreadyClaimedError,
    ClaimLedger,
    Order,
    Receipt,
    Side,
    send_once,
)


def send(order: Order) -> Receipt:  # yours: place the order, and read the answer
    print(f"the broker got: {order.side} {order.quantity} {order.symbol}")
    received = Order(order.key, "ABC", Side.BUY, Decimal(10))  # what the answer says
    return Receipt(received, broker_id="B-1")


folder = Path(mkdtemp())  # in real life one fixed place, made once by a person
ledger = ClaimLedger.create(folder / "orders.ledger")  # later: ClaimLedger(path)
order = Order("2031-03-14 trend buy ABC", "ABC", Side.BUY, Decimal(10))
send_once(ledger, order, send)
try:
    send_once(ledger, order, send)  # a second run on the same day
except AlreadyClaimedError as error:
    print(error)
```

```text
the broker got: buy 10 ABC
the order '2031-03-14 trend buy ABC' was claimed before: sent (the broker calls it B-1)
```

**Why a claim comes before the send.** A program that dies between sending an order and noting it
down does not know what it did. It starts again and sends the order once more. So `send_once` stores
a claim on disk before the order leaves. The question "was it claimed?" and the claim are one step
under one lock: an earlier version asked, noted and sent in three steps, and two programs could both
hear "no". After a crash or a lost reply nothing leaves again by itself. The ledger refuses every
order until a person has asked the broker and noted the answer.

It is made for one account on one machine and a handful of orders a day. All that it knows is in its
file. So take no line out, and never put back an old copy as it is: it lacks the newest orders.
[Decision 1](docs/decisions/0001-claim-before-send.md) says what it costs,
[a longer sample](docs/samples.md#send-an-order-at-most-once) has a broker that takes less than was
ordered, and [an example](examples/crash_between_claim_and_send.py) kills a program in the middle.
The code: [ledger](src/signal_engine/orders/ledger.py), [submit](src/signal_engine/orders/submit.py).

## What else is in here

Every module says in its first lines which problem it solves and what it does not do. The failures
in this table are real: each happened in the private system or in an earlier version of this code.
[docs/samples.md](docs/samples.md) shows every module at work, and lists the longer examples.

| Module | What it does | The failure that taught it |
| --- | --- | --- |
| [Broker answers](src/signal_engine/orders/broker_answers.py)<br>[test](tests/orders/test_broker_answers.py), [sample](docs/samples.md#doubt-what-the-broker-says-about-the-account) | Lets nothing be ordered when the numbers of the broker do not fit together | A paper account once showed no shares and an equity equal to its cash. Both numbers were wrong and fitted each other |
| [Account](src/signal_engine/orders/account.py)<br>[test](tests/orders/test_account.py), [sample](docs/samples.md#trade-on-the-account-that-was-meant) | Trades on the account that was meant, or not at all | Accounts were told apart by their symbols, until one symbol was on both sides |
| [Emergency stop](src/signal_engine/safety/emergency_stop.py)<br>[test](tests/safety/test_emergency_stop.py), [sample](docs/samples.md#stop-trading-and-let-every-doubt-mean-stopped) | Stops one strategy or everything, in all programs that ask it | A stop file that could not be read was taken for "not stopped" |
| [Redaction](src/signal_engine/safety/redaction.py)<br>[test](tests/safety/test_redaction.py), [sample](docs/samples.md#keep-keys-out-of-the-logs) | Keeps passwords and keys out of the logs | The log message was cleaned and the traceback was not |
| [Calendar](src/signal_engine/market/calendar.py)<br>[test](tests/market/test_calendar.py), [sample](docs/samples.md#is-the-new-york-stock-exchange-open-today) | Knows the trading days of New York by rule, and asks a second source | A program took the date of its own machine and not the one of New York, so it skipped trading days without an error |
| [Random entry](src/signal_engine/research/random_entry.py)<br>[test](tests/research/test_random_entry.py), [sample](docs/samples.md#did-the-timing-earn-the-money) | Compares a strategy with the same trades on random days | A strategy that was always in the market was ranked "exactly in the middle" of its random rivals. Each of them was the strategy itself |
| [Evaluation](src/signal_engine/research/evaluation.py), [coin race](src/signal_engine/research/coin_race.py)<br>[test](tests/research/test_evaluation.py), [sample](docs/samples.md#is-the-simulator-right-about-a-coin) | Plays a trading evaluation with a fee, and has to be right about a coin first | Two simulators of one contract disagreed, and both looked reasonable |

## How it is tested

- **By breaking it.** More than a hundred faults were put into the code on purpose, one at a time.
  [docs/planted_faults.md](docs/planted_faults.md) names the test that caught each of them.
- **With real processes.** They are [killed in the middle of an
  order](tests/orders/test_processes.py), and they race for the same one.
- **Without a network.** The operating system [cuts it off](tools/without_network.sh).
- **On Linux and macOS.** [GitHub runs the tests](.github/workflows/checks.yml) on both, with
  Python 3.11 to 3.15. Windows does not have the file locks that the ledger and the stop need.
- **The pages as well.** Every sample is run, and its output is compared with the page.

## What was tested and thrown out

[docs/rejected.md](docs/rejected.md) lists the ideas for trading that were tested in the private
system, and why they were thrown out. Leaving the market when a fear index is high, for example,
gave a lower result for each unit of risk (the Sharpe ratio), and the worst fall was just as deep.
Our own ranking of names failed the same marks and still runs, on paper only.
[How an idea is judged](docs/how_an_idea_is_judged.md) lists the steps.

## Signal Desk

<img src="docs/assets/signal-desk.gif" width="640" alt="The price of crude oil on black, as a moving picture. It begins with the finished picture: the 200-day line, amber and at 92 dollars, lies above the last price at 87 dollars, and the words say: under the line, the rule says out. Then pointers with the names of language models come in, with the small labels that they put on the price. A pointer named Judge goes over the labels: 12 are true and 5 are struck out.">

A private page of the same system, not in this repository. Nine language models read one chart, here
the price of crude oil, and seven of them put marks on it. Plain code strikes out every mark that is
wrong: 5 of 17 in this round. On 599 charts with hidden names the best of four models was right
about the next month 342 times, staying in 338 times, and the 200-day line 332 times. No clear lead,
so no model decides. The line does: it was no better, but everybody can check it by hand.

[The website](https://ziyadahh.github.io/signal-engine/desk/) has every mark, these numbers and a film.
Its voice and music are made by machine. Prices: U.S. Energy Information Administration (Dec 2026).

## What this is not

- **Not a strategy.** There are no rules for buying or selling in here, no settings, no list of
  assets and no results of the paper account.
- **Not a backtester and not a broker connection.** The library opens no connection at all. You
  hand it the function that sends an order or fetches a calendar.
- **Not proof.** No test proves that there is no leak, and no ledger knows what a broker filled.
- **Not advice, and not a promise.** See [DISCLAIMER.md](DISCLAIMER.md).
- **Not affiliated** with any broker, exchange, data provider or prop firm.

## How it was made

The code was written with the help of AI coding assistants. Other AI sessions, which had not written
it, read it and tried to break it. A person decided what to build, what to test and what to throw
away. The first commits were written when the code was taken out of the private system: they are in
the order in which it is best read, not a diary of the work.

- [docs/decisions](docs/decisions/README.md): the larger choices, their reasons and what they cost
- [docs/related_work.md](docs/related_work.md): where the ideas come from
- [CONTRIBUTING.md](CONTRIBUTING.md): how to take part, and how to run the checks
- [SECURITY.md](SECURITY.md): how to report a weakness
- [CHANGELOG.md](CHANGELOG.md): what is new
- [LICENSE](LICENSE): MIT. [NOTICE](NOTICE) names the packages and fonts of others
