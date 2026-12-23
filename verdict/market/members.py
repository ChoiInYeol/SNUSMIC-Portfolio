"""Who was in the KOSPI 200 and the KOSDAQ 150 on each day, the index levels, and prices for all who ever were.

Lists are KRX's quarter ends (naver-stock's release `index`, 2007 and from 2015), then the holdings of the fund that copies
the index, stored every evening. Shares since delisted come from the marcap archive and are sold at their last close.
"""
from __future__ import annotations

import functools

import numpy as np
import pandas as pd

from verdict import lake
from verdict.market import naver
from verdict.market.shares import STALE, Market, joined
from verdict.prices import marcap
from verdict.prices.indices import with_dividends

FUNDS = {"KOSPI200": "069500", "KOSDAQ150": "229200"}  # hold every share of the index
STORED = {"KOSPI200": "IDX_KODEX200", "KOSDAQ150": "IDX_KODEX150"}  # the same funds as the evening's price batch keeps them
WHOLE = 0.95  # a day counts once this part of the members has a bar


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


def listed() -> set[str]:
    """The shares now in either index."""
    return set().union(*(lists[max(lists)] for lists in map(members, FUNDS)))


def with_tonight(bars: pd.DataFrame, levels: dict[str, pd.Series], wanted: set[str]) -> tuple[pd.DataFrame, dict[str, pd.Series]]:
    """The nightly bars and the index levels, carried on with the sessions the price batch has had since.

    naver-stock loads a day between nine in the evening and two, after that evening's lists are due, and a copy taken
    meanwhile holds part of the day. The batch has the same closes (all 516 shares that both held on 2026-12-23). Its
    unadjusted bars go on Naver's basis through the day's KRX base price."""
    last = bars.index.get_level_values("date").max()
    if len(wanted & set(bars.loc[last].index)) < WHOLE * len(wanted):
        bars, levels = bars[bars.index.get_level_values("date") < last], {index: own[own.index < last] for index, own in levels.items()}
        last = bars.index.get_level_values("date").max()
    later = marcap.stored_recent()
    later = later[later["Date"] > last]
    funds = {index: _stored(STORED[index]) for index in levels}
    levels, close, parts = dict(levels), bars["close"].groupby(level="ticker").last(), [bars]
    for day, rows in later.groupby("Date"):
        rows = rows.set_index("Code")
        rows = rows.loc[rows.index.intersection(close.index)]
        moves = {index: fund.get(day, np.nan) / fund.get(levels[index].index[-1], np.nan) for index, fund in funds.items()}
        if len(wanted & set(rows.index)) < WHOLE * len(wanted) or not np.isfinite(list(moves.values())).all():
            print(f"::warning::{day.date()} is not complete in the price batch; the index lists stay at {parts[-1].index[-1][0].date()}")
            break
        ratio = close[rows.index] / (rows["Close"] - rows["Changes"])
        new = pd.DataFrame({name: rows[name.title()] * ratio for name in ("open", "high", "low", "close")})
        new = new.where(new > 0).assign(volume=rows["Volume"] / ratio)
        close = new["close"].combine_first(close)
        parts.append(new.set_index(pd.MultiIndex.from_product([[day], new.index], names=["date", "ticker"])))
        for index, move in moves.items():
            levels[index] = pd.concat([levels[index], pd.Series({day: levels[index].iloc[-1] * move})])
    return pd.concat(parts).sort_index(), levels


def _stored(name: str) -> pd.Series:
    path = lake.SILVER_PRICES / f"{name}.csv"
    return pd.read_csv(path, index_col=0, parse_dates=True)["close"] if path.exists() else pd.Series(dtype=float)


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
