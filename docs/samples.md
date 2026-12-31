# Samples

One short program for each module. Each runs as it stands, and a test runs all of them, twice in
the same folder. All names, prices and keys are made up.

Longer programs that tell a whole story are [at the end](#longer-examples).

## Does an indicator use data from the future?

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
assert find_leaks(centred, prices).looks_ahead == 3  # half the window: a good clue

for name, plant in PLANTED_LEAKS.items():  # would this data show a leak at all?
    assert not find_leaks(plant(trailing), prices).ok, f"not shown: {name}"
```

`PLANTED_LEAKS` holds a few common leaks. Put them into your own function in the same way, and you
see whether your data would show them. [The page about the detector](detector.md) explains the rest.

Tested: [every planted leak is caught in every textbook indicator](../tests/causality/test_replay.py).

## Send an order at most once

```python
from decimal import Decimal
from pathlib import Path
from tempfile import mkdtemp

from signal_engine.orders import (
    AlreadyClaimedError,
    AskTheBrokerError,
    ClaimLedger,
    Order,
    Outcome,
    Receipt,
    Side,
    send_once,
)


def broker(key: str, symbol: str, side: str, qty: str) -> list[str]:  # stands for yours
    whole = qty.partition(".")[0]  # it takes whole shares only, and does not say so
    return [key, symbol, side, whole, "B-1"]


def send(order: Order) -> Receipt:
    answer = broker(order.key, order.symbol, order.side, str(order.quantity))
    key, symbol, side, qty, broker_id = answer  # from the answer, never from the order
    return Receipt(Order(key, symbol, Side(side), Decimal(qty)), broker_id)


folder = Path(mkdtemp())  # in real life one fixed place, made once by a person
ledger = ClaimLedger.create(folder / "orders.ledger")  # later: ClaimLedger(path)

order = Order("2031-03-17 trend buy ABC", "ABC", Side.BUY, Decimal("2.5"))
try:
    send_once(ledger, order, send)
except AskTheBrokerError as error:
    print(error)  # The receipt is for another order

try:
    send_once(ledger, order, send)  # a second start changes nothing
except AskTheBrokerError as error:
    print(error)  # An earlier order has no answer yet

# A person looks at the broker and notes what is there. Then the next order may leave.
ledger.answer(order.key, Outcome.SENT, "the broker shows 2 shares")
try:
    send_once(ledger, order, send)  # but never this one again
except AlreadyClaimedError as error:
    print(error)  # was claimed before: sent (the broker shows 2 shares)
```

Build the receipt from the answer of the broker, field by field. If you put your own order into it,
it always fits, and the half share that is missing here is never noticed.

Tested: [real processes are killed in the middle of an order, and two race for the same
one](../tests/orders/test_processes.py).

### Note an order by hand

An old copy of the ledger lacks the newest orders, and a program that starts with it sends them
again. If you have nothing else, stop every program first. Then note each order that the broker has
and the copy does not have:

```python
from pathlib import Path
from tempfile import mkdtemp

from signal_engine.orders import ClaimLedger, Outcome

copy = ClaimLedger.create(Path(mkdtemp()) / "orders.ledger")  # stands for the old one

key = "2031-03-18 trend buy ABC"  # the key that your program gave to this order
copy.claim(key, {"symbol": "ABC", "side": "buy", "quantity": "10"})
copy.answer(key, Outcome.SENT, "the broker calls it B-7")
assert key in copy.claims()  # so no program sends it again
```

The key has to be the same, because the program looks for nothing else. If your `send` hands the key
to the broker as your own id of the order, you find it there again.

Do the same when you repair a damaged ledger, and when two ledgers have to become one. An editor
does not help there: the lines have numbers, so the ledger refuses lines that come from another
file. And when you take them out again, their orders are missing.

Tested: [who does this sends nothing twice](../tests/orders/test_processes.py).

## Stop trading, and let every doubt mean "stopped"

```python
from pathlib import Path
from tempfile import mkdtemp

from signal_engine.safety import EmergencyStop

# In real life one fixed place, made once by a person. If it is missing: "stopped".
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

You see two lines when you run this, because each stop and each release is also a warning in the
log. All programs that share the directory have to list the same strategies. To ask at the last
moment before an order leaves, hand the question to the ledger:
`send_once(ledger, order, send, may_send=lambda: stop.require_running("trend"))`.

Tested: [a missing directory, an unreadable one and a typing mistake all mean
stopped](../tests/safety/test_emergency_stop.py).

## Doubt what the broker says about the account

```python
from decimal import Decimal

from signal_engine.orders import (
    AccountAnswer,
    AnswerInDoubtError,
    Holding,
    check_answer,
)

shares = Holding("ABC", quantity=Decimal(90), price=Decimal(101), paid=Decimal(100))
monday = AccountAnswer(
    equity=Decimal(10_090),
    cash=Decimal(1_000),
    last_close=None,
    holdings=(shares,),
)
noted = check_answer(monday, noted_balance=None)
assert noted == 10_000  # the cash, and what the shares have cost

# On Tuesday the shares are missing. Nothing was sold, and all numbers fit each other.
tuesday = AccountAnswer(
    equity=Decimal(1_000),
    cash=Decimal(1_000),
    last_close=None,
    holdings=(),
)
try:
    check_answer(tuesday, noted_balance=noted)
except AnswerInDoubtError as doubt:
    print(doubt)  # the balance moved since the last note and no sale explains it
```

After a sale, say so: `cost_of_sold` is what the sold shares had cost, and `proceeds` is the money
that they brought. Take both from your own records.

Tested: [hidden shares are noticed although all numbers
agree](../tests/orders/test_broker_answers.py).

## Trade on the account that was meant

```python
from signal_engine.orders import WrongAccountError, expected_account, require_account

settings = {"TREND_ACCOUNT": "paper-one"}  # without it, the environment is asked
expected = expected_account("TREND_ACCOUNT", settings)

require_account("paper-one", expected)  # passes: this id came from the broker
try:
    require_account("paper-two", expected)
except WrongAccountError as error:
    print(error)  # the broker answers for another account than the one that is meant
```

Tested: [another account is refused, and the error does not name
it](../tests/orders/test_account.py).

## Keep keys out of the logs

```python
import io
import logging

from signal_engine.safety import redact_logs

written = io.StringIO()  # stands for the log file
log = logging.getLogger("a sample")
log.propagate = False
log.addHandler(logging.StreamHandler(written))
redact_logs(log, secrets=["not-a-real-key"])  # once, right after the logging is set up

try:
    raise ConnectionError("no answer from https://example.com/?api_key=not-a-real-key")
except ConnectionError:
    log.exception("no prices today")

assert "not-a-real-key" not in written.getvalue()
print(written.getvalue().splitlines()[-1])  # ?api_key=[hidden]
```

The key was never in the message. It came with the traceback, which the log handler adds later.

Tested: [a secret in an error is missing from the traceback as
well](../tests/safety/test_redaction.py).

## Is the New York stock exchange open today?

```python
from datetime import UTC, date, datetime

from signal_engine.market import CalendarConflictError, ExchangeCalendar, new_york_date

calendar = ExchangeCalendar()
assert calendar.is_session(date(2031, 4, 10))
print(calendar.why_closed(date(2031, 4, 11)))  # Good Friday

# A machine that runs on UTC says 3:00 on April 8. In New York it is still April 7.
assert new_york_date(datetime(2031, 4, 8, 3, 0, tzinfo=UTC)) == date(2031, 4, 7)


def fetch(first: date, last: date) -> list[date]:  # stands for your data provider
    return [date(2031, 4, 10)]  # its list ends too early


try:
    ExchangeCalendar(fetch).is_session(date(2031, 4, 14))
except CalendarConflictError as error:
    print(error)  # the provider does not list 2031-04-14 as a trading day
```

For today, ask `calendar.is_session(new_york_date(datetime.now(UTC)))`.

Tested: [the rules give the days that the exchange published](../tests/market/test_holidays.py).

## Did the timing earn the money?

```python
import numpy as np

from signal_engine.research import compare_with_random_days

days = np.arange(2_000)
returns = np.random.default_rng(3).normal(0.0005, 0.01, days.size)  # it rises
held = days % 25 < 20  # in the market for 20 days, out for 5, whatever happens

result = compare_with_random_days(returns, held)
assert result.growth > 1.5  # it made money
assert result.chance > 0.2  # and so do the same trades on random days
```

Tested: [every possible placement is equally likely](../tests/research/test_random_entry.py).

## Is the simulator right about a coin?

```python
from signal_engine.research import (
    EvaluationRules,
    coin_days,
    known_answer,
    simulate_evaluation,
)

rules = EvaluationRules(
    first_goal=0.06,  # 6 percent of the account
    second_goal=0.03,  # and then 3 percent once more
    daily_loss=0.04,  # a loss that touches this line or the next one ends the attempt
    total_loss=0.05,
    fee=0.012,
    split=0.75,
    payout_every=1,
    funded_days=1_000,
)
exact = known_answer(rules, step=0.01)  # by a formula: each day 1 percent up or down
played = simulate_evaluation(coin_days(0.01), rules, attempts=2_000, histories=0)

off = played.mean_result - exact.mean_result
assert abs(off) < 4 * played.simulation_error  # now it may be asked about a strategy
```

For a strategy, hand over its own days in place of `coin_days(...)`, and leave `histories=0` out: a
few hundred days are a sample and not the whole truth. Then `history_error` says how far the result
moves when the market shows other days of the same kind.

Tested: [the simulator knows the exact answer for a coin](../tests/research/test_evaluation.py).

## Longer examples

These are programs in the folder [examples](../examples). To run them, clone the repository, as
[the page about the detector](detector.md#see-it-catch-a-leak) shows.

- [planted_leak.py](../examples/planted_leak.py): random prices become a fortune, because one word
  is missing. The detector finds it. The picture at the top of the [README](../README.md) is the
  output of this program.
- [a_trading_day.py](../examples/a_trading_day.py): how the parts fit together. Is the exchange
  open, is this the right account, do the numbers of the broker fit together, is there a stop? Then
  an order is claimed and sent, and its answer is noted. Five more runs end at one of these steps
  and order nothing.
- [crash_between_claim_and_send.py](../examples/crash_between_claim_and_send.py): a program is
  killed just before and just after an order leaves. With the ledger the broker gets the order
  once. Without it, twice.
- [does_timing_matter.py](../examples/does_timing_matter.py): two strategies make money in the same
  rising market. Random days do as well as one of them.
- [coin_against_the_house.py](../examples/coin_against_the_house.py): a coin plays a trading
  evaluation, and the simulator has to agree with the exact formula. Then you see how little a
  history of 250 days can tell.
