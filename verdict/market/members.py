"""Who was in the KOSPI 200 and the KOSDAQ 150 on each day, the index levels, and prices for all who ever were.

Lists are KRX's quarter ends (naver-stock's release `index`, 2007 and from 2015), then the holdings of the fund that copies
the index, stored every evening. Shares since delisted come from the marcap archive and are sold at their last close.
"""
from __future__ import annotations

import functools

import numpy as np
import pandas as pd

from verdict.market import naver
from verdict.market.shares import STALE, Market, joined
from verdict.prices.indices import with_dividends

FUNDS = {"KOSPI200": "069500", "KOSDAQ150": "229200"}  # hold every share of the index


def members(index: str) -> dict[pd.Timestamp, set[str]]:
    """The shares of the index on each day a list exists; each holds until the next."""
    old = naver.read("SELECT date, code FROM index_members WHERE index_name = ?", index, path=naver.INDEX)
    new = naver.read("SELECT date, code FROM index_members WHERE index_name = ? AND date > ?", index, old["date"].max())
    return {pd.Timestamp(day): set(codes) for day, codes in pd.concat([old, new]).groupby("date")["code"]}


def level(index: str) -> pd.Series:
    """The index's daily close, carried on with its fund's price once KRX's series ends."""
    own = naver.read("SELECT date, close FROM index_levels WHERE index_name = ?", index, path=naver.INDEX).set_index("date")["close"]
    fund = naver.read("SELECT date, close FROM bars_1d WHERE market = 'KR' AND code = ? ORDER BY date", FUNDS[index]).set_index("date")["close"]
    last = own.index.max()
    if last in fund.index:
        own = pd.concat([own, fund[fund.index > last] / fund[last] * own[last]])
    own.index = pd.to_datetime(own.index)
    return own.sort_index().astype(float)


def belongs(lists: dict[pd.Timestamp, set[str]], days: pd.DatetimeIndex, codes: pd.Index) -> pd.DataFrame:
    """1 while a share is in the index and infinite otherwise: the `size` a Market asks for."""
    size = pd.DataFrame(np.inf, index=days, columns=codes)
    starts = sorted(lists)
    for start, end in zip(starts, [*starts[1:], None]):
        during = (days >= start) & (days < end if end is not None else True)
        size.loc[during, [c for c in lists[start] if c in codes]] = 1.0
    return size


@functools.cache
def total(index: str) -> pd.Series:
    """The index with dividends reinvested: its level times what its fund has paid out."""
    fund = with_dividends(f"{FUNDS[index]}.KS")
    own = level(index)
    paid = (fund / own.reindex(fund.index)).dropna()
    return own * paid.reindex(own.index.union(paid.index)).ffill().bfill().reindex(own.index)


@functools.cache
def load(index: str) -> Market:
    """Every share that was ever in the index, from 2006."""
    lists = members(index)
    bars = naver.recent_daily("KR")
    recent = {name: bars[name].unstack("ticker") for name in ("open", "high", "low", "close", "volume")}
    own_level = level(index)
    days = own_level.index
    wide = joined(sorted(set().union(*lists.values())), days, recent)
    opened, high, low = (wide[name].where(wide[name] > 0) for name in ("open", "high", "low"))
    close = wide["close"]
    ends = close.apply(pd.Series.last_valid_index)
    gone = pd.DataFrame({code: days > (end if end < days[-1 - STALE] else days[-1]) for code, end in ends.items()}, index=days)
    return Market(index, opened.where(~gone, close.ffill()), high, low, close, wide["volume"], own_level,
                  pd.Series(np.nan, index=close.columns), belongs(lists, days, close.columns), gone, total(index))
