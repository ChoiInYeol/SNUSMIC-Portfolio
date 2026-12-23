"""Daily closes of the comparison indices and of the dollar (data/silver/prices/IDX_*.csv).

The price step brings them up to date; every later step finds them current and downloads nothing.
"""
from __future__ import annotations

import datetime as dt
import functools

import pandas as pd

from verdict import lake
from verdict.prices import yahoo
from verdict.prices.clock import closed_bar_end
from verdict.prices.fetch import topped_up
from verdict.prices.store import read_price_csv, write_silver_prices

FIRST_DAY = dt.date(2007, 1, 1)


@functools.cache
def with_dividends(symbol: str) -> pd.Series:
    """Closes with dividends reinvested, downloaded whole for the days a research step needs."""
    end = closed_bar_end(yahoo.market_of(symbol))
    close = yahoo.rows(yahoo.daily([symbol], dt.date(2006, 1, 1), end, names={symbol: f"IDX_{symbol}"}), symbol)["close"]
    if close.empty:
        raise RuntimeError(f"Yahoo returned nothing for {symbol}")
    return close


def fetch_yahoo_index(ticker: str, cache_name: str) -> pd.Series:
    """Daily closes of an index, a fund or the dollar, stored as IDX_{cache_name} and brought up to the last finished session."""
    key, end = f"IDX_{cache_name}", closed_bar_end(yahoo.market_of(ticker))
    path = lake.SILVER_PRICES / f"{key}.csv"

    def ask(since: dt.date) -> pd.DataFrame:
        return yahoo.rows(yahoo.daily([ticker], since, end, names={ticker: key}), ticker)

    stored = read_price_csv(path) if path.exists() else pd.DataFrame()
    stored = stored.loc[stored.index <= pd.Timestamp(end)] if len(stored) else stored
    if stored.empty:
        whole = ask(FIRST_DAY)
        if whole.empty:
            raise RuntimeError(f"Yahoo returned nothing for {ticker}")
        stored = write_silver_prices(key, whole[["close"]], out_dir=lake.SILVER_PRICES)
    elif stored.index[-1].date() < end:
        stored = topped_up(key, stored, FIRST_DAY, ask)
    if (end - stored.index[-1].date()).days > 10:
        raise RuntimeError(f"benchmark {cache_name} is stale after refresh (requested through {end})")
    return stored["close"].sort_index()


def load_kospi() -> pd.Series:
    return fetch_yahoo_index("^KS11", "KOSPI")


def load_sp500() -> pd.Series:
    return fetch_yahoo_index("^GSPC", "US")


def load_nasdaq() -> pd.Series:
    return fetch_yahoo_index("^IXIC", "NASDAQ")


def load_gld() -> pd.Series:
    return fetch_yahoo_index("GLD", "GLD")


# Total-return benchmarks. Strategies hold adjusted prices, so buy-and-hold comparisons use
# series that reinvest dividends. Regime filters and parking keep the price indices above.
KOSPI_TR_ETF = "359210.KS"  # KODEX 코스피TR: tracks the KOSPI total-return index, listed 2020-07-21
KOSPI_TR_LISTED_BY = dt.date(2020, 8, 1)
# Before that: what KODEX 200 (069500) paid out, in % of its price on the day it went ex (Yahoo; nothing on record before
# 2009). The KOSPI's own dividends are not published as a series; the 200 stand in for it.
KOSPI_PAID = {
    "2009-04-29": 1.19, "2009-07-30": 0.25, "2010-04-29": 1.32, "2010-07-29": 0.22, "2011-04-28": 1.36,
    "2011-07-28": 0.18, "2012-04-27": 1.18, "2012-07-30": 0.08, "2013-04-29": 0.78, "2013-07-30": 0.12,
    "2014-04-29": 0.92, "2015-04-29": 1.19, "2016-04-28": 1.84, "2017-04-27": 1.66, "2017-07-28": 0.31,
    "2017-10-30": 0.09, "2018-04-27": 1.45, "2018-07-30": 0.22, "2018-10-30": 0.31, "2019-04-29": 1.65,
    "2019-07-30": 0.22, "2019-10-30": 0.25, "2020-01-30": 0.17, "2020-04-28": 1.67,
}


def load_kospi_total_return() -> pd.Series:
    """KOSPI with dividends reinvested: the TR ETF, extended back with the price index and KOSPI_PAID before its listing."""
    etf = fetch_yahoo_index(KOSPI_TR_ETF, "KOSPI_TR")
    if etf.index[0].date() > KOSPI_TR_LISTED_BY:
        raise RuntimeError(f"KOSPI TR history is truncated: starts {etf.index[0].date()}")
    price = load_kospi()
    before = price.loc[price.index < etf.index[0]]
    if before.empty:
        return etf
    paid = pd.Series(KOSPI_PAID).rename(pd.Timestamp)
    before = before * [float((1 + paid[paid.index <= day] / 100).prod()) for day in before.index]
    anchor = float(price.loc[:etf.index[0]].iloc[-1]) * float((1 + paid / 100).prod())
    return pd.concat([before * (float(etf.iloc[0]) / anchor), etf]).sort_index()


def load_sp500_total_return() -> pd.Series:
    return fetch_yahoo_index("^SP500TR", "US_TR")


def load_nasdaq_total_return() -> pd.Series:
    return fetch_yahoo_index("^XCMP", "NASDAQ_TR")


def load_kosdaq150_fund() -> pd.Series:
    return fetch_yahoo_index("229200.KS", "KODEX150")


def load_usdkrw() -> pd.Series:
    """USDKRW 일별 환율 로드. KRW=X yfinance 심볼, silver IDX_USDKRW.csv 캐시."""
    return fetch_yahoo_index("KRW=X", "USDKRW")
