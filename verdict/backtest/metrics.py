"""The Sharpe ratio of a daily value."""
from __future__ import annotations

import math

import pandas as pd

from verdict.backtest.config import CASH_YIELD_DAILY


def excess_sharpe(nav: pd.Series) -> float | None:
    """A year's Sharpe of the returns above the idle-cash rate, which every engine credits to idle cash: a line that only
    sits in cash scores None, not a large number."""
    excess = nav.pct_change().dropna() - CASH_YIELD_DAILY
    sd = float(excess.std()) if len(excess) > 1 else float("nan")
    if not math.isfinite(sd) or sd < 1e-12:
        return None
    return float(excess.mean()) / sd * math.sqrt(252)
