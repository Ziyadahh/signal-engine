# 4. Plant faults by hand

## Problem

Green tests and full coverage say that every line ran. They do not say that a test would fail
if a line were wrong.

## Choice

[`faults.toml`](../../tests/planted_faults/faults.toml) lists small faults, each written by
hand and named by what would go wrong: "a lost connection is taken for a refusal", "a stop with
a typing mistake in its name stops nothing". A tool puts one fault at a time into a copy of the
package, runs the tests of that module and notes which test failed first. That is mutation
testing with faults picked by hand, and the result is [planted_faults.md](../planted_faults.md).

Two tests keep the table honest without planting anything: every module must have a fault, and
every fault must still fit the source.

By hand, and not by a tool that changes every operator on every run, because a fault in words
is a promise that a reader can check, and because the faults that matter here are changes of
meaning, not of arithmetic.

The arithmetic was tested once in the other way. Every operator and every number of the package
was changed, one at a time, and where a change mattered and no test noticed it, a test was
written.

## Cost

- The list is as good as the thinking behind it. A fault that was not thought of is not in it.
- A full run takes minutes, so it is not part of the default test run (`pytest -m
  planted_faults` starts it).
- Each fault quotes a piece of the source that is there exactly once. A change of the source can
  break the table, and then it has to be repaired by hand.

## What would change our mind

A fault found in use that no planted fault resembles: then it is added. And a table that goes
stale while the code moves: then a mutation tool takes over the arithmetic on every run, and
this table keeps the meaning.

## Where to see it

[`tools/planted_faults.py`](../../tools/planted_faults.py),
[`tests/planted_faults/`](../../tests/planted_faults/test_planted_faults.py),
[planted_faults.md](../planted_faults.md).
