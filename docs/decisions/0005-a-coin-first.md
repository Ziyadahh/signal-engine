# 5. A simulator answers for a coin first

## Problem

A simulator can be wrong and still print a believable number. Two simulators of the same
contract once gave very different answers, and both looked reasonable. No argument could settle
which was right.

## Choice

Before `simulate_evaluation` may be asked about a strategy, it has to give the right answer for
a coin. One step up or one step down each day is the gambler's ruin, and its chances are known
from a formula: it is a chapter in the first volume of Feller's *An Introduction to Probability
Theory and Its Applications*. `known_answer` gives the exact result for a contract, and the
formulas themselves are checked against a race that is worked out step by step.

The compiled loop is optional, and a test requires it to give the same result as the plain one.

The coin does a second job. A fair coin has no skill, and still an attempt is worth something
before the fee, because the fee is all that can be lost. So a profit in such a simulation is
compared with the coin, and not with zero. The timing of trades is compared with chance in the
same way, by a permutation test: see [decision 6](0006-random-rivals.md).

And it does a third one. The first version printed how far the result could be off, and it
counted the attempts only. But a strategy is known from a few hundred days, and other days
would have given another result. A coin that is known from a few hundred days shows how much
larger that error is, because it can be worked out. So the results name both:
`simulation_error`, which more attempts make smaller, and `history_error`, which only a longer
history makes smaller. The second is measured by drawing other histories from the given one, in
blocks of days that may run from the end on into the beginning, which is known as a
[circular block bootstrap](https://arch.readthedocs.io/en/latest/bootstrap/generated/arch.bootstrap.CircularBlockBootstrap.html).
A test compares it with the exact number for the coin.

## Cost

- A coin has no gaps, no wild weeks and no costs. A simulator that is right about the coin can
  still be wrong about those.
- The exact answer exists only when the goals and the loss lines are whole numbers of steps.
- The simulator knows the worst, the best and the last value of a day, not their order, so the
  worst counts first. That is careful, and sometimes too careful.
- The error of the history costs more attempts than the result itself, and needs at least ten
  blocks of days. It takes the future for more of the same, so it says nothing about a market
  that changes.

## What would change our mind

A wrong simulator that passes the coin. Then a second case with a known answer is needed, one
with steps of two sizes.

## Where to see it

[`research/coin_race.py`](../../src/signal_engine/research/coin_race.py),
[`research/evaluation.py`](../../src/signal_engine/research/evaluation.py),
[`examples/coin_against_the_house.py`](../../examples/coin_against_the_house.py).
