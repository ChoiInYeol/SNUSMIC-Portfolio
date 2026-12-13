"""Korean daily quotes from the FinanceData/marcap archive (github.com/FinanceData/marcap).

One parquet file per year of every KRX-listed share's daily close, change, shares and market cap,
delisted names included. It replaces direct KRX queries, whose terms forbid automated collection.
The archive is updated once a day, usually the next morning KST, so the latest close can lag a day.

Prices are adjusted the way KRX adjusts them: on a day with a corporate action the base price
(close - change) differs from the previous close, and every earlier price is scaled by that ratio.
On 2025-01..2026-09 this reproduced pykrx's adjusted closes for 674 of 678 tickers; of the other
four, three were adjustments pykrx missed, and one was a bad base price, which the daily-limit
guard below drops.
"""

from __future__ import annotations

import datetime as dt
import functools
import os
import tempfile
import urllib.error
import urllib.request

import numpy as np
import pandas as pd

import lake

URL = "https://raw.githubusercontent.com/FinanceData/marcap/master/data/marcap-{year}.parquet"
COLUMNS = ["Code", "Name", "Market", "Date", "Open", "High", "Low", "Close", "Changes", "Volume", "Marcap"]
MARKETS = {"KOSPI": "KOSPI", "KOSDAQ": "KOSDAQ", "KOSDAQ GLOBAL": "KOSDAQ"}  # KONEX is not scored
DAILY_LIMIT = 0.30  # KRX price limit; a base price implying a larger move is a data error, not an action
RAW_COLUMNS = ["Open", "High", "Low", "Close", "Changes", "Volume"]


@functools.cache
def year(y: int) -> pd.DataFrame:
    """One year of quotes. Downloaded once per process while the archive may still add to the year."""
    path = lake.MARCAP_CACHE / f"marcap-{y}.parquet"
    filling = not path.exists() or dt.datetime.fromtimestamp(path.stat().st_mtime) < dt.datetime(y + 1, 1, 10)
    if filling:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".part")
        os.close(fd)
        try:
            urllib.request.urlretrieve(URL.format(year=y), tmp)
            os.replace(tmp, path)
        except urllib.error.HTTPError as exc:
            if exc.code != 404 or y < dt.date.today().year:
                raise
            return pd.DataFrame(columns=COLUMNS)  # the new year's file appears after its first session
        except OSError as exc:
            if not path.exists():
                raise
            print(f"::warning::marcap {y} not refreshed ({type(exc).__name__}); using the copy from "
                  f"{dt.datetime.fromtimestamp(path.stat().st_mtime):%Y-%m-%d %H:%M}", flush=True)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    df = pd.read_parquet(path, columns=COLUMNS)
    df = df[df["Market"].isin(MARKETS)].astype({"Code": str, "Name": "category", "Market": "category"})
    df["Date"] = pd.to_datetime(df["Date"])
    return df.sort_values(["Code", "Date"], kind="stable").reset_index(drop=True)


@functools.cache
def _rows(y: int) -> dict[str, tuple[int, int]]:
    """Row range of each code in year(y), which is sorted by code."""
    codes = year(y)["Code"].to_numpy()
    cuts = [0, *(np.flatnonzero(codes[1:] != codes[:-1]) + 1), len(codes)]
    return {codes[a]: (a, b) for a, b in zip(cuts[:-1], cuts[1:])}


def quotes(code: str, start: dt.date, end: dt.date) -> pd.DataFrame:
    """Unadjusted rows for one share, start..end inclusive (empty when it did not trade)."""
    parts = []
    for y in range(start.year, end.year + 1):
        span = _rows(y).get(code)
        if span:
            rows = year(y).iloc[span[0]:span[1]].set_index("Date")
            parts.append(rows.loc[pd.Timestamp(start):pd.Timestamp(end), RAW_COLUMNS])
    if not parts:
        return pd.DataFrame(columns=RAW_COLUMNS)
    out = pd.concat(parts)
    out.index.name = "date"
    return out


def adjust(raw: pd.DataFrame) -> pd.DataFrame:
    """Raw rows -> open/high/low/close/volume adjusted to the last row's basis, as KRX does."""
    if raw.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    num = raw[RAW_COLUMNS].apply(pd.to_numeric, errors="coerce")
    base = num["Close"] - num["Changes"]
    ratio = (base / num["Close"].shift(1)).where(lambda r: r > 0, 1.0).fillna(1.0)
    implied_move = (num["Close"] / base - 1).abs()
    ratio = ratio.where(implied_move <= DAILY_LIMIT + 0.005, 1.0)
    later = ratio[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)  # product of every later day's ratio
    out = num[["Open", "High", "Low", "Close"]].mul(later, axis=0).round(2)
    out.columns = ["open", "high", "low", "close"]
    out["volume"] = num["Volume"]
    # A halted day carries open/high/low as 0; they stay 0 so silver's halt rule still sees them.
    return out[out["close"] > 0]


def names(on_or_before: dt.date) -> dict[str, str]:
    """Latest name per code in the archive's year of `on_or_before`."""
    df = year(on_or_before.year)
    df = df[df["Date"] <= pd.Timestamp(on_or_before)]
    return df.groupby("Code", observed=True)["Name"].last().astype(str).to_dict()
