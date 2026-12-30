"""A strategy that turns random prices into a fortune, because one word is missing.

Run it: python examples/planted_leak.py
"""

from __future__ import annotations

from textwrap import indent

import numpy as np
import pandas as pd

from signal_engine.causality import LookAheadError, assert_causal


def random_prices(days: int = 750) -> pd.Series:
    """Return prices whose daily moves are pure chance, with an average of zero.

    The moves are plain percentages. So whatever a strategy knows about the past, the average of
    what it earns on the next day is exactly zero.
    """
    moves = np.random.default_rng(1).normal(0, 0.01, days)
    dates = pd.bdate_range("2031-01-01", periods=days)
    return pd.Series(100 * np.cumprod(1 + moves), index=dates, name="close")


def above_average(prices: pd.Series) -> pd.Series:
    """Say for each day whether its close is above the average of the last ten closes."""
    return prices > prices.rolling(10).mean()


def shiny_positions(prices: pd.Series) -> pd.Series:
    """Hold on the days with a good close. Which days these are is only known in the evening."""
    return above_average(prices)


def honest_positions(prices: pd.Series) -> pd.Series:
    """Hold on the days after a good close."""
    return above_average(prices).shift(1, fill_value=False)


def what_becomes_of_100(prices: pd.Series, held: pd.Series) -> str:
    """Return the money at the end, with 100 at the start and without any costs."""
    return f"{100 * np.prod(1 + prices.pct_change().where(held, 0.0)):,.0f}"


def main() -> None:
    """Tell the story."""
    prices = random_prices()
    print(f"{len(prices)} days of random prices. On average no strategy earns anything here.\n")

    print("1. The shiny result")
    print(f"   100 became {what_becomes_of_100(prices, shiny_positions(prices))}\n")

    print("2. The detector: assert_causal(shiny_positions, prices, lag=1)")
    try:
        assert_causal(shiny_positions, prices, lag=1)
    except LookAheadError as error:
        print(indent(str(error), "   ") + "\n")
    else:
        raise SystemExit("the detector missed the leak")

    print("3. The honest result, after one shift: assert_causal(honest_positions, prices, lag=1)")
    assert_causal(honest_positions, prices, lag=1)
    print("   The detector has nothing to say.")
    print(f"   100 became {what_becomes_of_100(prices, honest_positions(prices))}")


if __name__ == "__main__":
    main()
