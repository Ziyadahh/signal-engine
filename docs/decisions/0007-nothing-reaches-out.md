# 7. The library opens no connection

## Problem

A library that fetches prices or sends orders by itself cannot be tested without a network. It
keeps keys in its settings, and it ties its user to one provider.

## Choice

Nothing in the package opens a connection, and no module made for that is imported. Data and
orders go through functions that the caller hands over: `send` for an order, `fetch_sessions` for
the days of a provider, `notify` for a message about a stop.

[`test_import_boundaries.py`](../../tests/test_import_boundaries.py) enforces it: it reads every
import, also those inside functions, and lists for each package what it may use. Research and
orders may not know each other. And every test fails that tries to open a connection.

## Cost

- There is no ready adapter for any broker. You write `send`, and you have to build the receipt
  from the broker's answer, field by field. If you put your own order into the receipt, the
  comparison with it always succeeds.
- No retries and no convenience functions.
- The list of forbidden modules is typed by hand, so a new network library has to be added to
  it.

## What would change our mind

A second user who needs the same adapter. Then it becomes a package of its own beside this one,
with its own tests against a made-up broker.

## Where to see it

[`tests/test_import_boundaries.py`](../../tests/test_import_boundaries.py),
[`tests/conftest.py`](../../tests/conftest.py),
[`orders/submit.py`](../../src/signal_engine/orders/submit.py).
