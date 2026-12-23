"""Relative strength as ranks from 1 to 99, across a market or for one share outside its list."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from verdict.market.shares import LIQUID


def percentile(power: pd.DataFrame) -> pd.DataFrame:
    """1 (weakest) to 99 (strongest) across each row, as analyze.py ranks."""
    below = power.rank(axis=1, method="min") - 1
    return (1 + (98 * below.div((power.notna().sum(axis=1) - 1).clip(lower=1), axis=0)).round()).where(power.notna())


# Weighted RS, as naver-stock's tools/analyze.py: the 3-, 6- and 12-month returns ranked 1-99 across the market,
# the ranks added 5:3:2 and ranked again. Weighting ranks rather than returns keeps the 12 months from outweighing.
RECENT = {63: 0.5, 126: 0.3, 252: 0.2}


def _everyone(frame: pd.DataFrame) -> pd.DataFrame:
    return frame


def blend(closes: pd.DataFrame, among: Callable[[pd.DataFrame], pd.DataFrame] = _everyone) -> pd.DataFrame:
    return sum(w * percentile(among(closes / closes.shift(n) - 1)) for n, w in RECENT.items())


def weighted(closes: pd.DataFrame, among: Callable[[pd.DataFrame], pd.DataFrame] = _everyone) -> pd.DataFrame:
    return percentile(blend(closes, among))


def place(known: np.ndarray, value: float) -> float:
    """Where a value would rank among sorted values, 1-99."""
    return 1 + round(98 * np.searchsorted(known, value) / max(len(known), 1))


@dataclass(frozen=True)
class Scale:
    """A market's sorted period returns and blends on each session, to give a share outside its list a weighted RS."""
    periods: dict[int, dict[pd.Timestamp, np.ndarray]]
    blends: dict[pd.Timestamp, np.ndarray]

    @classmethod
    def of(cls, closes: pd.DataFrame, among: Callable[[pd.DataFrame], pd.DataFrame] = _everyone) -> Scale:
        def sessions(frame: pd.DataFrame) -> dict[pd.Timestamp, np.ndarray]:
            return {day: np.sort(row[~np.isnan(row)]) for day, row in zip(frame.index, frame.to_numpy(), strict=True)
                    if np.count_nonzero(~np.isnan(row)) >= LIQUID}
        return cls({n: sessions(among(closes / closes.shift(n) - 1)) for n in RECENT}, sessions(blend(closes, among)))

    def rate(self, close: pd.Series) -> pd.Series:
        """The share's weighted RS on each of its sessions that the market rated; NaN before a year of prices."""
        moves = {n: (close / close.shift(n) - 1).to_numpy() for n in RECENT}
        out = np.full(len(close), np.nan)
        for at, day in enumerate(close.index):
            known = self.blends.get(day)
            values = [moves[n][at] for n in RECENT]
            if known is None or any(v != v for v in values):
                continue
            mixed = sum(w * place(self.periods[n][day], v) for (n, w), v in zip(RECENT.items(), values, strict=True))
            out[at] = place(known, mixed)
        return pd.Series(out, index=close.index)


def rank_in(strengths: pd.Series, value: float) -> float:
    """Where a share outside the list would rank in it."""
    return place(np.sort(strengths.dropna().to_numpy()), value)
