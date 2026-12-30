"""Play a trading evaluation in two steps many times, and count how it ends.

Problem: in such an evaluation you pay a fee, reach a profit goal twice without ever touching a
daily or a total loss line, and then keep a part of the profit. Whether that is worth the fee
depends on a race between the goal and the lines, and a first guess about it is often wrong.

Lesson: two simulators of the same contract once gave very different answers, because one of
them reduced positions in a way in which the trading program never does. Both looked reasonable.
So a simulator first has to give the right answer for a coin, which is known from a formula (see
``coin_race``). Later this one printed an error that shrank with every further attempt, while
the real error was many times as large: the market was known from a few hundred days only. Now
it reports both errors.

Limits: it knows the worst, the best and the last price of a day and not their order, so the
worst one counts first. Costs have to be in the daily numbers already. The position is not
raised after a profit. Neither error says anything about a market that changes. It is a general
model and no real contract, and this project is not affiliated with any company that sells
evaluations.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, fields
from functools import cache
from typing import cast

import numpy as np
import numpy.typing as npt

_TOUCH = 1e-9  # because 0.01 added six times is not exactly 0.06
_ATTEMPTS_AT_ONCE = 250  # their random days have to fit into memory
_ATTEMPTS_PER_HISTORY = 50
_BLOCKS_NEEDED = 10  # fewer blocks are always nearly the same history again

_Days = npt.NDArray[np.float64]
_Path = npt.NDArray[np.int64]
_Raw = tuple[
    npt.NDArray[np.int64], npt.NDArray[np.int64], npt.NDArray[np.float64], npt.NDArray[np.bool_]
]


@dataclass(frozen=True)
class EvaluationRules:
    """The contract. Every amount is a part of the starting account: 0.08 is eight percent.

    ``daily_loss`` counts from the last close and ``total_loss`` from the starting account. A
    loss that touches a line ends the attempt. After both steps the account is funded: every
    ``payout_every`` days the profit is paid out, ``split`` of it to you. After ``funded_days``
    days you stop, and the profit since the last payout is paid out as well.
    """

    first_goal: float
    second_goal: float
    daily_loss: float
    total_loss: float
    fee: float
    split: float
    payout_every: int
    funded_days: int

    def __post_init__(self) -> None:
        """Refuse a contract that makes no sense."""
        for field in fields(self):
            value = getattr(self, field.name)
            if not math.isfinite(value) or value < 0 or (value == 0 and field.name != "fee"):
                raise ValueError(f"{field.name} must be above 0 and not {value}")
        if self.split > 1:
            raise ValueError("split is a part of the profit and cannot be above 1")
        if self.payout_every > self.funded_days:
            raise ValueError("payout_every cannot be more than funded_days")


@dataclass(frozen=True)
class EvaluationResults:
    """The end of every attempt: steps passed (0, 1 or 2), days until the end, money received.

    ``history_error`` is how far ``mean_result`` moves when the market shows other days of the
    same kind. More attempts do not help against it, only a longer history does.
    """

    rules: EvaluationRules
    steps_passed: npt.NDArray[np.int64]
    days: npt.NDArray[np.int64]
    paid: npt.NDArray[np.float64]
    history_error: float

    @property
    def chance_of_first_step(self) -> float:
        """The share of attempts that passed the first step."""
        return float(np.mean(self.steps_passed >= 1))

    @property
    def chance_of_both_steps(self) -> float:
        """The share of attempts that ended with a funded account."""
        return float(np.mean(self.steps_passed == 2))

    @property
    def mean_result(self) -> float:
        """What one attempt brings on average, after the fee, as a part of the starting account."""
        return float(np.mean(self.paid)) - self.rules.fee

    @property
    def simulation_error(self) -> float:
        """The part of the error that more attempts make smaller. It is not the whole error."""
        return float(np.std(self.paid)) / math.sqrt(self.paid.size)

    @property
    def uncertainty(self) -> float:
        """The standard error of ``mean_result``, with both parts in it."""
        return math.hypot(self.simulation_error, self.history_error)


def simulate_evaluation(
    history: npt.ArrayLike,
    rules: EvaluationRules,
    *,
    scale: float = 1.0,
    attempts: int = 5_000,
    block: int = 1,
    histories: int = 200,
    max_days: int = 2_000,
    seed: int = 0,
    fast: bool = False,
) -> EvaluationResults:
    """Play the evaluation with random pieces of a history of days.

    ``history``: one row for each day with the worst, the best and the last value of that day,
    each as a change since the last close and as a part of the starting account: (-0.01, 0.02,
    0.015).

    ``scale``: every number of the history is multiplied by it. 0.5 is half the position.

    ``block``: how many days in a row are taken from the history at a time (a block bootstrap).
    1 mixes all days. Real days come in calm and in wild weeks, and a longer block keeps them
    together.

    ``histories``: how many other histories are drawn from the given one, to see how far the
    result moves with them (``history_error``). 0 means that the history is no sample but the
    whole truth, as for a coin.

    ``max_days``: how long the two steps may take. If a single attempt is not decided by then,
    there is no result but a ValueError, because the slow attempts are not like the quick ones.

    ``fast``: compile the loop with numba, which has to be installed. The result is the same.
    """
    days = np.asarray(history, dtype=np.float64)
    if days.ndim != 2 or days.shape[1] != 3 or not np.isfinite(days).all():
        raise ValueError("history needs three numbers for each day: worst, best and last")
    if not ((days[:, 0] <= days[:, 2]) & (days[:, 2] <= days[:, 1])).all():
        raise ValueError("the last value of a day must lie between its worst and its best")
    if not 1 <= block <= len(days):
        raise ValueError(f"block must be between 1 and the {len(days)} days of the history")
    if not (scale > 0 and attempts > 0 and max_days > 0):
        raise ValueError("scale, attempts and max_days must be above 0")
    if histories < 0 or histories == 1:
        raise ValueError("histories must be 0 or at least 2")
    if histories and len(days) < _BLOCKS_NEEDED * block:
        raise ValueError(
            f"{len(days)} days are fewer than {_BLOCKS_NEEDED} blocks of {block}, too few to see "
            "how wrong the history may be. If it is the whole truth, as for a coin, pass "
            "histories=0"
        )

    days = scale * days
    play = _compiled() if fast else _play
    rng = np.random.default_rng(seed)
    length = max_days + rules.funded_days

    def paths(count: int) -> _Path:
        return _random_paths(rng, count, length, block, len(days))

    sizes = (
        min(_ATTEMPTS_AT_ONCE, attempts - done) for done in range(0, attempts, _ATTEMPTS_AT_ONCE)
    )
    ends = _play_all(play, days, (paths(size) for size in sizes), rules, max_days)
    if not histories:
        return EvaluationResults(rules, *ends, history_error=0.0)

    others = (
        _random_paths(rng, 1, len(days), block, len(days))[0][paths(_ATTEMPTS_PER_HISTORY)]
        for _ in range(histories)
    )
    _, _, paid = _play_all(play, days, others, rules, max_days)
    return EvaluationResults(
        rules, *ends, history_error=_spread_between(paid.reshape(histories, -1))
    )


def _random_paths(
    rng: np.random.Generator, count: int, length: int, block: int, days: int
) -> _Path:
    """Return one row for each attempt with the numbers of the days that it will see.

    After the last day of the history comes its first one, so that every day is equally likely.
    """
    starts = rng.integers(0, days, size=(count, math.ceil(length / block)))
    paths: _Path = (starts[:, :, np.newaxis] + np.arange(block)) % days
    return paths.reshape(count, -1)[:, :length]


def _spread_between(groups: npt.NDArray[np.float64]) -> float:
    """Return how much the means of the rows differ, without what so few numbers in a row cause."""
    between = float(np.var(groups.mean(axis=1), ddof=1))
    by_luck = float(np.mean(np.var(groups, axis=1, ddof=1))) / groups.shape[1]
    return math.sqrt(max(0.0, between - by_luck))


def _play_all(
    play: Callable[..., _Raw],
    days: _Days,
    paths: Iterable[_Path],
    rules: EvaluationRules,
    max_days: int,
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64], npt.NDArray[np.float64]]:
    """Play all paths, and insist that each attempt comes to an end."""
    goals = np.array([rules.first_goal, rules.second_goal])
    parts = [
        play(
            days,
            some,
            max_days,
            goals,
            rules.daily_loss,
            rules.total_loss,
            rules.split,
            rules.payout_every,
            rules.funded_days,
        )
        for some in paths
    ]
    steps_passed, used, paid, decided = (np.concatenate(part) for part in zip(*parts, strict=True))
    if not decided.all():
        raise ValueError(
            f"{np.count_nonzero(~decided)} of {decided.size} attempts were not decided after "
            f"{max_days} days: raise max_days"
        )
    return steps_passed, used, paid


def _play(
    days: _Days,
    paths: _Path,
    max_days: int,
    goals: npt.NDArray[np.float64],
    daily_loss: float,
    total_loss: float,
    split: float,
    payout_every: int,
    funded_days: int,
) -> _Raw:
    """Play each path to its end. Written with plain loops, so that numba can compile it."""
    attempts = len(paths)
    steps_passed = np.zeros(attempts, dtype=np.int64)
    used = np.zeros(attempts, dtype=np.int64)
    paid = np.zeros(attempts, dtype=np.float64)
    decided = np.zeros(attempts, dtype=np.bool_)
    for attempt in range(attempts):
        value, step, funded, count = 1.0, 0, 0, 0
        while not decided[attempt] and (step == 2 or count < max_days):
            day = paths[attempt, count]
            count += 1
            line = max(value - daily_loss, 1.0 - total_loss)
            if value + days[day, 0] <= line + _TOUCH:
                decided[attempt] = True
            elif step < 2 and value + days[day, 1] >= 1.0 + goals[step] - _TOUCH:
                step, value = step + 1, 1.0
            else:
                value += days[day, 2]
                if step == 2:
                    funded += 1
                    decided[attempt] = funded == funded_days
                    if value > 1.0 and (funded % payout_every == 0 or decided[attempt]):
                        paid[attempt] += split * (value - 1.0)
                        value = 1.0
        steps_passed[attempt], used[attempt] = step, count
    return steps_passed, used, paid, decided


@cache
def _compiled() -> Callable[..., _Raw]:
    from numba import njit  # noqa: PLC0415 - only needed on request, and slow to load

    return cast("Callable[..., _Raw]", njit(_play))
