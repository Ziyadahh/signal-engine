# 6. Random rivals of the same shape

## Problem

A strategy that is mostly invested in a rising market looks good with any timing. Its profit
does not say whether the days were well chosen.

## Choice

`compare_with_random_days` gives the strategy rivals that differ in one thing only. Each rival
has the same number of trades with the same lengths, in a random order and on random days, with
at least one free day between two trades. Every possible placement is equally likely. This is a
[permutation test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.permutation_test.html)
that shuffles whole trades and not single days.

The rivals start where the strategy could start. A rule that needs an average of 200 days
holds nothing before day 200, and rivals that trade on those days win or lose there for no
reason of timing. So these days are left empty in `held`, and they count on neither side. A
test shows what happens without this: strategies without any skill look skilled when the market
falls first.

The chance it reports counts the strategy itself among the rivals, so it is never zero, for the
reason that [Phipson and Smyth](https://arxiv.org/abs/1603.05766) give. And it is never smaller
than one in the number of possible placements. When the trades fit into the days in one way only,
there is no rival, and the function raises `NotTestableError`. The first version called such a
strategy "exactly in the middle".

## Cost

- It judges the timing and nothing else. The choice of the market, the size of the position
  and the costs are the same on both sides.
- If you try many strategies, one of them will have a small chance by luck. The function cannot
  know how many were tried.
- You have to say which days could not be traded. When you forget it, the function cannot
  notice.
- Only a full position or none can be tested, no short one and no part of one.
- Keeping the lengths of the trades is a choice. A strategy whose skill is to stay in for the
  right length gets rivals that inherit this skill.

## What would change our mind

A case in which the lengths carry the skill and the test hides it. Then a second kind of rival
is added: the same number of days in the market, cut into random pieces.

## Where to see it

[`research/random_entry.py`](../../src/signal_engine/research/random_entry.py),
[`tests/research/test_random_entry.py`](../../tests/research/test_random_entry.py),
[`examples/does_timing_matter.py`](../../examples/does_timing_matter.py).
