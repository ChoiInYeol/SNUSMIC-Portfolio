"""What the slot rule looks at: a share's strength and Minervini's trend template (market/rotation.py, portfolio/ideas.py)."""
from __future__ import annotations

import pandas as pd

MONTH, YEAR = 21, 252
WEIGHTS = {63: 0.4, 126: 0.2, 189: 0.2, 252: 0.2}  # the same score as naver-stock's tools/analyze.py
RS_FLOOR = 70
REPORT_MONTHS = 18  # how long a buy report keeps a share eligible, as in the published S strategy


def strength(closes: pd.DataFrame) -> pd.DataFrame:
    return 100 * sum(w * (closes / closes.shift(n) - 1) for n, w in WEIGHTS.items())


def template(close: pd.DataFrame, high: pd.DataFrame, low: pd.DataFrame) -> pd.DataFrame:
    """Minervini's trend template without its RS condition."""
    ma50, ma150, ma200 = (close.rolling(n).mean() for n in (50, 150, 200))
    top, bottom = high.rolling(YEAR).max(), low.rolling(YEAR).min()
    return ((close > ma50) & (ma50 > ma150) & (ma150 > ma200) & (ma200 > ma200.shift(MONTH))
            & (close >= 1.3 * bottom) & (close >= 0.75 * top))
