"""Does the simulator know the answers for a coin, and does it count the bad news first?"""

from __future__ import annotations

import importlib.util
import math
from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from signal_engine.research import (
    EvaluationResults,
    EvaluationRules,
    coin_days,
    expected_days,
    known_answer,
    simulate_evaluation,
)
from signal_engine.research.evaluation import _play, _play_all, _random_paths, _spread_between

RULES = EvaluationRules(
    first_goal=0.06,
    second_goal=0.03,
    daily_loss=0.04,
    total_loss=0.05,
    fee=0.004,
    split=0.75,
    payout_every=1,
    funded_days=600,
)
NOTHING = (0.0, 0.0, 0.0)


def play(
    *days: tuple[float, float, float], rules: EvaluationRules = RULES, max_days: int = 9
) -> EvaluationResults:
    """Play these days in this order, once. Nothing happens on the days after them."""
    history = np.array([*days, *[NOTHING] * (max_days + rules.funded_days - len(days))])
    in_order = np.arange(len(history))[np.newaxis]
    ends = _play_all(_play, history, [in_order], rules, max_days)
    return EvaluationResults(rules, *ends, history_error=0.0)


@pytest.mark.parametrize(
    "rules",
    [RULES, replace(RULES, daily_loss=0.01, first_goal=0.02, second_goal=0.01)],
    ids=["loose daily line", "strict daily line"],
)
@pytest.mark.parametrize(
    ("heads", "tails"), [(1, 1), (13, 12), (9, 11)], ids=["fair", "up", "down"]
)
def test_the_simulator_knows_the_answer_for_a_coin(
    heads: int, tails: int, rules: EvaluationRules
) -> None:
    attempts = 3_000
    coin = coin_days(0.01, heads, tails)
    results = simulate_evaluation(coin, rules, attempts=attempts, histories=0, max_days=600)
    expected = known_answer(rules, step=0.01, heads=heads / (heads + tails))

    def within_reach(found: float, chance: float) -> bool:
        return abs(found - chance) <= 4 * math.sqrt(chance * (1 - chance) / attempts)

    assert within_reach(results.chance_of_first_step, expected.chance_of_first_step)
    assert within_reach(results.chance_of_both_steps, expected.chance_of_both_steps)
    assert abs(results.mean_result - expected.mean_result) <= 4 * results.simulation_error


@pytest.mark.parametrize("days", [250, 2_500])
def test_the_error_from_a_short_history_is_the_one_that_the_formula_gives(days: int) -> None:
    """A fair coin is known through these days only, and how often they show heads is luck."""
    shares = range(days // 4, days * 3 // 4 + 1)
    chances = [math.comb(days, ups) / 2**days for ups in shares]
    answers = np.array([known_answer(RULES, 0.01, ups / days).mean_result for ups in shares])
    middle = np.average(answers, weights=chances)
    expected = math.sqrt(np.average((answers - middle) ** 2, weights=chances))

    seen = coin_days(0.01, days // 2, days // 2)
    results = simulate_evaluation(seen, RULES, attempts=1_000, max_days=1_500)
    assert results.history_error == pytest.approx(expected, rel=0.25)


def test_the_error_from_the_history_changes_nothing_about_the_attempts() -> None:
    known_well = coin_days(0.01, 500, 500)
    with_error, without = (
        simulate_evaluation(known_well, RULES, attempts=300, histories=histories, max_days=900)
        for histories in (50, 0)
    )
    np.testing.assert_array_equal(with_error.paid, without.paid)
    assert with_error.history_error > 0
    assert without.history_error == 0
    assert without.uncertainty == without.simulation_error


def test_the_luck_within_a_history_does_not_count_as_a_difference_between_two() -> None:
    """The means are 1 and 5, so their variance is 8. Two numbers in a row explain 1 of it."""
    assert _spread_between(np.array([[0.0, 2.0], [4.0, 6.0]])) == pytest.approx(math.sqrt(8 - 1))
    assert _spread_between(np.array([[0.0, 9.0], [1.0, 8.0]])) == 0


def test_a_history_that_always_ends_the_same_way_has_no_error() -> None:
    always_up = [(0.0, 0.01, 0.01)] * 10
    rules = replace(RULES, funded_days=5)
    results = simulate_evaluation(always_up, rules, attempts=20, histories=20, max_days=20)
    assert results.mean_result == pytest.approx(5 * 0.01 * 0.75 - 0.004)
    assert results.uncertainty == pytest.approx(0, abs=1e-12)


def test_the_race_takes_as_long_as_the_formula_says() -> None:
    results = simulate_evaluation(coin_days(0.01), RULES, attempts=3_000, histories=0, max_days=600)
    lost_at_once = results.days[results.steps_passed == 0]
    both_steps = expected_days(6, 5) + 5 / 11 * expected_days(3, 5)
    funded = 5 * 6
    expected = both_steps + 5 / 11 * 5 / 8 * funded
    assert results.days.mean() == pytest.approx(expected, rel=0.08)
    assert lost_at_once.min() == 5


def test_the_summary_of_four_attempts_can_be_done_in_the_head() -> None:
    results = EvaluationResults(
        rules=RULES,
        steps_passed=np.array([0, 1, 2, 2]),
        days=np.array([5, 9, 40, 80]),
        paid=np.array([0.0, 0.0, 0.02, 0.02]),
        history_error=0.012,
    )
    assert results.chance_of_first_step == 0.75
    assert results.chance_of_both_steps == 0.5
    assert results.mean_result == pytest.approx(0.01 - 0.004)
    assert results.simulation_error == pytest.approx(0.01 / 2)
    assert results.uncertainty == pytest.approx(0.013)  # 5, 12 and 13: a right angle


@pytest.mark.parametrize("fast", [False, True])
def test_the_worst_price_of_a_day_counts_before_the_best(fast: bool) -> None:
    if fast:
        pytest.importorskip("numba")
    wild_day = [(-0.05, 0.06, 0.05)]
    results = simulate_evaluation(wild_day, RULES, attempts=1, histories=0, max_days=1, fast=fast)
    assert results.steps_passed.tolist() == [0]
    assert results.days.tolist() == [1]


def test_touching_a_line_is_the_end_and_touching_the_goal_is_enough() -> None:
    assert play((-0.04, 0.0, 0.0)).steps_passed.tolist() == [0]
    assert play((-0.0399, 0.06, 0.0), (0.0, 0.03, 0.0)).steps_passed.tolist() == [2]


def test_the_daily_line_starts_at_the_last_close() -> None:
    """Up 3 and then down 4 in one day breaks the daily line, although only 1 is lost in total."""
    assert play((0.0, 0.03, 0.03), (-0.04, 0.0, -0.02)).days.tolist() == [2]
    assert play(
        (0.0, 0.03, 0.03), (-0.039, 0.0, -0.02), (0.0, 0.05, 0.0), (0.0, 0.03, 0.0)
    ).steps_passed.tolist() == [2]


def test_the_total_line_stays_where_it_was() -> None:
    """Three days with a loss of 2 each touch no daily line, and the third touches the total one."""
    slow_loss = (-0.02, 0.0, -0.02)
    results = play(slow_loss, slow_loss, slow_loss)
    assert (results.steps_passed.tolist(), results.days.tolist()) == ([0], [3])


def test_the_second_step_starts_from_scratch() -> None:
    passed = (0.0, 0.06, 0.06)
    lost = [(-0.03, 0.0, -0.03), (-0.02, 0.0, -0.02)]
    assert play(passed, *lost).steps_passed.tolist() == [1]


def test_the_profit_is_split_and_paid_on_time() -> None:
    rules = replace(RULES, payout_every=2, funded_days=4)
    steps = [(0.0, 0.06, 0.0), (0.0, 0.03, 0.0)]
    funded = [(0.0, 0.01, 0.01), (0.0, 0.01, 0.01), (-0.01, 0.0, -0.01), (0.0, 0.03, 0.03)]
    results = play(*steps, *funded, rules=rules, max_days=2)
    assert results.paid.tolist() == pytest.approx([0.75 * (0.02 + 0.02)])
    assert results.days.tolist() == [6]
    assert results.mean_result == pytest.approx(0.75 * 0.04 - 0.004)


def test_the_profit_since_the_last_payout_is_paid_at_the_end() -> None:
    rules = replace(RULES, payout_every=3, funded_days=4)
    steps = [(0.0, 0.06, 0.0), (0.0, 0.03, 0.0)]
    results = play(*steps, *[(0.0, 0.01, 0.01)] * 4, rules=rules, max_days=2)
    assert results.paid.tolist() == pytest.approx([0.75 * (0.03 + 0.01)])


def test_the_profit_may_be_paid_only_once_at_the_very_end() -> None:
    rules = replace(RULES, payout_every=4, funded_days=4)
    steps = [(0.0, 0.06, 0.0), (0.0, 0.03, 0.0)]
    results = play(*steps, *[(0.0, 0.01, 0.01)] * 4, rules=rules, max_days=2)
    assert results.paid.tolist() == pytest.approx([0.75 * 0.04])


def test_a_loss_in_the_funded_account_is_not_paid_by_you() -> None:
    steps = [(0.0, 0.06, 0.0), (0.0, 0.03, 0.0)]
    results = play(*steps, (0.0, 0.01, 0.01), (-0.04, 0.0, -0.04), (0.0, 0.09, 0.09))
    assert results.steps_passed.tolist() == [2]
    assert results.paid.tolist() == pytest.approx([0.75 * 0.01])


def test_the_scale_multiplies_every_day() -> None:
    once, twice = (
        simulate_evaluation(
            coin_days(step, 50, 50), RULES, scale=scale, attempts=200, histories=20, max_days=900
        )
        for step, scale in ((0.01, 1.0), (0.005, 2.0))
    )
    np.testing.assert_array_equal(once.steps_passed, twice.steps_passed)
    np.testing.assert_allclose(once.paid, twice.paid)
    assert once.history_error == pytest.approx(twice.history_error)


def test_an_attempt_without_an_end_gives_no_result() -> None:
    with pytest.raises(ValueError, match=r"of 100 attempts were not decided after 10 days"):
        simulate_evaluation(coin_days(0.01), RULES, attempts=100, histories=0, max_days=10)


def test_the_last_day_counts_and_the_day_after_it_does_not() -> None:
    lost_on_the_second_day = [NOTHING, (-0.05, 0.0, -0.05)]
    assert play(*lost_on_the_second_day, max_days=2).days.tolist() == [2]
    with pytest.raises(ValueError, match="1 of 1 attempts were not decided after 1 days"):
        play(*lost_on_the_second_day, max_days=1)


def test_a_block_is_an_unbroken_piece_and_may_begin_on_every_day() -> None:
    """After the last day comes the first one. Otherwise the days at both ends would be rare."""
    paths = _random_paths(np.random.default_rng(3), count=400, length=23, block=5, days=30)
    assert paths.shape == (400, 23)
    whole_blocks = paths[:, :20].reshape(-1, 5)
    assert (np.diff(whole_blocks) % 30 == 1).all()
    assert set(whole_blocks[:, 0]) == set(range(30))


def test_too_few_blocks_cannot_show_how_wrong_the_history_may_be() -> None:
    """A block of the whole history would find no error at all, because no other day comes in."""
    history = coin_days(0.01, 50, 49)
    simulate_evaluation(history, RULES, attempts=10, block=9, histories=2, max_days=2_000)
    with pytest.raises(ValueError, match="99 days are fewer than 10 blocks of 10"):
        simulate_evaluation(history, RULES, attempts=10, block=10, max_days=2_000)


def test_the_same_seed_gives_the_same_result() -> None:
    first, second, other = (
        simulate_evaluation(
            coin_days(0.01, 50, 50), RULES, attempts=300, histories=20, max_days=900, seed=seed
        )
        for seed in (1, 1, 2)
    )
    assert first.days.shape == (300,)
    np.testing.assert_array_equal(first.days, second.days)
    assert first.history_error == second.history_error
    assert not np.array_equal(first.days, other.days)


@pytest.mark.skipif(importlib.util.find_spec("numba") is None, reason="numba is not installed")
def test_the_compiled_loop_gives_exactly_the_same_result() -> None:
    rng = np.random.default_rng(12)
    close = rng.normal(0.0005, 0.012, 500)
    history = np.column_stack(
        [
            np.minimum(close, 0) - rng.exponential(0.004, 500),
            np.maximum(close, 0) + rng.exponential(0.004, 500),
            close,
        ]
    )
    rules = replace(RULES, payout_every=10, funded_days=250)
    plain, compiled = (
        simulate_evaluation(
            history, rules, attempts=700, block=5, histories=10, max_days=900, fast=fast
        )
        for fast in (False, True)
    )
    assert 0 < plain.chance_of_both_steps < 1
    np.testing.assert_array_equal(plain.steps_passed, compiled.steps_passed)
    np.testing.assert_array_equal(plain.days, compiled.days)
    np.testing.assert_allclose(plain.paid, compiled.paid, rtol=1e-12, atol=0)
    assert plain.history_error == pytest.approx(compiled.history_error)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"history": [[0.0, 0.01]]}, "three numbers for each day"),
        ({"history": [[0.0, math.nan, 0.0]]}, "three numbers for each day"),
        ({"history": [[0.01, 0.02, 0.0]]}, "between its worst and its best"),
        ({"history": [[0.0, 0.01, 0.02]]}, "between its worst and its best"),
        ({"block": 0}, "block must be between 1 and the 2 days"),
        ({"block": 3}, "block must be between 1 and the 2 days"),
        ({"attempts": 0}, "must be above 0"),
        ({"scale": 0.0}, "must be above 0"),
        ({"max_days": 0}, "must be above 0"),
        ({"histories": 1}, "histories must be 0 or at least 2"),
        ({"histories": 200}, "2 days are fewer than 10 blocks of 1"),
    ],
)
def test_unusable_input_is_refused(change: dict[str, Any], message: str) -> None:
    arguments = {"history": coin_days(0.01), "rules": RULES, "histories": 0, **change}
    with pytest.raises(ValueError, match=message):
        simulate_evaluation(**arguments)


@pytest.mark.parametrize(
    "change",
    [
        {"first_goal": 0.0},
        {"daily_loss": -0.01},
        {"total_loss": math.nan},
        {"fee": -0.01},
        {"split": 1.01},
        {"funded_days": 0},
        {"payout_every": RULES.funded_days + 1},
    ],
)
def test_a_contract_that_makes_no_sense_is_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=next(iter(change))):
        replace(RULES, **change)


def test_a_contract_may_cost_nothing_and_leave_you_everything() -> None:
    generous = replace(RULES, fee=0.0, split=1.0)
    results = play((0.0, 0.06, 0.0), (0.0, 0.03, 0.0), (0.0, 0.02, 0.02), rules=generous)
    assert results.mean_result == pytest.approx(0.02)
