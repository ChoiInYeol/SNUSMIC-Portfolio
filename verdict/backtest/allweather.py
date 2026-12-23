"""The all-weather mix that money outside shares is kept in: its weights and its daily return in won."""
from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

from verdict.backtest import costs
from verdict.prices.indices import load_usdkrw, with_dividends

WEIGHTS = {"SPY": 0.30, "TLT": 0.40, "IEF": 0.15, "GLD": 0.075, "DBC": 0.075}
# Bought in their place: the same index in smaller shares, so that a small account comes close to the weights.
SMALLER = {"SPY": "SPYM", "GLD": "GLDM"}


def returns(days: pd.DatetimeIndex, price: Callable[[str], pd.Series], won: pd.Series) -> pd.Series:
    """Daily KRW return, rebalanced monthly. A Korean day sees the US close of the night before."""
    prices = pd.DataFrame({name: price(name) for name in WEIGHTS})
    known = prices.index.union(days)
    values = prices.reindex(known).ffill().shift(1).mul(won.reindex(known).ffill().shift(1), axis=0).reindex(days)
    moves = values.pct_change().fillna(0.0).to_numpy()
    weights = np.array(list(WEIGHTS.values()))
    months = days.to_period("M")
    hold, out = weights.copy(), []
    for at in range(len(days)):
        hold = hold * (1 + moves[at])
        worth = hold.sum()
        if at + 1 < len(days) and months[at + 1] != months[at]:
            worth -= np.abs(hold - worth * weights).sum() * costs.BASE.park
            hold = worth * weights
        out.append(worth)
    return pd.Series(out, index=days).pct_change().fillna(0.0)


def parked(days: pd.DatetimeIndex) -> pd.Series:
    """Daily KRW return of the all-weather mix, over all the years Yahoo has."""
    return returns(days, with_dividends, dollar())


def dollar() -> pd.Series:
    return load_usdkrw().dropna()
