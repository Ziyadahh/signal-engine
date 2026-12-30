"""Three textbook indicators and made-up prices to try them on."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

Indicator = Callable[[pd.DataFrame], pd.Series | pd.DataFrame]


def made_up_bars(rows: int = 90, seed: int = 7) -> pd.DataFrame:
    """Return daily bars that follow a random walk."""
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.012, rows)))
    width = close * rng.uniform(0.002, 0.02, rows)
    above = rng.random(rows)
    return pd.DataFrame(
        {
            "high": close + width * above,
            "low": close - width * (1 - above),
            "close": close,
            "volume": rng.integers(1_000, 9_000, rows),
        },
        index=pd.bdate_range("2020-01-01", periods=rows),
    )


def moving_average(bars: pd.DataFrame) -> pd.Series:
    """Return the mean of the last 20 closes."""
    return bars["close"].rolling(20).mean()


def relative_strength(bars: pd.DataFrame) -> pd.Series:
    """Return the relative strength index over 14 rows."""
    change = bars["close"].diff()
    rise = change.clip(lower=0).ewm(alpha=1 / 14, min_periods=14).mean()
    fall = -change.clip(upper=0).ewm(alpha=1 / 14, min_periods=14).mean()
    return 100 * rise / (rise + fall)


def donchian_channel(bars: pd.DataFrame) -> pd.DataFrame:
    """Return the highest high and the lowest low of the last 20 rows."""
    return pd.DataFrame(
        {"upper": bars["high"].rolling(20).max(), "lower": bars["low"].rolling(20).min()}
    )


TEXTBOOK: dict[str, Indicator] = {
    "moving average": moving_average,
    "relative strength": relative_strength,
    "donchian channel": donchian_channel,
}
