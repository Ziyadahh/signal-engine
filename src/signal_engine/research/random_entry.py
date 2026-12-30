"""Did the timing earn the money, or would random days have done as well?

Problem: a strategy that is mostly invested in a rising market looks good with any timing. Its
profit does not say whether the days were well chosen.

Lesson: the first run of this check gave a strategy the rank "exactly in the middle". It had
held one position over the whole period, so there was only one way to place it, and every random
placement was the strategy itself. Now the check says that such a strategy cannot be tested.

Limits: it judges the timing and nothing else. The choice of the market, the size of the
position and the costs are the same on both sides. If you try many strategies, one of them will
have a small chance by luck. And it cannot know that a strategy had to wait for its first
average: leave these days empty, or random trades will lie where the strategy could not trade.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import pandas as pd

_SAME = 1e-12  # the same days, added in another order, can differ by less than this


class NotTestableError(Exception):
    """The trades can be placed in one way only, so there is nothing to compare with."""


@dataclass(frozen=True)
class TimingResult:
    """How the strategy did against the same trades on random days.

    ``growth`` is the factor by which the strategy multiplied the money, and ``random_growth``
    holds the same factor for each random placement, in rising order. ``chance`` is the share of
    random placements, the strategy itself included, that did at least as well (statisticians
    call it a p-value): small means good timing.

    ``days`` are the days on which a position was possible, and ``placements`` says in how many
    ways the trades fit into them. With few ways no timing can be told from luck.
    """

    growth: float
    random_growth: npt.NDArray[np.float64]
    chance: float
    trades: int
    days_held: int
    days: int
    placements: int

    def __str__(self) -> str:
        """Return the result as a few short lines."""
        middle, tries = float(np.median(self.random_growth)), self.random_growth.size
        text = (
            f"the strategy     factor {self.growth:.2f} (trades: {self.trades}, days held: "
            f"{self.days_held:,} of {self.days:,})\n"
            f"on random days   factor {middle:.2f} in the middle of {tries:,} tries\n"
            f"chance           {self.chance:.2%} that random days do at least as well"
        )
        if self.placements <= tries:
            text += (
                f"\n                 ({self.placements:,} placements are possible, so it cannot be "
                f"below {1 / self.placements:.2%})"
            )
        return text


def compare_with_random_days(
    returns: npt.ArrayLike, held: npt.ArrayLike, *, draws: int = 2000, seed: int = 0
) -> TimingResult:
    """Place the same trades on random days, many times, and compare the growth.

    ``returns``: the return of the market on each day, 0.01 for one percent.

    ``held``: for each day, whether the strategy held a position *during* this day, so that it
    earned the return of this day: True or False, or 1 and 0. Leave the first days empty when
    the strategy could not trade yet, in pandas for example with
    ``(prices > average).where(average.notna()).shift(1)``. They count on neither side.

    Both are compared by their place. So two pandas Series have to carry the same dates.

    Each random placement has the same number of trades with the same lengths. Their order and
    the days between them are random, with at least one free day in between, and every possible
    placement is equally likely.
    """
    days, position = _days_that_count(returns, held)
    if draws < 1:
        raise ValueError("at least one draw is needed")
    starts, lengths = find_trades(position)
    placements = count_placements(lengths, days.size)
    if placements < 2:
        raise NotTestableError(
            f"{lengths.size} trades in {days.size} days can be placed in one way only"
        )
    grown = np.concatenate([[0.0], np.cumsum(np.log1p(days))])

    def growth_of(starts: npt.NDArray[np.int64], lengths: npt.NDArray[np.int64]) -> float:
        return float((grown[starts + lengths] - grown[starts]).sum())

    actual = growth_of(starts, lengths)
    rng = np.random.default_rng(seed)
    drawn = np.sort([growth_of(*place_at_random(lengths, days.size, rng)) for _ in range(draws)])
    as_good = int(np.count_nonzero(drawn >= actual - _SAME))
    return TimingResult(
        growth=math.exp(actual),
        random_growth=np.exp(drawn),
        chance=max((1 + as_good) / (1 + draws), 1 / placements),
        trades=int(lengths.size),
        days_held=int(lengths.sum()),
        days=int(days.size),
        placements=placements,
    )


def find_trades(
    held: npt.NDArray[np.bool_],
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Return the first day and the length of each unbroken stretch of days with a position."""
    padded = np.concatenate([[0], held.astype(np.int64), [0]])
    steps = np.diff(padded)
    starts = np.flatnonzero(steps == 1)
    return starts, np.flatnonzero(steps == -1) - starts


def count_placements(lengths: npt.NDArray[np.int64], days: int) -> int:
    """Return in how many ways the trades fit into the days, with a free day between them."""
    trades = int(lengths.size)
    if trades == 0:
        return 1
    orders = math.factorial(trades)
    for same_length in Counter(lengths.tolist()).values():
        orders //= math.factorial(same_length)
    return orders * math.comb(_spare_days(lengths, days) + trades, trades)


def place_at_random(
    lengths: npt.NDArray[np.int64], days: int, rng: np.random.Generator
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Return the starts and the lengths of the trades in a random order on random days.

    Think of the spare days and the trades as a row of items: choosing the places of the trades
    in this row makes every way to spread the spare days equally likely.
    """
    trades = lengths.size
    shuffled = rng.permutation(lengths)
    places = np.sort(rng.choice(_spare_days(lengths, days) + trades, size=trades, replace=False))
    before = np.concatenate([[0], np.cumsum(shuffled)[:-1]])
    # Before trade i: places[i] - i spare days, i days that keep trades apart, and earlier trades.
    return places + before, shuffled


def _days_that_count(
    returns: npt.ArrayLike, held: npt.ArrayLike
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.bool_]]:
    """Return both lists without the first days on which no position was possible yet."""
    if (
        isinstance(returns, pd.Series)
        and isinstance(held, pd.Series)
        and not returns.index.equals(held.index)
    ):
        raise ValueError("returns and held are about different days")
    days = np.asarray(returns, dtype=np.float64)
    try:
        position = np.asarray(held, dtype=np.float64)
    except (TypeError, ValueError) as error:
        raise ValueError("held must be True or False on each day, or 1 or 0") from error
    if days.ndim != 1 or days.shape != position.shape:
        raise ValueError("returns and held must be two lists of the same length")
    known = np.flatnonzero(~np.isnan(position))
    if known.size == 0:
        raise ValueError("held has no day on which a position was possible")
    days, position = days[known[0] :], position[known[0] :]
    if known.size < position.size:
        raise ValueError("held is empty after its first known day")
    if not np.isin(position, (0, 1)).all():
        raise ValueError(
            "held must be True or False on each day, or 1 or 0. A short position or a part of a "
            "position cannot be tested"
        )
    if not (np.isfinite(days).all() and (days > -1).all()):
        raise ValueError("every return must be a number above -1")
    return days, position == 1


def _spare_days(lengths: npt.NDArray[np.int64], days: int) -> int:
    """Return the days without a position that are not needed to keep the trades apart."""
    return days - int(lengths.sum()) - (int(lengths.size) - 1)
