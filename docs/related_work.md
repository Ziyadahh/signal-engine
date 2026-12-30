# Related work

None of the ideas in this code is new. This page says where they come from, and what is different
here.

- **[lookahead-analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/) of freqtrade**
  runs a strategy again on data that ends right after each of its trades, and compares the
  signals. It needs a strategy written for freqtrade. The [detector](detector.md) here takes any
  function of a Series, a table or an array, changes the later rows as well as cutting them off,
  plants days that the data lacks, and finds with `lag=1` a position that is made from the close
  of its own day.
- **[Write-ahead logs](https://www.postgresql.org/docs/current/wal-intro.html)** and
  **[idempotency keys](https://docs.stripe.com/api/idempotent_requests).** The ledger is a small
  log of the first kind, and the key of an order works like the second. A payment service lets
  you repeat a request with the same key. A broker may not, so an order without an answer is never
  repeated here. More about it is in [decision 1](decisions/0001-claim-before-send.md).
- **[Permutation tests](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.permutation_test.html)**
  ask how often chance does as well. `compare_with_random_days` is one. What it shuffles is a set
  of trades, which keep their number and their lengths. More about it is in
  [decision 6](decisions/0006-random-rivals.md).
- **The gambler's ruin**, a chapter in Feller's *An Introduction to Probability Theory and Its
  Applications*, gives the exact answer that the simulator has to know for a coin. More about it
  is in [decision 5](decisions/0005-a-coin-first.md).

The sources of the trading ideas that were tested are at the end of
[rejected.md](rejected.md#read-more).
