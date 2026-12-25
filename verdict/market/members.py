"""Who was in the KOSPI 200, the KOSDAQ 150, the S&P 500 and the Nasdaq 100 on each day, the Korean indexes' levels, and prices
for all who ever were.

Korean lists are KRX's quarter ends (naver-stock's release `index`, 2007 and from 2015), then the holdings of the fund that
copies the index, stored every evening. Shares since delisted come from the marcap archive and are sold at their last close.
The American past is in us_members.py.

    on(day), inside(days, shares), prices(...)    all four indexes, shares as KR_005930 and US_NVDA
    members(index), load(index), total(index)     one Korean index, shares as 005930
"""
from __future__ import annotations

import datetime as dt
import functools

import numpy as np
import pandas as pd

from verdict import lake
from verdict.market import naver, us_members
from verdict.market.shares import STALE, Market, joined
from verdict.prices import marcap
from verdict.prices.indices import with_dividends
from verdict.prices.store import PRICE_COLUMNS

INDEXES = {"SP500": "US", "NASDAQ100": "US", "KOSPI200": "KR", "KOSDAQ150": "KR"}
FUNDS = {"KOSPI200": "069500", "KOSDAQ150": "229200"}  # hold every share of the index
STORED = {"KOSPI200": "IDX_KODEX200", "KOSDAQ150": "IDX_KODEX150"}  # the same funds as the evening's price batch keeps them
WHOLE = 0.95  # a day counts once this part of the members has a bar


def known() -> bool:
    """Whether the private database that has tonight's lists is there. It is not on every computer, and on none once its token has expired."""
    return naver.DB.exists() and naver.INDEX.exists()


def members(index: str) -> dict[pd.Timestamp, set[str]]:
    """The shares of the index on each day a list exists; each holds until the next."""
    old = naver.read("SELECT date, code FROM index_members WHERE index_name = ?", index, path=naver.INDEX)
    new = naver.read("SELECT date, code FROM index_members WHERE index_name = ? AND date > ?", index, old["date"].max())
    return {pd.Timestamp(day): set(codes) for day, codes in pd.concat([old, new]).groupby("date")["code"]}


def lists(index: str) -> dict[pd.Timestamp, set[str]]:
    """Every list of one of INDEXES by its day, written as US_BRK-B and KR_005930; the American ones begin in 2017 (us_members.py).
    Unlike `members`, the nightly ones count from the first, 2026-12-16: the Korean archive has quarter ends only, and the
    indexes had just changed in the middle of one."""
    found = {}
    for path in (naver.DB, naver.INDEX):  # KRX's own list where both have the day
        rows = naver.read("SELECT date, code FROM index_members WHERE index_name = ?", index, path=path)
        found |= {pd.Timestamp(day): {f"{INDEXES[index]}_{naver.ticker(code)}" for code in codes} for day, codes in rows.groupby("date")["code"]}
    if INDEXES[index] == "US":
        found = us_members.lists(index) | {day: shares for day, shares in found.items() if day > us_members.until()}
    return dict(sorted(found.items()))


def on(day: dt.date | str) -> dict[str, set[str]]:
    """Who is in each index: the newest list up to `day`, else the oldest there is."""
    every = {index: lists(index) for index in INDEXES}
    return {index: found[max((start for start in found if start <= pd.Timestamp(day)), default=min(found))] for index, found in every.items()}


def inside(days: pd.DatetimeIndex, shares: list[str]) -> np.ndarray:
    """Which of `shares` was in any of INDEXES on each of `days`; a list holds until the next one."""
    at, out = {share: j for j, share in enumerate(shares)}, np.zeros((len(days), len(shares)), bool)
    for found in map(lists, INDEXES):
        starts = [*days.searchsorted(list(found)), len(days)]
        for listed_then, start, end in zip(found.values(), starts, starts[1:]):
            out[start:end, [at[share] for share in listed_then if share in at]] = True
    return out


def prices(shares: list[str], days: pd.DatetimeIndex, files: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Bars of shares of both countries, day by share, adjusted for splits and not for dividends: a share must not look stronger
    for the kind of its prices. `files` are the evening's.

    Korea: the archive to its last session, then the file, or Naver's bars for a share without one. America: us_members.bars(); the
    20 or so with a report that are not in it come from their files, dividends and all."""
    nightly, american, out = naver.recent_daily("KR"), us_members.bars(), {}
    recent = {f: pd.concat([pd.DataFrame({share[3:]: own[f] for share, own in files.items() if share.startswith("KR_")}),
                            nightly[f].unstack("ticker").drop(columns=[share[3:] for share in files], errors="ignore")], axis=1) for f in PRICE_COLUMNS}
    korean = joined([share[3:] for share in shares if share.startswith("KR_")], days, recent)
    for f in PRICE_COLUMNS:
        wide = american[f].unstack("ticker").add_prefix("US_")
        other = {share: wide[share] if share in wide else files[share][f] for share in shares if share in wide or share.startswith("US_") and share in files}
        out[f] = pd.concat([korean[f].add_prefix("KR_"), pd.DataFrame(other)], axis=1)
        if f != "volume":
            out[f] = out[f].where(out[f] > 0)  # the archive writes a day without trading as zeros
    return out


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
