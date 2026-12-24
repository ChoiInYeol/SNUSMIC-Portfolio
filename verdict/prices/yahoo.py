"""Daily bars from Yahoo: the one place that asks for them.

Since 2026-12-23 Yahoo leaves the daily bar of the last finished session or of the one before it empty, while its hourly
bars hold that session whole. Such a day is put together from the hours here and stands until the official bar is served:
whoever keeps prices asks for the last OVERLAP days again and lets the answer replace what is stored.

On 73 shares of 2026-12-22 the hours gave the official open, the high and low at most 0.75% off (0.03% for nine shares in
ten) and 81% of the volume, for the closing auction is not in them. The close is the one Yahoo states beside the hours. The
hours are on the basis of the last split, not of the last dividend: an adjusted answer needs each dividend taken off the days
before it, as Yahoo itself does.
"""
from __future__ import annotations

import datetime as dt
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from verdict.prices.calendars import is_trading_day
from verdict.prices.store import PRICE_COLUMNS, record_raw_prices

OVERLAP = dt.timedelta(days=7)
WAITS = (0, 20, 90)  # seconds before each round of hourly requests: the refused ones are asked for again
GIVE_UP = 20         # refusals after which a round stops asking
A_DAY = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum", "Dividends": "sum"}

_waited_in_vain = False  # once every wait was used up, later calls of the process ask one time only


def market_of(symbol: str) -> str:
    """Whose sessions the symbol follows: KR, US or FX."""
    if symbol.endswith("=X"):
        return "FX"
    return "KR" if symbol.endswith((".KS", ".KQ")) or symbol in ("^KS11", "^KQ11") else "US"


def daily(symbols: list[str], start: dt.date, end: dt.date, *, held: dict[str, dt.date] | None = None, adjusted: bool = True,
          actions: bool = False, names: dict[str, str] | None = None) -> pd.DataFrame:
    """Daily bars, field x symbol, from `start` through `end`.

    A session after the last one `held` of a symbol (else one of the last OVERLAP days) that Yahoo left empty is built from its
    hours. When it refuses those too the session stays without a price. `names` holds each symbol's silver key: bronze records
    under it what was answered and what was built.
    """
    import yfinance as yf

    held, names = held or {}, names or {}
    bars = yf.download(symbols, start=start.isoformat(), end=(end + dt.timedelta(days=1)).isoformat(), auto_adjust=adjusted,
                       actions=actions, progress=False, threads=len(symbols) > 1)
    bars.index = pd.to_datetime(bars.index).tz_localize(None)
    for symbol, name in names.items():
        answer = bars.xs(symbol, axis=1, level=1).dropna(how="all") if len(bars) else bars
        record_raw_prices("yfinance", name, answer, library="yfinance",
                          request={"ticker": symbol, "start": start.isoformat(), "end": end.isoformat(), "adjusted": adjusted})
    if bars.empty:
        return bars
    empty = {symbol: days for symbol in symbols if (days := _empty_sessions(bars, symbol, held.get(symbol, end - OVERLAP), end))}
    if not empty:
        return bars
    answers = _hours(empty, adjusted)
    built, refused = {symbol: days for symbol, days in answers.items() if len(days)}, sorted(empty.keys() - answers.keys())
    print(f"Yahoo left the last sessions of {len(empty)} of {len(symbols)} symbols empty; {len(built)} built from hourly bars", flush=True)
    if refused:
        print(f"::warning::Yahoo refused the hourly bars of {len(refused)} symbols, which stay at an earlier close: {', '.join(refused[:20])}", flush=True)
        unknown = np.zeros(bars.shape, dtype=bool)  # the last close, repeated, is not the price of that day
        for symbol in refused:
            unknown |= np.outer(bars.index.isin(empty[symbol]), bars.columns.get_level_values(1) == symbol)
        bars = bars.mask(unknown)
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


def _hours(empty: dict[str, list[pd.Timestamp]], adjusted: bool) -> dict[str, pd.DataFrame]:
    """The days of each symbol built from its hours: no rows for a share that did not trade, no entry for one Yahoo refused every time."""
    global _waited_in_vain
    answers: dict[str, pd.DataFrame] = {}
    for wait in WAITS[:1] if _waited_in_vain else WAITS:
        time.sleep(wait)
        refusals: list[str] = []

        def ask(symbol: str) -> pd.DataFrame | None:
            days = None if len(refusals) >= GIVE_UP else _from_hours(symbol, empty[symbol], adjusted)
            if days is None:
                refusals.append(symbol)
            return days
        asked = [symbol for symbol in empty if symbol not in answers]
        with ThreadPoolExecutor(8) as pool:
            answers |= {symbol: days for symbol, days in zip(asked, pool.map(ask, asked)) if days is not None}
        if not refusals:
            return answers
    _waited_in_vain = True
    return answers


def _from_hours(symbol: str, days: list[pd.Timestamp], adjusted: bool) -> pd.DataFrame | None:
    """Those of `days` that the hourly bars hold. None when Yahoo refuses, or states a trade on one of them that its bars lack."""
    import yfinance as yf

    try:
        ticker = yf.Ticker(symbol)
        hours = ticker.history(period="5d", interval="60m", auto_adjust=False)
        stated = ticker.history_metadata
        traded = pd.Timestamp(stated["regularMarketTime"], unit="s", tz=stated["exchangeTimezoneName"]).tz_localize(None).normalize()
        found = day_bars(hours, stated, adjusted) if len(hours) else hours
    except Exception:  # noqa: BLE001 - asked again, and reported by daily()
        return None
    found = found.loc[found.index.intersection(days)] if len(found) else pd.DataFrame()
    return None if traded in days and traded not in found.index else found


def day_bars(hours: pd.DataFrame, stated: dict, adjusted: bool) -> pd.DataFrame:
    """Hourly bars as one bar a day. The last two closes are the ones Yahoo states: the hours end before the auction. Of an index
    it can state the close of a session further back as the previous one: then the last trade stands, 0.02% off the close."""
    days = hours.groupby(hours.index.tz_localize(None).normalize()).agg(A_DAY).astype(float).rename_axis("Date")
    today = pd.Timestamp(stated["regularMarketTime"], unit="s", tz=hours.index.tz).tz_localize(None).normalize()
    before = days.index[days.index < today]
    if today in days.index:
        days.loc[today, "Close"] = stated["regularMarketPrice"]
    if len(before) and (previous := stated.get("previousClose")):
        nearest = (days.loc[before, "Close"] - previous).abs().idxmin()
        if nearest == before[-1] or stated.get("instrumentType") != "INDEX":
            days.loc[before[-1], "Close"] = previous
    days = days.assign(High=days[["High", "Close"]].max(axis=1), Low=days[["Low", "Close"]].min(axis=1))
    dividends = days.pop("Dividends")
    if adjusted:
        taken = 1 - dividends / days["Close"].shift()  # off every price before the ex-day
        prices = ["Open", "High", "Low", "Close"]
        days[prices] = days[prices].mul(taken[::-1].cumprod()[::-1].shift(-1, fill_value=1.0), axis=0)
    return days
