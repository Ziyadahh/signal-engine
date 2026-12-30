# Changelog

Nothing is released yet. If you use this code, you use the newest state of `main`.

## Unreleased, to become 0.1.0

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
