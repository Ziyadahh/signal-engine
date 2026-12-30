"""Two strategies make money in the same rising market. Only one of them has any skill.

Run it: python examples/does_timing_matter.py
"""

from __future__ import annotations

from textwrap import indent

import numpy as np
import numpy.typing as npt

from signal_engine.research import compare_with_random_days

DAYS = 2_000


def moods(rng: np.random.Generator) -> npt.NDArray[np.bool_]:
    """Return for each day whether the mood is good. A mood lasts 25 days on average."""
    good: npt.NDArray[np.bool_] = np.cumsum(rng.random(DAYS) < 1 / 25) % 2 == 0
    return good


def main() -> None:
    """Tell the story."""
    rng = np.random.default_rng(9)
    mood = moods(rng)
    returns = rng.normal(np.where(mood, 0.0018, 0.0), 0.01)
    rise = np.prod(1 + returns)
    print(
        f"In {DAYS:,} days a market rises by the factor {rise:.2f}. It rises in its good moods and"
    )
    print("stands still in its bad ones, so there is something to know.\n")

    print("1. A strategy that notices each new mood one day late")
    one_day_late = np.concatenate([[np.nan], mood[:-1]])  # on the first day it knows nothing yet
    skilled = compare_with_random_days(returns, one_day_late)
    print(indent(str(skilled), "   ") + "\n")

    print("2. A strategy that changes its mind just as often, for no reason at all")
    unskilled = compare_with_random_days(returns, moods(rng))
    print(indent(str(unskilled), "   ") + "\n")

    if skilled.chance > 0.01 or unskilled.chance < 0.1:
        raise SystemExit("These random numbers tell another story.")
    share = f"{unskilled.chance:.0%}"
    print(f"Both made money. But random days do as well as the second strategy in {share} of all")
    print("tries. It was paid for being there, and not for its timing.")


if __name__ == "__main__":
    main()
