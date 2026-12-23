"""Daily bars from Yahoo: the one place that asks for them.

Since 2026-12-23 Yahoo leaves the daily bar of the last finished session empty, often until the next one is over, while its
hourly bars hold that session whole. Such a day is put together from the hours here and stands until the official bar is
served: whoever keeps prices asks for the last OVERLAP days again and lets the answer replace what is stored.

On 24 shares of 2026-12-22 the hours gave the official open, high and low (at most 0.24% off) and 82% of the volume, for the
closing auction is not in them. The close is the one Yahoo states beside the hours. A dividend that goes ex on the next
session is not taken off such a day.
"""
from __future__ import annotations

import datetime as dt
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from verdict.prices.calendars import is_trading_day
from verdict.prices.store import PRICE_COLUMNS, record_raw_prices

OVERLAP = dt.timedelta(days=7)
A_DAY = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}


def market_of(symbol: str) -> str:
    """Whose sessions the symbol follows: KR, US or FX."""
    if symbol.endswith("=X"):
        return "FX"
    return "KR" if symbol.endswith((".KS", ".KQ")) or symbol in ("^KS11", "^KQ11") else "US"


def daily(symbols: list[str], start: dt.date, end: dt.date, *, after: dt.date | None = None, adjusted: bool = True,
          actions: bool = False, names: dict[str, str] | None = None) -> pd.DataFrame:
    """Daily bars, field x symbol, from `start` through `end`.

    A session later than `after` (else one of the last OVERLAP days) that Yahoo left empty is built from its hours.
    `names` holds each symbol's silver key: bronze records under it what was answered and what was built.
    """
    import yfinance as yf

    names = names or {}
    bars = yf.download(symbols, start=start.isoformat(), end=(end + dt.timedelta(days=1)).isoformat(), auto_adjust=adjusted,
                       actions=actions, progress=False, threads=len(symbols) > 1)
    bars.index = pd.to_datetime(bars.index).tz_localize(None)
    for symbol, name in names.items():
        answer = bars.xs(symbol, axis=1, level=1).dropna(how="all") if len(bars) else bars
        record_raw_prices("yfinance", name, answer, library="yfinance",
                          request={"ticker": symbol, "start": start.isoformat(), "end": end.isoformat(), "adjusted": adjusted})
    if bars.empty:
        return bars
    empty = {symbol: days for symbol in symbols if (days := _empty_sessions(bars, symbol, after or end - OVERLAP, end))}
    if not empty:
        return bars
    with ThreadPoolExecutor(8) as pool:
        answers = pool.map(lambda symbol: _from_hours(symbol, empty[symbol]), empty)
        built = {symbol: days for symbol, days in zip(empty, answers) if len(days)}
    print(f"Yahoo left the last sessions of {len(empty)} of {len(symbols)} symbols empty; {len(built)} built from hourly bars", flush=True)
    if not built:
        return bars
    for symbol, days in built.items():
        if symbol in names:
            record_raw_prices("yfinance_hours", names[symbol], days, library="yfinance",
                              request={"ticker": symbol, "interval": "60m", "period": "5d", "close": "as stated beside the hours"})
    return pd.concat(built, axis=1, names=bars.columns.names[::-1]).swaplevel(axis=1).combine_first(bars)[bars.columns]


def rows(bars: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """One symbol's days that have a close, under silver's column names."""
    if bars.empty:
        return pd.DataFrame(columns=list(PRICE_COLUMNS), dtype=float)
    one = bars.xs(symbol, axis=1, level=1)
    one.columns = [str(field).lower() for field in one.columns]
    return one[list(PRICE_COLUMNS)].dropna(subset=["close"])


def _empty_sessions(bars: pd.DataFrame, symbol: str, after: dt.date, end: dt.date) -> list[pd.Timestamp]:
    """Sessions without a price of their own: no close, or the last one repeated without volume."""
    market, close, volume = market_of(symbol), bars["Close"][symbol], bars["Volume"][symbol]
    served = close.index[close.notna() & ((volume > 0) | ~(volume > 0).any())]  # an index of returns has no volume at all
    if market == "FX" or served.empty:
        return []
    first = max(after, served[0].date()) + dt.timedelta(days=1)
    return [day for day in pd.bdate_range(first, end) if day not in served and is_trading_day(day.date(), market)]


def _from_hours(symbol: str, days: list[pd.Timestamp]) -> pd.DataFrame:
    """Those of `days` that the hourly bars hold; none when Yahoo refuses."""
    import yfinance as yf

    try:
        ticker = yf.Ticker(symbol)
        hours = ticker.history(period="5d", interval="60m", auto_adjust=False)
        found = day_bars(hours, ticker.history_metadata)
    except Exception:  # noqa: BLE001 - the day stays empty, which the health check reports
        return pd.DataFrame()
    return found.loc[found.index.intersection(days)]


def day_bars(hours: pd.DataFrame, stated: dict) -> pd.DataFrame:
    """Hourly bars as one bar a day. The last two closes are the ones Yahoo states: the hours end before the auction."""
    days = hours.groupby(hours.index.tz_localize(None).normalize()).agg(A_DAY).astype(float).rename_axis("Date")
    today = pd.Timestamp(stated["regularMarketTime"], unit="s", tz=hours.index.tz).tz_localize(None).normalize()
    before = days.index[days.index < today]
    if today in days.index:
        days.loc[today, "Close"] = stated["regularMarketPrice"]
    if len(before) and stated.get("previousClose"):
        days.loc[before[-1], "Close"] = stated["previousClose"]
    return days.assign(High=days[["High", "Close"]].max(axis=1), Low=days[["Low", "Close"]].min(axis=1))
