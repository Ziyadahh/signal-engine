# Changelog

What is new in each version, the newest first.

## Unreleased

Nothing yet.

## 0.1.1, 31 December 2026

- The emergency stop: only the user of the program can read why trading was stopped. The stop itself
  holds for the programs of every user.

## 0.1.0, 31 December 2026

- `signal_engine.causality` finds out whether an indicator uses data from the future.
- `signal_engine.orders` sends an order at most once, trades only on the account that was meant,
  and doubts numbers of a broker that do not fit together.
- `signal_engine.safety` has an emergency stop that takes every doubt for "stopped", and keeps
  passwords and keys out of the logs.
- `signal_engine.market` knows the trading days of the New York stock exchange from its rules, and
  compares them with a second source.
- `signal_engine.research` compares a strategy with random rivals, and plays a trading evaluation
  with a simulator that has to be right about a coin first.
- `tools/planted_faults.py` breaks the package on purpose and names the test that notices.

The code was on GitHub for some hours before this version got its tag. Whoever took it then should
take it again. These faults are repaired:

- The ledger: when a link to it had been changed, the error gave advice that led to a second order.
  Now it says what prevents one, and names the places and the keys. A program that opens the ledger
  again for each order keeps to the file that it found first. A link that changes while a claim is
  stored stops the order before it leaves. And a program that still runs notices an old copy of the
  file.
- The ledger: after a lost reply the error says that a "no" of the broker can come too early. And
  the error about a damaged file says that an order whose line is taken out would be sent again.
  Whoever creates a second ledger in the same place is told to open the first one.
- The detector: dates in a column stay as they are. Functions that need them in order, such as
  `rolling("30D", on="date")` and `merge_asof`, were accused although they were honest.
- The detector: a table whose dates go back is refused. With the newest row first, or with one asset
  under the other, a leak could pass.
- The detector: an array function that returns too many rows for short data is reported with a hint,
  and no longer ends the check.
- The emergency stop: the error about the name of a strategy says which names are allowed. And when
  the directory of the stops is missing, it says that a new one has none of the old stops.
