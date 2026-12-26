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
# What the exchange closed at on the days that Yahoo's history lacks or misstates (2021-04-23 and 2021-05-06), and on
# 2026-12-22, for which Yahoo stated the KOSDAQ's close of two sessions before. Found on 2026-12-24 against closes from
# another source since 2007, and checked with the news of the day and the value of all shares.
KRX_CLOSES = {
    "KOSPI": {"2011-10-04": 1706.19, "2017-09-22": 2388.71, "2017-12-20": 2472.37, "2021-04-23": 3186.10, "2021-05-06": 3178.74,
              "2022-01-03": 2988.77, "2022-05-09": 2610.81, "2024-09-12": 2572.09, "2026-06-29": 8394.65},
    "KOSDAQ": {"2017-09-22": 648.95, "2017-12-20": 755.27, "2022-01-03": 1037.83, "2022-05-09": 860.84, "2026-06-29": 920.57,
               "2026-12-22": 744.27},
}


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
    key, market = f"IDX_{cache_name}", yahoo.market_of(ticker)
    path, end, columns = lake.SILVER_PRICES / f"{key}.csv", closed_bar_end(market), ["open", "close"] if (ticker, cache_name) in INDEX_FUNDS.values() else ["close"]
    stored = read_price_csv(path) if path.exists() else pd.DataFrame()
    stored = stored.loc[stored.index <= pd.Timestamp(end)] if len(stored) else stored
    held = {ticker: stored.index[-1].date()} if len(stored) else {}  # only the sessions after it are built from hours

    def ask(since: dt.date) -> pd.DataFrame:
        days = yahoo.rows(yahoo.daily([ticker], since, end, held=held, names={ticker: key}), ticker)
        # A Korean holiday unknown to Yahoo repeats the close before, without volume. A real session may lack its volume too.
        return days[(days["volume"] > 0) | (days["close"] != days["close"].shift())] if market == "KR" else days

    if not set(columns) <= set(stored.columns) and len(whole := ask(FIRST_DAY)):  # nothing is stored, or a fund's closes alone
        stored = write_silver_prices(key, whole[columns], out_dir=lake.SILVER_PRICES)
    elif stored.empty:
        raise RuntimeError(f"Yahoo returned nothing for {ticker}")
    elif stored.index[-1].date() < end:
        stored = topped_up(key, stored, FIRST_DAY, ask)
    known = pd.Series(KRX_CLOSES.get(cache_name, {}), dtype=float).rename(pd.Timestamp)
    known = known[(stored["close"].reindex(known.index) != known) & (known.index <= stored.index[-1])]
    if len(known):
        stored = write_silver_prices(key, pd.concat([stored, known.to_frame("close")]), out_dir=lake.SILVER_PRICES)
    if (end - stored.index[-1].date()).days > 10:
        raise RuntimeError(f"benchmark {cache_name} is stale after refresh (requested through {end})")
    return stored["close"].sort_index()


def load_kospi() -> pd.Series:
    return fetch_yahoo_index("^KS11", "KOSPI")


def load_kosdaq() -> pd.Series:
    return fetch_yahoo_index("^KQ11", "KOSDAQ")


def load_sp500() -> pd.Series:
    return fetch_yahoo_index("^GSPC", "US")


def load_nasdaq100() -> pd.Series:
    return fetch_yahoo_index("^NDX", "NASDAQ100")


def load_nasdaq() -> pd.Series:
    return fetch_yahoo_index("^IXIC", "NASDAQ")


# Total-return benchmarks. Strategies hold adjusted prices, so buy-and-hold comparisons use
# series that reinvest dividends. Regime filters and parking keep the price indices above.
KOSPI_TR_ETF = "359210.KS"  # KODEX 코스피TR: tracks the KOSPI total-return index, listed 2020-07-21
KOSPI_TR_LISTED_BY = dt.date(2020, 8, 1)
# A fund to buy in place of each index, and its name in the store. Kept with its opens, for that is when a share is bought.
INDEX_FUNDS = {"KOSPI": (KOSPI_TR_ETF, "KOSPI_TR"), "SP500": ("SPY", "SPY"), "NASDAQ100": ("QQQ", "QQQ")}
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


def index_fund(index: str) -> pd.DataFrame:
    """Opens and closes of the fund that is bought in place of an index, dividends reinvested, in its own currency."""
    ticker, name = INDEX_FUNDS[index]
    fetch_yahoo_index(ticker, name)
    return read_price_csv(lake.SILVER_PRICES / f"IDX_{name}.csv")


def load_kosdaq150_fund() -> pd.Series:
    return fetch_yahoo_index("229200.KS", "KODEX150")


def load_usdkrw() -> pd.Series:
    """Won for a dollar. Until 2014 some forty of Yahoo's days, most of them Mondays, are 2 to 4% off and back the next day:
    1,038 on 2012-12-31, between 1,072 and 1,063. Such a day takes the rate of the day before."""
    rate = fetch_yahoo_index("KRW=X", "USDKRW")
    around = pd.concat([rate.shift(days) for days in (2, 1, -1, -2)], axis=1)
    apart = around.max(axis=1) / around.min(axis=1) - 1
    wrong = (rate / around.median(axis=1) - 1).abs() > (2.5 * apart).clip(lower=0.015)
    return rate.mask(wrong & (rate.index < pd.Timestamp("2015-01-01")), rate.shift())
