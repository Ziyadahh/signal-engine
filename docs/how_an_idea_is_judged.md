# How an idea is judged

An idea takes these steps in this order. One failed step is enough: it is rejected, and that is
written down.

1. **Marks.** What counts as a pass is written down before the test runs. The marks are in
   [rejected.md](rejected.md#the-marks). That page also names the five ideas for which this was
   not done.
2. **Look-ahead.** Later rows are cut off, raised, lowered and swapped, and no old value may
   move. Here: [`signal_engine.causality`](detector.md).
3. **Random rivals.** The same trades on random days have to do worse. A contract with a fee is
   also played by a coin. Here:
   [`signal_engine.research`](samples.md#did-the-timing-earn-the-money).
4. **Costs doubled.** The test runs again with every cost twice as high. This step is a habit and
   not code.
5. **Another AI session.** One that did not write the test recomputes the key numbers with other
   code and tries to break the verdict.
6. **Paper.** The system runs on every trading day, and its orders go to a paper account. Here:
   `signal_engine.orders`, `safety` and `market`, which
   [one example](../examples/a_trading_day.py) puts together.
7. **Money.** Nothing has reached this step.
