# How an idea is judged

A new idea takes these steps in this order. One failed step is enough: it is rejected, and that is
written down. What was already running when it failed stays on paper, and is named: our
[ranking](rejected.md#what-the-same-marks-did-to-the-rules-we-already-had) and the
[few steady shares](rejected.md#evaluation-contracts-with-a-fee) both failed step 3.

1. **Marks.** What counts as a pass is written down before the test runs. The marks are in
   [rejected.md](rejected.md#the-marks). That page also names the five ideas for which this was
   not done.
2. **Look-ahead.** Later rows are cut off, raised, lowered and swapped, and no old value may
   move. Here: [`signal_engine.causality`](detector.md).
3. **Random rivals.** The same trades on random days have to do worse. A contract with a fee is
   also played by a coin. Here:
   [`signal_engine.research`](samples.md#did-the-timing-earn-the-money).
4. **Costs doubled.** The test runs again with every cost twice as high. This step is a habit: it
   is not code, and it is not one of the six marks.
5. **Another AI session.** One that did not write the test recomputes the key numbers with other
   code and tries to break the verdict. Most tests went through this step, not all.
6. **Paper.** The system runs on every trading day, and its orders go to a paper account. Here:
   `signal_engine.orders`, `safety` and `market`, which
   [one example](../examples/a_trading_day.py) puts together.
7. **Money.** Nothing has reached this step.
