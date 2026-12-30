"""Are the formulas right? They are compared with a race that is worked out step by step."""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from signal_engine.research import (
    EvaluationRules,
    chance_to_win,
    coin_days,
    expected_days,
    known_answer,
)

RULES = EvaluationRules(
    first_goal=0.06,
    second_goal=0.03,
    daily_loss=0.04,
    total_loss=0.05,
    fee=0.004,
    split=0.75,
    payout_every=1,
    funded_days=2_000,
)


def worked_out(up: int, down: int, heads: float) -> tuple[float, float]:
    """Follow the chance of every position, day by day, until the race is over."""
    place = np.zeros(up + down + 1)
    place[down] = 1.0
    won = days = 0.0
    while (running := place.sum()) > 1e-13:
        days += running
        moved = np.zeros_like(place)
        moved[2:] += heads * place[1:-1]
        moved[:-2] += (1 - heads) * place[1:-1]
        won += moved[-1]
        moved[[0, -1]] = 0.0
        place = moved
    return won, days


@pytest.mark.parametrize("heads", [0.5, 0.45, 0.6, 0.5000001])
@pytest.mark.parametrize(("up", "down"), [(1, 1), (5, 5), (8, 3), (2, 9)])
def test_the_formulas_agree_with_the_race_worked_out_by_hand(
    up: int, down: int, heads: float
) -> None:
    won, days = worked_out(up, down, heads)
    assert chance_to_win(up, down, heads) == pytest.approx(won, abs=1e-9)
    assert expected_days(up, down, heads) == pytest.approx(days, rel=1e-6)


@pytest.mark.parametrize(("steps", "heads"), [(400, 0.2), (2_000, 0.45)])
def test_a_long_race_with_a_bad_coin_has_an_answer_too(steps: int, heads: float) -> None:
    """The numbers on the way are larger than the largest one that a computer knows."""
    tiny = (heads / (1 - heads)) ** steps
    assert chance_to_win(steps, steps, heads) == pytest.approx(tiny, rel=1e-9, abs=0)
    assert expected_days(steps, steps, heads) == pytest.approx(steps / (1 - 2 * heads))


def test_a_long_race_with_a_good_coin_is_all_but_won() -> None:
    assert chance_to_win(400, 400, 0.8) == pytest.approx(1.0)
    assert expected_days(400, 400, 0.8) == pytest.approx(400 / 0.6)


def test_a_fair_coin_can_be_done_in_the_head() -> None:
    """Up 6 or down 5: the chance is 5 in 11. A round of one step up is won 5 times on average."""
    assert (chance_to_win(6, 5), expected_days(6, 5)) == (5 / 11, 30)
    answer = known_answer(RULES, step=0.01)
    assert answer.chance_of_first_step == pytest.approx(5 / 11)
    assert answer.chance_of_both_steps == pytest.approx(5 / 11 * 5 / 8)
    assert answer.mean_result == pytest.approx(5 / 11 * 5 / 8 * 5 * 0.01 * 0.75 - 0.004)


def test_a_daily_line_of_one_step_forgives_no_loss() -> None:
    strict = replace(RULES, daily_loss=0.01)
    answer = known_answer(strict, step=0.01, heads=0.6)
    assert answer.chance_of_first_step == pytest.approx(0.6**6)
    assert answer.chance_of_both_steps == pytest.approx(0.6**9)
    assert answer.mean_result == pytest.approx(0.6**9 * 1.5 * 0.01 * 0.75 - 0.004)


def test_a_daily_line_of_two_steps_never_matters_to_a_coin_with_one_step_a_day() -> None:
    assert known_answer(replace(RULES, daily_loss=0.02), step=0.01) == known_answer(
        RULES, step=0.01
    )


def test_the_days_of_a_coin() -> None:
    days = coin_days(0.01, heads=2, tails=1)
    assert days.tolist() == [[0.0, 0.01, 0.01], [0.0, 0.01, 0.01], [-0.01, 0.0, -0.01]]


@pytest.mark.parametrize(
    ("up", "down", "heads"), [(0, 5, 0.5), (5, 0, 0.5), (5, 5, 0.0), (5, 5, 1.0), (5, 5, math.nan)]
)
def test_a_race_that_cannot_be_run_is_refused(up: int, down: int, heads: float) -> None:
    with pytest.raises(ValueError, match="a race needs"):
        chance_to_win(up, down, heads)
    with pytest.raises(ValueError, match="a race needs"):
        expected_days(up, down, heads)


@pytest.mark.parametrize("step", [0.007, 0.5])
def test_a_goal_between_two_steps_has_no_known_answer(step: float) -> None:
    with pytest.raises(ValueError, match="not a whole number of steps"):
        known_answer(RULES, step=step)
