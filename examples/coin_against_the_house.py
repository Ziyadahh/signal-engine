"""Let a coin play a trading evaluation, and compare the simulator with the exact answer.

Run it: python examples/coin_against_the_house.py
"""

from __future__ import annotations

import math

from signal_engine.research import EvaluationRules, coin_days, known_answer, simulate_evaluation

RULES = EvaluationRules(
    first_goal=0.06,
    second_goal=0.03,
    daily_loss=0.04,
    total_loss=0.05,
    fee=0.012,
    split=0.75,
    payout_every=1,
    funded_days=1_000,
)
STEP = 0.01
ATTEMPTS = 8_000
HEADS, TAILS = 134, 116  # one lucky year of a fair coin


def play(name: str, heads: int) -> float:
    """Print one line of the table and return the largest difference in standard errors."""
    exact = known_answer(RULES, STEP, heads / 100)
    coin = coin_days(STEP, heads, 100 - heads)
    played = simulate_evaluation(coin, RULES, attempts=ATTEMPTS, histories=0)
    print(
        f"{name:<14} {heads}%  "
        f"{exact.chance_of_both_steps:10.1%} {played.chance_of_both_steps:10.1%}  "
        f"{exact.mean_result:+12.2%} {played.mean_result:+10.2%}"
    )
    spread = math.sqrt(exact.chance_of_both_steps * (1 - exact.chance_of_both_steps) / ATTEMPTS)
    return max(
        abs(played.chance_of_both_steps - exact.chance_of_both_steps) / spread,
        abs(played.mean_result - exact.mean_result) / played.simulation_error,
    )


def show_a_short_history() -> None:
    """Forget the chances of the fair coin, and judge it by its last days as one has to do."""
    days = HEADS + TAILS
    luck = sum(math.comb(days, heads) for heads in range(HEADS, days + 1)) / 2**days
    results = simulate_evaluation(coin_days(STEP, HEADS, TAILS), RULES, attempts=ATTEMPTS)
    print(f"A strategy is known from its past only. So look at {days} days of the fair coin and")
    print(f"at nothing else. It had some luck and showed heads on {HEADS} of them, as it does in")
    print(f"{luck:.0%} of all such years:\n")
    print(f"  one attempt seems to bring    {results.mean_result:+.2%}")
    print(f"  error from {ATTEMPTS:,} attempts     {results.simulation_error:.2%}")
    print(f"  error from only {days} days      {results.history_error:.2%}\n")
    print("More attempts make only the small error smaller. The large one says that this result")
    print("means nothing yet.")


def main() -> None:
    """Tell the story."""
    print("Each day a coin wins or loses 1% of the account. The rules of this made-up contract:")
    print(f"goals of {RULES.first_goal:.0%} and {RULES.second_goal:.0%}, ", end="")
    print(
        f"loss lines at {RULES.daily_loss:.0%} a day and {RULES.total_loss:.0%} in total, ", end=""
    )
    print(f"a fee of {RULES.fee:.1%}, {RULES.split:.0%} of the profit.\n")
    print("                      both steps passed       result of one attempt")
    print("                      formula  simulator       formula  simulator")
    largest = max(play("a fair coin", 50), play("a bad coin", 48), play("a good coin", 52))

    print(
        f"\nThe largest difference is {largest:.1f} standard errors ({ATTEMPTS:,} attempts each)."
    )
    if largest > 4:
        raise SystemExit("That is too much for chance: the simulator is wrong.")
    print("So the simulator may be asked about a strategy.\n")
    worth = f"{known_answer(RULES, STEP).mean_result + RULES.fee:.2%}"
    print(f"The fair coin has no skill, and still an attempt is worth {worth} before the fee,")
    print("because the fee is all that can be lost. So compare a strategy with the coin, and")
    print("not with zero.\n")
    show_a_short_history()


if __name__ == "__main__":
    main()
