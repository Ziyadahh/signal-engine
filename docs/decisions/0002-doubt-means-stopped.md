# 2. Every doubt means stopped

## Problem

A check that cannot do its job still has to answer something. "Not stopped", "the ledger is
empty" and "today is a holiday" are the comfortable answers, and each of them looks exactly like
an ordinary day. No order fails and no alarm rings.

## Choice

Where the code cannot know, it stops, and it says why.

- The directory of the stops is missing or cannot be read: stopped.
- A file in that directory has an unexpected name, perhaps a typing mistake: everything is
  stopped.
- A strategy that is not in the list asks whether it may trade: stopped.
- A stop was written by another program for a strategy that this one does not list: everything is
  stopped, and only a program that lists the strategy can lift it. So all programs that share a
  directory have to list the same strategies.
- The ledger is missing: an error, and not a fresh start. A ledger with one damaged line is
  refused as a whole. The one exception is half a line at the end, as a crash or a full disk
  leaves it. An order leaves only after its whole line is stored, so nothing hangs on that half,
  and it is removed.
- The provider calls a day closed and the rules call it open, or the other way round:
  `CalendarConflictError`.
- The broker's numbers do not fit together: `AnswerInDoubtError`, and nothing may be ordered
  from them.
- One attempt of a simulation is not decided in time: no result, and not a result without it.

The answer to "may I trade?" is a plain `bool` or an exception. An earlier version returned a
pair, and `if stopped():` was always true.

## Cost

False stops. A stray file halts every strategy. Money that is paid in looks like a wrong answer
of the broker. A provider with an incomplete list stops the day. Each of them costs a person's
attention, and sometimes a trade that was not made.

## What would change our mind

False stops so frequent that people lift them without looking. Then the checks have to become
more exact, not more forgiving. And a strategy for which not trading is the larger risk, for
example one that must close a position on time: the stop here sells nothing, so such a strategy
needs a rule of its own.

## Where to see it

[`safety/emergency_stop.py`](../../src/signal_engine/safety/emergency_stop.py),
[`orders/ledger.py`](../../src/signal_engine/orders/ledger.py),
[`orders/broker_answers.py`](../../src/signal_engine/orders/broker_answers.py),
[`market/calendar.py`](../../src/signal_engine/market/calendar.py),
[`research/evaluation.py`](../../src/signal_engine/research/evaluation.py).
