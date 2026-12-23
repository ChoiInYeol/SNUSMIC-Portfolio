"""Daily prices of a market's large shares as date-by-ticker tables, with the ones delisted since where they are known.

Korea joins the marcap archive with naver-stock's bars, so its list is that of each day. The American list is today's:
every company that has since shrunk or been delisted is missing, and every return on it is too high.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from verdict.market import naver
from verdict.prices import marcap
from verdict.prices.indices import with_dividends

INDEX_ETF = {"KR": "069500", "US": "SPY"}
FUNDS = {"069500", "229200", "SPY", "QQQ"}  # loaded to compare with, not to hold
LARGEST = 1000     # shares per market, as naver-stock loads them
LIQUID = 300       # eligible: the most traded shares of the last LIQUID_DAYS, as known that day
LIQUID_DAYS = 60
FEWEST = 5         # shares an industry needs before its median means something
FEWEST_RATED = 100 # rated shares a market needs before its first decision
STALE = 5          # sessions without a trade after which a share is not bought


@dataclass(frozen=True)
class Market:
    """Dates by tickers, adjusted for splits."""
    name: str
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    index: pd.Series          # the index ETF's close
    industry: pd.Series       # today's classification
    size: pd.DataFrame | None = None  # rank by market value at each close; None where only today's list is known
    gone: pd.DataFrame | None = None  # delisted by that session; `open` then repeats the last close, to sell at
    total: pd.Series | None = None    # the index with dividends reinvested, to be measured against

    def among(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Only the shares that were in the list on each day."""
        return frame if self.size is None else frame.where(self.size <= LARGEST)

    @property
    def bench(self) -> pd.Series:
        return self.index if self.total is None else self.total


def load(market: str) -> Market:
    bars = naver.long_daily(market)
    if market == "KR":
        return _korea(bars)
    wide = {name: bars[name].unstack("ticker") for name in ("open", "high", "low", "close", "volume")}
    fund = INDEX_ETF[market]
    sessions = wide["close"][fund].dropna().index
    wide = {name: frame.reindex(sessions) for name, frame in wide.items()}
    index = wide["close"][fund]
    shares = [c for c in wide["close"].columns if c not in FUNDS]
    industry = naver.scores().loc[market]["industry"].replace("", np.nan).reindex(shares)
    return Market(market, *(wide[name][shares] for name in ("open", "high", "low", "close", "volume")), index, industry,
                  total=with_dividends(fund).reindex(sessions).ffill())


def _korea(bars: pd.DataFrame) -> Market:
    """Every share that was ever among the LARGEST: the archive to its last session, naver-stock's bars after it.

    naver-stock goes on loading a share that drops out of its list, so the days after the archive stay complete.
    """
    recent = {name: bars[name].unstack("ticker") for name in ("open", "high", "low", "close", "volume")}
    index = recent["close"][INDEX_ETF["KR"]].dropna()
    sessions = index.index
    worth = marcap.worth(sessions).ffill(limit=STALE)
    size = worth.rank(axis=1, ascending=False)
    codes = [code for code, best in size.min().items() if best <= LARGEST]
    wide = joined(codes, sessions, recent)
    opened, high, low = (wide[name].where(wide[name] > 0) for name in ("open", "high", "low"))
    listed = worth[codes].notna()
    gone = ~listed[::-1].cummax()[::-1]
    close = wide["close"]
    industry = naver.scores().loc["KR"]["industry"].replace("", np.nan).reindex(codes)
    return Market("KR", opened.where(~gone, close.ffill()), high, low, close, wide["volume"], index, industry, size[codes], gone)


def joined(codes: list[str], sessions: pd.DatetimeIndex, recent: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Korean shares over `sessions`: the archive to its last day, naver-stock's bars after it, on one split basis."""
    seam = pd.Timestamp(marcap.ARCHIVE_END)
    held = marcap.panel(codes, sessions[0].date())
    old = {name: held[name].reindex(columns=codes) for name in recent}
    new = {name: frame.reindex(columns=codes).loc[seam:] for name, frame in recent.items()}
    traded = new["close"].notna()
    # Splits since the archive show as a different close on the day both have.
    basis = (new["close"].loc[seam] / old["close"].loc[seam]).fillna(1.0)
    out = {}
    for name in recent:
        before = old[name] / basis if name == "volume" else old[name] * basis
        out[name] = pd.concat([before, new[name].where(traded).loc[new[name].index > seam]]).reindex(sessions)
    return out
