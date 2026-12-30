"""Does the control tell real timing from luck, and are the random placements fair?"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from signal_engine.research import NotTestableError, TimingResult, compare_with_random_days
from signal_engine.research.random_entry import count_placements, find_trades, place_at_random


def held_from(
    starts: npt.NDArray[np.int64], lengths: npt.NDArray[np.int64], days: int
) -> npt.NDArray[np.bool_]:
    held = np.zeros(days, dtype=bool)
    for start, length in zip(starts, lengths, strict=True):
        held[start : start + length] = True
    return held


def test_the_growth_is_what_the_held_days_earned() -> None:
    result = compare_with_random_days([0.10, -0.50, 0.20, 0.0], [True, False, True, False], draws=9)
    assert result.growth == pytest.approx(1.10 * 1.20)
    assert (result.trades, result.days_held, result.days) == (2, 2, 4)
    assert result.placements == 3


def test_good_timing_in_a_market_that_goes_nowhere_is_recognised() -> None:
    returns = np.random.default_rng(3).normal(0, 0.01, 600)
    helped = np.zeros(600, dtype=bool)
    for start in range(0, 600, 20):
        block = returns[start : start + 20]
        helped[start : start + 10] = block[:10].sum() > block[10:].sum()
        helped[start + 10 : start + 20] = ~helped[start : start + 10]
    result = compare_with_random_days(returns, helped)
    assert result.chance < 0.001


def test_a_rising_market_alone_is_not_timing() -> None:
    """The strategy makes a good profit and has no skill at all."""
    rng = np.random.default_rng(8)
    returns = rng.normal(0.001, 0.01, 1000)
    held = np.ones(1000, dtype=bool)
    held[rng.choice(1000, 60, replace=False)] = False
    result = compare_with_random_days(returns, held)
    assert result.growth > 1.5
    assert result.chance > 0.2


def test_luck_is_called_skill_as_often_as_the_chance_says() -> None:
    """For strategies without skill every chance is equally likely, so 1 in 10 is below 0.1."""
    rng = np.random.default_rng(5)
    chances = []
    for seed in range(300):
        returns = rng.normal(0, 0.01, 120)
        held = rng.random(120) < 0.4
        chances.append(compare_with_random_days(returns, held, draws=99, seed=seed).chance)
    share = np.mean(np.array(chances) <= 0.1)
    assert abs(share - 0.1) < 4 * np.sqrt(0.1 * 0.9 / 300)
    assert abs(np.mean(chances) - 0.5) < 4 * np.sqrt(1 / 12 / 300)


def trades_from(first: int, days: int, rng: np.random.Generator) -> npt.NDArray[np.float64]:
    """Return trades on random days from day ``first`` on. The days before it are left empty."""
    lengths = rng.integers(3, 12, size=6)
    held = held_from(*place_at_random(lengths, days - first, rng), days - first)
    return np.concatenate([np.full(first, np.nan), held])


def test_days_before_the_first_possible_trade_are_no_days_for_the_rivals_either() -> None:
    """The market falls while an average fills up, and only the rivals could lose money there.

    The strategies have no skill. Without the empty days most of them look skilled.
    """
    rng = np.random.default_rng(6)
    right, wrong = [], []
    for seed in range(200):
        falls, rises = rng.normal(-0.01, 0.01, 60), rng.normal(0.005, 0.01, 120)
        returns, held = np.concatenate([falls, rises]), trades_from(60, 180, rng)
        right.append(compare_with_random_days(returns, held, draws=99, seed=seed).chance)
        filled = np.nan_to_num(held)
        wrong.append(compare_with_random_days(returns, filled, draws=99, seed=seed).chance)
    assert abs(np.mean(np.array(right) <= 0.1) - 0.1) < 4 * np.sqrt(0.1 * 0.9 / 200)
    assert np.mean(np.array(wrong) <= 0.1) > 0.5


def test_empty_first_days_give_the_result_of_the_days_after_them() -> None:
    returns = np.random.default_rng(7).normal(0, 0.01, 100)
    held = np.arange(80) % 9 < 4
    after = compare_with_random_days(returns[20:], held, draws=50)
    returns[:3] = np.nan  # a return that does not count may be empty as well
    whole = compare_with_random_days(returns, np.concatenate([[np.nan] * 20, held]), draws=50)
    assert (whole.growth, whole.chance, whole.days) == (after.growth, after.chance, 80)


def test_what_pandas_makes_of_a_shift_can_be_handed_over() -> None:
    prices = pd.Series(100 + np.random.default_rng(2).normal(0, 1, 90).cumsum())
    average = prices.rolling(20).mean()
    held = (prices > average).where(average.notna()).shift(1)
    result = compare_with_random_days(prices.pct_change(), held, draws=50)
    assert result.days == 90 - 20
    assert result.days_held == int((prices > average)[:-1].sum())


def test_two_columns_about_different_days_are_not_compared() -> None:
    """They have the same length, so by position a return would meet the wrong day."""
    days = pd.date_range("2031-01-01", periods=60)
    returns = pd.Series(np.random.default_rng(4).normal(0, 0.01, 60), index=days)
    held = pd.Series(np.arange(60) % 9 < 4, index=days)
    compare_with_random_days(returns, held, draws=5)
    for wrong in (held.shift(1, freq="D"), held[::-1]):
        with pytest.raises(ValueError, match="different days"):
            compare_with_random_days(returns, wrong, draws=5)
    compare_with_random_days(returns, wrong.to_numpy(), draws=5)


@given(
    lengths=st.lists(st.integers(1, 6), min_size=1, max_size=6),
    extra=st.integers(0, 12),
    seed=st.integers(0, 10_000),
)
def test_a_random_placement_keeps_the_trades_as_they_are(
    lengths: list[int], extra: int, seed: int
) -> None:
    days = sum(lengths) + len(lengths) - 1 + extra
    placed = place_at_random(np.array(lengths), days, np.random.default_rng(seed))
    starts, found = find_trades(held_from(*placed, days))
    assert sorted(found) == sorted(lengths)
    np.testing.assert_array_equal(starts, placed[0])


def test_every_possible_placement_is_equally_likely() -> None:
    """Two trades of 1 and 2 days in 6 days: there are twelve ways, and none is preferred."""
    rng = np.random.default_rng(2)
    lengths = np.array([1, 2])
    draws = 12_000
    seen = Counter(held_from(*place_at_random(lengths, 6, rng), 6).tobytes() for _ in range(draws))
    assert len(seen) == count_placements(lengths, 6) == 12
    expected = draws / 12
    assert max(abs(count - expected) for count in seen.values()) < 5 * np.sqrt(expected)


@pytest.mark.parametrize(
    ("lengths", "days", "ways"),
    [([], 5, 1), ([5], 5, 1), ([4], 5, 2), ([2, 2], 5, 1), ([1, 3], 5, 2), ([1, 1], 4, 3)],
)
def test_the_number_of_placements_is_counted_right(
    lengths: list[int], days: int, ways: int
) -> None:
    assert count_placements(np.array(lengths, dtype=np.int64), days) == ways


@pytest.mark.parametrize("held", [[True] * 5, [False] * 5, [True, True, False, True, True]])
def test_trades_that_fit_in_one_way_only_cannot_be_tested(held: list[bool]) -> None:
    """The mistake that taught the lesson: "always invested" once got a rank in the middle."""
    with pytest.raises(NotTestableError, match="one way only"):
        compare_with_random_days([0.01, 0.02, -0.01, 0.0, 0.01], held)


def test_two_ways_are_enough_for_a_result() -> None:
    result = compare_with_random_days([0.5, 0.0, 0.0], [True, True, False], draws=99)
    assert set(result.random_growth.round(6)) == {1.0, 1.5}


def test_equal_days_give_no_verdict() -> None:
    result = compare_with_random_days([0.01] * 50, [True] * 10 + [False] * 40, draws=50)
    assert result.chance == 1.0


def test_the_chance_is_never_zero() -> None:
    returns = [0.0] * 30 + [0.05] * 5 + [0.0] * 30
    held = [False] * 30 + [True] * 5 + [False] * 30
    assert compare_with_random_days(returns, held, draws=1).chance == 0.5
    assert compare_with_random_days(returns, held, draws=3).chance == 0.25


def test_the_chance_is_never_below_what_the_placements_allow() -> None:
    """The best of 51 placements. No number of draws can make it rarer than one in 51."""
    returns = [0.1] * 10 + [0.0] * 50
    held = [True] * 10 + [False] * 50
    chances = {
        compare_with_random_days(returns, held, draws=draws, seed=seed).chance
        for draws in (100, 500)
        for seed in range(20)
    }
    assert min(chances) == 1 / 51


def test_the_same_seed_gives_the_same_result() -> None:
    returns = np.random.default_rng(1).normal(0, 0.01, 100)
    held = np.arange(100) % 7 < 3
    first, second = (compare_with_random_days(returns, held, draws=50, seed=6) for _ in range(2))
    np.testing.assert_array_equal(first.random_growth, second.random_growth)
    other = compare_with_random_days(returns, held, draws=50, seed=7)
    assert not np.array_equal(first.random_growth, other.random_growth)


def test_the_result_can_be_read() -> None:
    result = TimingResult(
        growth=1.1,
        random_growth=np.array([0.9, 1.0, 1.2]),
        chance=0.5,
        trades=2,
        days_held=9,
        days=30,
        placements=4,
    )
    text = (
        "the strategy     factor 1.10 (trades: 2, days held: 9 of 30)\n"
        "on random days   factor 1.00 in the middle of 3 tries\n"
        "chance           50.00% that random days do at least as well"
    )
    assert str(result) == text
    assert str(replace(result, placements=3)) == (
        f"{text}\n                 (3 placements are possible, so it cannot be below 33.33%)"
    )


@pytest.mark.parametrize(
    ("returns", "held", "draws", "message"),
    [
        ([0.01, 0.02], [True], 10, "same length"),
        ([[0.01]], [[True]], 10, "same length"),
        ([0.01, float("nan")], [True, False], 10, "above -1"),
        ([0.01, -1.0], [True, False], 10, "above -1"),
        ([0.01, 0.02], [True, False], 0, "at least one draw"),
        ([0.01, float("nan")], [float("nan"), True], 10, "above -1"),
        ([0.01] * 3, [True, None, False], 10, "empty after its first"),
        ([0.01] * 3, [None, float("nan"), None], 10, "has no day"),
        ([0.01] * 3, [0.0, -1.0, 0.0], 10, "short position"),
        ([0.01] * 3, [0.0, 0.5, 0.0], 10, "part of a position"),
        ([0.01] * 3, ["yes", "no", "no"], 10, "True or False"),
        ([0.01] * 3, pd.array([True, None, False], dtype="boolean"), 10, "held "),
    ],
)
def test_unusable_input_is_refused(
    returns: list[float], held: npt.ArrayLike, draws: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        compare_with_random_days(returns, held, draws=draws)
