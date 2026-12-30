"""The right answers for a coin, to check the evaluation simulator with.

Problem: a simulator can be wrong and still print a believable number. It needs a case whose
answer is known from somewhere else.

Lesson: two simulators disagreed about a strategy, and no argument could settle which one was
right. For a coin it can be settled. One step up or one step down each day is known as the
gambler's ruin, and the formulas for its chances are in the textbooks.

Limits: a coin has no wild weeks, no gaps and no costs. A simulator that is right about the coin
can still be wrong about those.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from signal_engine.research.evaluation import EvaluationRules


@dataclass(frozen=True)
class KnownAnswer:
    """What the formulas say about one contract. Amounts are parts of the starting account."""

    chance_of_first_step: float
    chance_of_both_steps: float
    mean_result: float


def chance_to_win(up: int, down: int, heads: float = 0.5) -> float:
    """Return the chance to be ``up`` steps ahead before being ``down`` steps behind."""
    _require_race(up, down, heads)
    if heads == 0.5:
        return down / (up + down)
    ratio = math.log((1 - heads) / heads)
    if ratio > 0:  # divided by the largest number in it, which can be too large for a computer
        rest = math.expm1(-down * ratio) / math.expm1(-(up + down) * ratio)
        return math.exp(-up * ratio) * rest
    return math.expm1(down * ratio) / math.expm1((up + down) * ratio)


def expected_days(up: int, down: int, heads: float = 0.5) -> float:
    """Return how many days the race takes on average, with one step a day."""
    _require_race(up, down, heads)
    if heads == 0.5:
        return float(up * down)
    return (chance_to_win(up, down, heads) * (up + down) - down) / (2 * heads - 1)


def coin_days(step: float, heads: int = 1, tails: int = 1) -> npt.NDArray[np.float64]:
    """Return a history of days in which a coin moves the account by one step.

    The chance of heads is ``heads / (heads + tails)``. For ``simulate_evaluation`` this is the
    whole truth about the coin and not a sample, so it goes with ``histories=0``.
    """
    return np.array([(0.0, step, step)] * heads + [(-step, 0.0, -step)] * tails)


def known_answer(rules: EvaluationRules, step: float, heads: float = 0.5) -> KnownAnswer:
    """Return the exact answer for a coin, when the profit is paid out every day and without an end.

    In the funded account each round is a race to one step up. It is won and paid out again and
    again, until the race to the total loss line is lost once.
    """
    down = _whole_steps(rules.total_loss, step)
    one_loss_is_enough = rules.daily_loss <= step * (1 + 1e-9)

    def chance(up: int) -> float:
        return heads**up if one_loss_is_enough else chance_to_win(up, down, heads)

    first = chance(_whole_steps(rules.first_goal, step))
    both = first * chance(_whole_steps(rules.second_goal, step))
    rounds = chance(1) / (1 - chance(1))
    return KnownAnswer(first, both, both * rounds * step * rules.split - rules.fee)


def _require_race(up: int, down: int, heads: float) -> None:
    if up < 1 or down < 1 or not 0 < heads < 1:
        raise ValueError("a race needs at least one step each way and a chance between 0 and 1")


def _whole_steps(amount: float, step: float) -> int:
    steps = round(amount / step)
    if steps < 1 or not math.isclose(steps * step, amount, rel_tol=1e-9):
        raise ValueError(f"{amount} is not a whole number of steps of {step}")
    return steps
