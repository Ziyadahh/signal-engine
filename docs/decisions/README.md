# Decisions

Short notes on choices that shape this code. Each has the same four parts: the problem, the
choice, what the choice costs, and what would change our mind. Each is about something you can
see in the source.

| No. | Decision | Where it shows |
| --- | --- | --- |
| 1 | [The claim is on disk before the order leaves](0001-claim-before-send.md) | `orders/ledger.py`, `orders/submit.py` |
| 2 | [Every doubt means stopped](0002-doubt-means-stopped.md) | `safety/emergency_stop.py`, and most other modules |
| 3 | [Change the future, do not only cut it off](0003-change-the-future.md) | `causality/replay.py`, `causality/changes.py`, `causality/dates.py` |
| 4 | [Plant faults by hand](0004-plant-faults-by-hand.md) | `tests/planted_faults/`, `tools/planted_faults.py` |
| 5 | [A simulator answers for a coin first](0005-a-coin-first.md) | `research/coin_race.py`, `research/evaluation.py` |
| 6 | [Random rivals of the same shape](0006-random-rivals.md) | `research/random_entry.py` |
| 7 | [The library opens no connection](0007-nothing-reaches-out.md) | `tests/test_import_boundaries.py` |
| 8 | [Holiday rules, checked against a second source](0008-rules-and-a-second-source.md) | `market/holidays.py`, `market/calendar.py` |
